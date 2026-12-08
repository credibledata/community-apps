"""Shared season derivations for the Snowline pipeline (station and grid-cell snow series).

COORDINATION (read before editing; the na and global builders both import this module)
- First written by the na builder, 2026-12-03. The global builder may extend it: add new
  functions or constants at the bottom under a "global builder" heading. Do not change the
  meaning or signature of anything above that heading without a note here and in design/TABLES.md,
  because both builders' tables must mean the same thing.
- Rules encoded here, from design/DESIGN.md:
  * A season runs 1 Aug to 31 Jul in the north (hemisphere "N") and 1 Feb to 31 Jan in the south
    ("S"). `season` is the start year (2026 = 2026-27). `dos` is the day of season, 0 = 1 Aug or
    1 Feb, on a fixed 365-day calendar: 29 Feb shares 28 Feb's dos, so a given dos is always the
    same calendar date (dos 243 is always 1 Apr in the north).
  * "Normal" is the 1991-2020 median for the same dos, from complete seasons only.
  * A station-season is complete when at least 90% of the days in its in-season window
    (1 Nov to 30 Apr north, 1 May to 31 Oct south) have a value for the measure in question.
  * Missing stays missing (NaN), never zero.
- Thresholds (constants below): snow cover means SWE >= 5 mm or depth >= 2.5 cm; snow_on is the first
  day of the first run of 30+ days of cover (gaps of up to 5 days inside a run are bridged); melt_out
  is the first day after the season's peak with a measured value below the cover threshold; a powder
  day is >= 15 cm of new snow; a skiable base is depth >= 75 cm, or SWE >= 200 mm when the series
  measures SWE only (about a 75 cm base at a typical density).
- 2026-12-03, global builder: added records_rows() at the bottom (same columns and QC as
  pipeline/na/derive.py records_rows). Nothing above the "global builder" heading was changed.
  The global builder calls process_series for ERA5-Land cells too, with hemisphere "S" for the south.
- 2026-12-03, na builder: pipeline/na/derive.py records_rows gained two checks after a look at the top
  records: a rank-1 value more than twice the next value at the same station is dropped (repeat until
  it is not), and a depth record needs a believable density (0.08-0.65) where SWE was measured that day.
  The copy below does not have them yet; worth adding for station sources (cells do not need them).
- 2026-12-07: now_row reads today against the stored climatology rows with vs_normal (bottom of the file): the
  median is p50 and the percentile is interpolated from min, p10-p90 and max, the same function the daily refresh
  (pipeline/daily) uses, so both give the same numbers. It was an exact rank among the normal winters, which the
  daily refresh cannot repeat from the stored tables. process_series gained clim_digits (cells and the mountain model
  round their normals to 0.1 before today is read against them). Noted in design/tables-na.md.
- 2026-12-06: one_per_dos (bottom of the file) keeps one row per dos in a day-by-day table, where a leap year's
  29 Feb shares 28 Feb's dos: the row with a value, and of two, 28 Feb's, as to_matrices fills the normals. The
  daily refresh uses it, and the full refresh's SQL for area_curve, station_curve and hero_daily does the same.
- Entry point: `process_series(series_id, daily, hemisphere, as_of)` returns the rows for
  station_season, station_climatology, station_now and station_weekly_odds for one station or cell.
  `daily` is a DataFrame with a `date` column and any of swe_mm, depth_cm, snowfall_cm, precip_mm.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

NORMAL_FIRST, NORMAL_LAST = 1991, 2020
COMPLETE_FRAC = 0.90
NDOS = 365
START_MONTH = {"N": 8, "S": 2}
WINDOW_MD = {"N": ((11, 1), (4, 30)), "S": ((5, 1), (10, 31))}  # in-season window for completeness
WINTER_MD = {"N": ((11, 1), (3, 31)), "S": ((5, 1), (9, 30))}  # Nov-Mar (north), for snow_fraction
APR1_MD = {"N": (4, 1), "S": (10, 1)}  # "April 1" SWE; 1 Oct in the south
ANALOG_FROM_MD = {"N": (10, 1), "S": (4, 1)}  # analog RMSE window starts here (or at dos 0 if later)
COVER_SWE_MM = 5.0
COVER_DEPTH_CM = 2.5
SNOW_ON_RUN_DAYS = 30
COVER_FILL_DAYS = 5
BASE_DEPTH_CM = 75.0
BASE_SWE_MM = 200.0
POWDER_CM = 15.0
DEEP_DEPTH_CM = 30.0
ANALOG_K = 5
ANALOG_MIN_COVERAGE = 0.8
MIN_CLIM_SEASONS = 10  # fewer complete 1991-2020 seasons than this: no percentiles
MIN_MEDIAN = {"swe_mm": 2.5, "depth_cm": 1.0}  # below this median, pct_of_median is not shown
MEASURES = ("swe_mm", "depth_cm", "snowfall_cm", "precip_mm")
COVER_MEASURES = ("swe_mm", "depth_cm")


# ---------------------------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------------------------
def _dos_table(h: str) -> np.ndarray:
    sm = START_MONTH[h]
    start = pd.Timestamp(2001, sm, 1)
    tab = np.full((13, 32), -1, dtype=np.int16)
    for i in range(NDOS):
        d = start + pd.Timedelta(days=i)
        tab[d.month, d.day] = i
    tab[2, 29] = tab[2, 28]
    return tab


_DOS = {h: _dos_table(h) for h in START_MONTH}


def season_of(dates, hemisphere: str = "N") -> np.ndarray:
    d = pd.DatetimeIndex(dates)
    return (d.year - (d.month < START_MONTH[hemisphere]).astype(int)).to_numpy()


def dos_of(dates, hemisphere: str = "N") -> np.ndarray:
    d = pd.DatetimeIndex(dates)
    return _DOS[hemisphere][d.month, d.day].astype(np.int16)


def md_dos(month: int, day: int, hemisphere: str = "N") -> int:
    return int(_DOS[hemisphere][month, day])


def date_of(season: int, dos: int, hemisphere: str = "N") -> pd.Timestamp:
    """Calendar date of (season, dos). Never returns 29 Feb."""
    sm = START_MONTH[hemisphere]
    ref = pd.Timestamp(2001, sm, 1) + pd.Timedelta(days=int(dos))
    year = int(season) + (1 if ref.month < sm else 0)
    return pd.Timestamp(year, ref.month, ref.day)


def week_of_season(dos) -> np.ndarray:
    """Week 0 is dos 0-6. Week 52 holds the last day only."""
    return np.asarray(dos) // 7


SQL_MACROS = """
CREATE OR REPLACE MACRO season_start_month(hemi) AS CASE WHEN hemi = 'S' THEN 2 ELSE 8 END;
CREATE OR REPLACE MACRO season_of(d, hemi) AS
  year(d) - CASE WHEN month(d) < season_start_month(hemi) THEN 1 ELSE 0 END;
CREATE OR REPLACE MACRO dos_of(d, hemi) AS
  date_diff('day', make_date(2001, season_start_month(hemi), 1),
    make_date(2001 + CASE WHEN month(d) < season_start_month(hemi) THEN 1 ELSE 0 END,
              month(d), CASE WHEN month(d) = 2 AND day(d) = 29 THEN 28 ELSE day(d) END));
"""


def register_sql_macros(con) -> None:
    """Adds season_of(date, hemi) and dos_of(date, hemi) macros to a DuckDB connection."""
    con.execute(SQL_MACROS)


# ---------------------------------------------------------------------------------------------
# Matrices: one row per season, one column per dos
# ---------------------------------------------------------------------------------------------
def to_matrices(daily: pd.DataFrame, hemisphere: str = "N", measures=MEASURES):
    """Returns (seasons, {measure: float matrix [n_seasons, 365]}) for the measures present.

    On 29 Feb the value goes to 28 Feb's dos only when 28 Feb has no value.
    """
    d = daily[daily["date"].notna()]
    dates = pd.DatetimeIndex(d["date"])
    s = season_of(dates, hemisphere)
    dos = dos_of(dates, hemisphere).astype(np.int64)
    seasons = np.unique(s)
    si = np.searchsorted(seasons, s)
    feb29 = (dates.month == 2) & (dates.day == 29)
    out = {}
    for m in measures:
        if m not in d.columns:
            continue
        v = d[m].to_numpy(dtype=float)
        if not np.isfinite(v).any():
            continue
        M = np.full((len(seasons), NDOS), np.nan)
        ok = np.isfinite(v) & ~feb29
        M[si[ok], dos[ok]] = v[ok]
        ok29 = np.isfinite(v) & feb29
        if ok29.any():
            tgt = M[si[ok29], dos[ok29]]
            fill = np.isnan(tgt)
            M[si[ok29][fill], dos[ok29][fill]] = v[ok29][fill]
        out[m] = M
    return seasons, out


def _window(h: str, md) -> tuple[int, int]:
    (m0, d0), (m1, d1) = md[h]
    return md_dos(m0, d0, h), md_dos(m1, d1, h)


def _ffill_limited(c: np.ndarray, limit: int) -> np.ndarray:
    """Forward fill NaN along axis 1, at most `limit` steps."""
    out = c.copy()
    last = np.full(c.shape[0], np.nan)
    age = np.full(c.shape[0], limit + 1)
    for j in range(c.shape[1]):
        col = c[:, j]
        known = ~np.isnan(col)
        last = np.where(known, col, last)
        age = np.where(known, 0, age + 1)
        out[:, j] = np.where(known, col, np.where(age <= limit, last, np.nan))
    return out


def cover_matrix(M: np.ndarray, measure: str) -> np.ndarray:
    thr = COVER_SWE_MM if measure == "swe_mm" else COVER_DEPTH_CM
    c = np.where(np.isnan(M), np.nan, (M >= thr).astype(float))
    return _ffill_limited(c, COVER_FILL_DAYS)


def snow_on_melt_out(M: np.ndarray, measure: str):
    """dos of snow_on and melt_out per season row (-1 when not defined)."""
    n = M.shape[0]
    thr = COVER_SWE_MM if measure == "swe_mm" else COVER_DEPTH_CM
    c = cover_matrix(M, measure)
    cb = np.nan_to_num(c, nan=0.0) > 0.5
    run = np.zeros(n, dtype=np.int32)
    first_long = np.full(n, -1)
    for j in range(NDOS):
        run = np.where(cb[:, j], run + 1, 0)
        hit = (run >= SNOW_ON_RUN_DAYS) & (first_long < 0)
        first_long[hit] = j - SNOW_ON_RUN_DAYS + 1
    has = np.isfinite(M).any(axis=1)
    peak = np.full(n, -1)
    peak[has] = np.nanargmax(np.where(np.isnan(M[has]), -np.inf, M[has]), axis=1)
    bare = np.nan_to_num(M, nan=np.inf) < thr  # measured and below threshold
    cols = np.arange(NDOS)[None, :]
    after = bare & (cols > peak[:, None]) & (peak[:, None] >= 0)
    melt = np.where(after.any(axis=1), after.argmax(axis=1), -1)
    peak_val = np.where(has, np.nanmax(np.where(np.isnan(M), -np.inf, M), axis=1), np.nan)
    melt = np.where((first_long >= 0) & (peak_val >= thr), melt, -1)
    return first_long, melt


# ---------------------------------------------------------------------------------------------
# Per-series derivations
# ---------------------------------------------------------------------------------------------
def _present(M, w0, w1):
    return np.isfinite(M[:, w0 : w1 + 1]).sum(axis=1)


def _need(w0, w1):
    return math.ceil(COMPLETE_FRAC * (w1 - w0 + 1))


def primary_measure(mats: dict) -> str | None:
    for m in ("swe_mm", "depth_cm", "snowfall_cm"):
        if m in mats:
            return m
    return None


def season_rows(series_id, seasons, mats, hemisphere, current_season):
    h = hemisphere
    w0, w1 = _window(h, WINDOW_MD)
    need = _need(w0, w1)
    prim = primary_measure(mats)
    if prim is None:
        return pd.DataFrame()
    n = len(seasons)
    past = seasons < current_season
    comp = {m: _present(M, w0, w1) >= need for m, M in mats.items()}
    out = pd.DataFrame({"station_id": series_id, "season": seasons})
    out["days_present"] = _present(mats[prim], w0, w1)
    out["complete"] = comp[prim] & past
    out["cover_measure"] = prim if prim in COVER_MEASURES else None
    for m, tag in (("swe_mm", "complete_swe"), ("depth_cm", "complete_depth"), ("snowfall_cm", "complete_snowfall")):
        out[tag] = (comp[m] & past) if m in mats else False

    def keep(m):  # past seasons need the measure complete; the current season shows to-date values
        return (comp[m] | ~past) if m in mats else np.zeros(n, bool)

    def dates(dos_arr, ok):
        return [date_of(s, d, h) if (o and d >= 0) else pd.NaT for s, d, o in zip(seasons, dos_arr, ok)]

    snow_on = np.full(n, -1)
    melt = np.full(n, -1)
    if prim in COVER_MEASURES:
        snow_on, melt = snow_on_melt_out(mats[prim], prim)
        ok = keep(prim)
        snow_on = np.where(ok, snow_on, -1)
        melt = np.where(ok, melt, -1)
    out["snow_on"] = dates(snow_on, snow_on >= 0)
    out["melt_out"] = dates(melt, melt >= 0)
    out["snow_on_dos"] = pd.array(np.where(snow_on >= 0, snow_on, -1), dtype="Int16")
    out["melt_out_dos"] = pd.array(np.where(melt >= 0, melt, -1), dtype="Int16")
    out.loc[out["snow_on_dos"] < 0, "snow_on_dos"] = pd.NA
    out.loc[out["melt_out_dos"] < 0, "melt_out_dos"] = pd.NA

    def peak(m):
        if m not in mats:
            return np.full(n, np.nan), [pd.NaT] * n
        M = mats[m]
        has = np.isfinite(M).any(axis=1) & keep(m)
        val = np.full(n, np.nan)
        idx = np.full(n, -1)
        if has.any():
            val[has] = np.nanmax(M[has], axis=1)
            idx[has] = np.nanargmax(np.where(np.isnan(M[has]), -np.inf, M[has]), axis=1)
        return val, dates(idx, idx >= 0)

    out["peak_swe_mm"], out["peak_swe_date"] = peak("swe_mm")
    out["peak_depth_cm"], out["peak_depth_date"] = peak("depth_cm")
    if "depth_cm" in mats:
        D = mats["depth_cm"]
        out["days_depth_ge_30"] = np.where(keep("depth_cm"), (np.nan_to_num(D, nan=-1) >= DEEP_DEPTH_CM).sum(axis=1), np.nan)
    else:
        out["days_depth_ge_30"] = np.nan
    if "snowfall_cm" in mats:
        S = mats["snowfall_cm"]
        k = keep("snowfall_cm") & np.isfinite(S).any(axis=1)
        out["total_snowfall_cm"] = np.where(k, np.nansum(S, axis=1), np.nan)
        out["powder_days"] = np.where(k, (np.nan_to_num(S, nan=-1) >= POWDER_CM).sum(axis=1), np.nan)
        out["max_24h_snowfall_cm"] = np.where(k, np.nanmax(np.where(np.isnan(S), -np.inf, S), axis=1), np.nan)
    else:
        out["total_snowfall_cm"] = out["powder_days"] = out["max_24h_snowfall_cm"] = np.nan
    a = md_dos(*APR1_MD[h], h)
    if "swe_mm" in mats:
        W = mats["swe_mm"]
        apr = W[:, a].copy()
        for off in (1, -1, 2, -2, 3, -3):  # nearest reading within 3 days
            apr = np.where(np.isnan(apr), W[:, a + off], apr)
        out["apr1_swe_mm"] = np.where(seasons < current_season, apr, np.nan)
    else:
        out["apr1_swe_mm"] = np.nan
    out["snow_fraction"] = _snow_fraction(mats, h, seasons < current_season)
    for c in ("days_depth_ge_30", "powder_days"):
        out[c] = pd.array(np.where(np.isnan(out[c]), -1, out[c]).astype(int), dtype="Int32")
        out.loc[out[c] < 0, c] = pd.NA
    return out


def _snow_fraction(mats, h, past):
    """Share of Nov-Mar precipitation that fell as snow.

    With measured snowfall: precipitation on days with >= 0.3 cm of snowfall over all precipitation,
    on days where both were measured. Without snowfall but with SWE (pillows): positive day-to-day
    SWE gains over precipitation, capped at 1. Needs 90% of Nov-Mar days and >= 25 mm of precipitation.
    """
    n = len(past)
    if "precip_mm" not in mats:
        return np.full(n, np.nan)
    w0, w1 = _window(h, WINTER_MD)
    P = mats["precip_mm"][:, w0 : w1 + 1]
    need = _need(w0, w1)
    if "snowfall_cm" in mats:
        S = mats["snowfall_cm"][:, w0 : w1 + 1]
        both = np.isfinite(P) & np.isfinite(S)
        tot = np.where(both, P, 0).sum(axis=1)
        snow = np.where(both & (S >= 0.3), P, 0).sum(axis=1)
        ok = (both.sum(axis=1) >= need) & (tot >= 25) & past
        return np.where(ok, snow / np.where(tot > 0, tot, 1), np.nan)
    if "swe_mm" in mats:
        W = mats["swe_mm"][:, w0 - 1 : w1 + 1]
        gain = np.diff(W, axis=1)
        both = np.isfinite(P) & np.isfinite(gain)
        tot = np.where(both, P, 0).sum(axis=1)
        snow = np.where(both, np.clip(gain, 0, None), 0).sum(axis=1)
        ok = (both.sum(axis=1) >= need) & (tot >= 25) & past
        return np.where(ok, np.minimum(snow / np.where(tot > 0, tot, 1), 1.0), np.nan)
    return np.full(n, np.nan)


def complete_mask(seasons, M, hemisphere, current_season):
    w0, w1 = _window(hemisphere, WINDOW_MD)
    return (_present(M, w0, w1) >= _need(w0, w1)) & (seasons < current_season)


def climatology_rows(series_id, seasons, mats, hemisphere, current_season):
    rows = []
    for m in COVER_MEASURES:
        if m not in mats:
            continue
        M = mats[m]
        comp = complete_mask(seasons, M, hemisphere, current_season)
        norm = comp & (seasons >= NORMAL_FIRST) & (seasons <= NORMAL_LAST)
        nn = int(norm.sum())
        df = pd.DataFrame({"station_id": series_id, "measure": m.split("_")[0], "dos": np.arange(NDOS)})
        if nn >= MIN_CLIM_SEASONS:
            q = np.nanpercentile(M[norm], [10, 25, 50, 75, 90], axis=0)
            for i, p in enumerate(("p10", "p25", "p50", "p75", "p90")):
                df[p] = q[i]
        else:
            for p in ("p10", "p25", "p50", "p75", "p90"):
                df[p] = np.nan
        df["n_seasons"] = nn
        if comp.any():
            A = M[comp]
            sa = seasons[comp]
            allnan = np.isnan(A).all(axis=0)
            imin = np.nanargmin(np.where(np.isnan(A), np.inf, A), axis=0)
            imax = np.nanargmax(np.where(np.isnan(A), -np.inf, A), axis=0)
            cols = np.arange(NDOS)
            df["min"] = np.where(allnan, np.nan, A[imin, cols])
            df["min_season"] = pd.array(np.where(allnan, -1, sa[imin]), dtype="Int32")
            df["max"] = np.where(allnan, np.nan, A[imax, cols])
            df["max_season"] = pd.array(np.where(allnan, -1, sa[imax]), dtype="Int32")
            df.loc[allnan, ["min_season", "max_season"]] = pd.NA
            df["n_seasons_all"] = int(comp.sum())
        else:
            df["min"] = df["max"] = np.nan
            df["min_season"] = df["max_season"] = pd.array([pd.NA] * NDOS, dtype="Int32")
            df["n_seasons_all"] = 0
        if nn >= MIN_CLIM_SEASONS or comp.any():
            rows.append(df)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def now_row(series_id, seasons, mats, hemisphere, as_of, season_df, clim=None):
    """Today's value against normal (the climatology rows clim, as stored), last season, and the 5 closest past
    seasons."""
    h = hemisphere
    cur = int(season_of([as_of], h)[0])
    prim = primary_measure(mats)
    if prim not in COVER_MEASURES or cur not in seasons:
        return None
    ci = int(np.searchsorted(seasons, cur))
    M = mats[prim]
    today = int(dos_of([as_of], h)[0])
    d = latest_day(M[ci], today)
    if d is None:  # stale: nothing in the last two weeks
        return None
    val = M[ci, d]
    comp = complete_mask(seasons, M, h, cur)
    norm = comp & (seasons >= NORMAL_FIRST) & (seasons <= NORMAL_LAST)
    measure = prim.split("_")[0]
    out = {"station_id": series_id, "as_of": date_of(cur, d, h).date(), "dos": d, "measure": measure}
    for m in COVER_MEASURES:
        out[m] = float(mats[m][ci, d]) if m in mats and np.isfinite(mats[m][ci, d]) else None
    # against the normal as stored (the climatology rows), by the function the daily refresh uses too
    q = None
    if clim is not None and len(clim):
        r = clim[(clim["measure"] == measure) & (clim["dos"] == d)]
        q = r.iloc[0].to_dict() if len(r) else None
    out["median"], out["pct_of_median"], out["percentile"] = vs_normal(float(val), q, measure)
    out["n_seasons"] = int(norm.sum())
    li = np.where(seasons == cur - 1)[0]
    out["last_season_value"] = float(M[li[0], d]) if len(li) and np.isfinite(M[li[0], d]) else None
    # analogs
    a0 = md_dos(*ANALOG_FROM_MD[h], h)
    a0 = a0 if a0 <= d else 0
    cand = np.where(comp)[0]
    res = []
    cur_seg = M[ci, a0 : d + 1]
    for i in cand:
        seg = M[i, a0 : d + 1]
        both = np.isfinite(seg) & np.isfinite(cur_seg)
        if both.sum() < ANALOG_MIN_COVERAGE * len(seg):
            continue
        rmse = float(np.sqrt(np.mean((seg[both] - cur_seg[both]) ** 2)))
        res.append((rmse, int(seasons[i])))
    res.sort()
    sd = season_df.set_index("season") if season_df is not None and len(season_df) else None
    analogs = []
    for rmse, s in res[:ANALOG_K]:
        peak_col = "peak_swe_mm" if prim == "swe_mm" else "peak_depth_cm"
        r = sd.loc[s] if sd is not None and s in sd.index else None
        def g(c):
            if r is None or c not in r or pd.isna(r[c]):
                return None
            v = r[c]
            return v.date() if isinstance(v, pd.Timestamp) else round(float(v), 1)
        analogs.append({"season": s, "rmse": round(rmse, 2), "peak": g(peak_col), "peak_date": g(peak_col.replace("_mm", "_date").replace("_cm", "_date")),
                        "melt_out": g("melt_out"), "apr1_swe_mm": g("apr1_swe_mm")})
    out["analogs"] = analogs
    return out


def weekly_odds_rows(series_id, seasons, mats, hemisphere, current_season, first_season=NORMAL_FIRST):
    """Chance of a skiable base on a day of each week, and of a powder day in the week.

    Uses complete seasons from `first_season` to the last finished season.
    """
    rows = pd.DataFrame({"station_id": series_id, "week_of_season": np.arange(53)})
    wk = np.arange(NDOS) // 7
    base_m = "depth_cm" if "depth_cm" in mats else ("swe_mm" if "swe_mm" in mats else None)
    if "swe_mm" in mats and "depth_cm" in mats:
        # prefer the longer complete record
        cs = complete_mask(seasons, mats["swe_mm"], hemisphere, current_season) & (seasons >= first_season)
        cd = complete_mask(seasons, mats["depth_cm"], hemisphere, current_season) & (seasons >= first_season)
        base_m = "swe_mm" if cs.sum() > cd.sum() + 5 else "depth_cm"
    rows["base_measure"] = {"depth_cm": "depth_cm>=75", "swe_mm": "swe_mm>=200", None: None}[base_m]
    rows["p_base_ge_75cm"] = np.nan
    rows["n_seasons_base"] = 0
    if base_m:
        M = mats[base_m]
        sel = complete_mask(seasons, M, hemisphere, current_season) & (seasons >= first_season)
        thr = BASE_DEPTH_CM if base_m == "depth_cm" else BASE_SWE_MM
        if sel.any():
            A = M[sel]
            ind = np.where(np.isnan(A), np.nan, (A >= thr).astype(float))
            p = [np.nanmean(ind[:, wk == w]) if np.isfinite(ind[:, wk == w]).any() else np.nan for w in range(53)]
            rows["p_base_ge_75cm"] = p
            rows["n_seasons_base"] = int(sel.sum())
    rows["p_powder_day"] = np.nan
    rows["n_seasons_powder"] = 0
    if "snowfall_cm" in mats:
        S = mats["snowfall_cm"]
        sel = complete_mask(seasons, S, hemisphere, current_season) & (seasons >= first_season)
        if sel.any():
            A = S[sel]
            p = []
            for w in range(53):
                blk = A[:, wk == w]
                okw = np.isfinite(blk).sum(axis=1) >= max(1, int(0.7 * blk.shape[1]))
                if okw.sum() == 0:
                    p.append(np.nan)
                    continue
                hit = (np.nan_to_num(blk[okw], nan=-1) >= POWDER_CM).any(axis=1)
                p.append(float(hit.mean()))
            rows["p_powder_day"] = p
            rows["n_seasons_powder"] = int(sel.sum())
    if rows["p_base_ge_75cm"].isna().all() and rows["p_powder_day"].isna().all():
        return pd.DataFrame()
    return rows


def process_series(series_id: str, daily: pd.DataFrame, hemisphere: str, as_of, clim_digits: int | None = None) -> dict:
    """All derived rows for one station or cell. `as_of` is today's date (the build date). clim_digits rounds the
    stored normals (cells and the mountain model keep 0.1), before today is read against them."""
    as_of = pd.Timestamp(as_of)
    cur = int(season_of([as_of], hemisphere)[0])
    seasons, mats = to_matrices(daily, hemisphere)
    if not mats:
        return {}
    sea = season_rows(series_id, seasons, mats, hemisphere, cur)
    clim = climatology_rows(series_id, seasons, mats, hemisphere, cur)
    if clim_digits is not None and len(clim):
        for c in ("p10", "p25", "p50", "p75", "p90", "min", "max"):
            clim[c] = clim[c].round(clim_digits)
    now = now_row(series_id, seasons, mats, hemisphere, as_of, sea, clim)
    odds = weekly_odds_rows(series_id, seasons, mats, hemisphere, cur)
    return {"season": sea, "climatology": clim, "now": now, "weekly_odds": odds, "seasons": seasons, "mats": mats}


# ---------------------------------------------------------------------------------------------
# global builder (added 2026-12-03)
# Records, with the same columns and QC as pipeline/na/derive.py's records_rows (station_id,
# record_type, rank, value, unit, date, end_date, season), so records/global.parquet and
# records/na.parquet stack. The na builder may switch to this copy; until then keep the two in step.
# Also: records_rows_cells() for grid cells (no QC needed: model output has no spikes).
# ---------------------------------------------------------------------------------------------
RECORD_CAP = {"snowfall_24h": 195.0, "snowfall_3day": 400.0, "depth": 1200.0}
RECORD_UNIT = {"snowfall_24h": "cm", "snowfall_3day": "cm", "depth": "cm"}
RECORD_TOP = 3


def _record_top(sid, kind, s: pd.Series, hemisphere="N", min_gap=3):
    s = s[(s > 0) & (s <= RECORD_CAP[kind])].sort_values(ascending=False)
    picked = []
    for d, v in s.items():
        if all(abs((d - p).days) >= min_gap for p, _ in picked):
            picked.append((d, v))
        if len(picked) == RECORD_TOP:
            break
    out = []
    for i, (d, v) in enumerate(picked, 1):
        start = d - pd.Timedelta(days=2) if kind.endswith("3day") else d
        out.append({"station_id": sid, "record_type": kind, "rank": i, "value": round(float(v), 1),
                    "unit": RECORD_UNIT[kind], "date": start.date(), "end_date": d.date(),
                    "season": int(season_of([d], hemisphere)[0])})
    return out


def _not_spike(x: pd.Series) -> pd.Series:
    """A value counts only if the 3 days either side were measured (2 of 3 each side) and it is no
    more than 30% (+10 units) above the largest of them."""
    prev = x.shift(1).rolling(3, min_periods=2).max()
    nxt = x[::-1].shift(1).rolling(3, min_periods=2).max()[::-1]
    nb = pd.concat([prev, nxt], axis=1).max(axis=1)
    return prev.notna() & nxt.notna() & (x <= 1.3 * nb + 10)


def records_rows(sid, daily: pd.DataFrame, hemisphere="N", qc=True):
    """Biggest 24 h and 3-day snowfalls and deepest snowpacks (top 3, distinct storms).

    QC (stations): a snowfall counts only with a same-day rise in measured depth (and, where
    precipitation is measured, not 25 cm or more of snow on a dry day); a depth counts only if it is
    not a spike against the 3 days either side. Cells (qc=False) skip both checks.
    """
    d = daily.set_index(pd.DatetimeIndex(daily["date"])).asfreq("D")
    out = []
    has_depth = "depth_cm" in d and d["depth_cm"].notna().any()
    if "snowfall_cm" in d and d["snowfall_cm"].notna().any():
        sf = d["snowfall_cm"]
        if qc and has_depth:
            ok = (d["depth_cm"] - d["depth_cm"].shift(1)) > 0
            if "precip_mm" in d and d["precip_mm"].notna().any():
                ok &= ~((sf >= 25) & (d["precip_mm"] == 0))
            ok3 = ((d["depth_cm"] - d["depth_cm"].shift(3)) > 0) & ok.rolling(3, min_periods=1).max().astype(bool)
        elif qc:
            ok = ok3 = pd.Series(False, index=d.index)  # no depth to check against: no snowfall records
        else:
            ok = ok3 = pd.Series(True, index=d.index)
        out += _record_top(sid, "snowfall_24h", sf[ok], hemisphere)
        out += _record_top(sid, "snowfall_3day", sf.rolling(3, min_periods=3).sum()[ok3], hemisphere)
    if has_depth:
        x = d["depth_cm"]
        out += _record_top(sid, "depth", x[_not_spike(x)] if qc else x, hemisphere, min_gap=60)
    return out


# ---------------------------------------------------------------------------------------------
# Today against the normal, from the stored normals. now_row and the daily refresh (pipeline/daily)
# both use these, so a full refresh and a daily run give the same numbers for the same day.
# ---------------------------------------------------------------------------------------------
STALE_DAYS = 14  # no reading in this many days: no "today"
QUANTILE_KNOTS = (("min", 0.0), ("p10", 10.0), ("p25", 25.0), ("p50", 50.0), ("p75", 75.0), ("p90", 90.0), ("max", 100.0))


def latest_day(row: np.ndarray, today: int):
    """The last dos up to `today` with a value in this season's row, or None when it is more than STALE_DAYS old."""
    known = np.where(np.isfinite(row[: today + 1]))[0]
    if len(known) == 0 or today - int(known[-1]) > STALE_DAYS:
        return None
    return int(known[-1])


def percentile_from_quantiles(value, q) -> float | None:
    """Where `value` falls among the normal winters, in percent, read off the stored normals q (min, p10, p25, p50,
    p75, p90, max): linear between neighbouring knots, the middle of their percentiles when the value equals one or
    more knots, 0 below min and 100 above max. None when the value or a knot is missing."""
    xs = [q.get(k) for k, _ in QUANTILE_KNOTS]
    if value is None or not np.isfinite(value) or any(x is None or not np.isfinite(x) for x in xs):
        return None
    ps = [p for _, p in QUANTILE_KNOTS]
    eq = [p for x, p in zip(xs, ps) if x == value]
    if eq:
        return (min(eq) + max(eq)) / 2
    if value < xs[0]:
        return 0.0
    if value > xs[-1]:
        return 100.0
    for i in range(len(xs) - 1):
        if xs[i] < value < xs[i + 1]:
            return ps[i] + (ps[i + 1] - ps[i]) * (value - xs[i]) / (xs[i + 1] - xs[i])
    return None


def vs_normal(value, q, measure: str):
    """Today's value against its normal q (a mapping with p10..p90, min, max, n_seasons) for measure ('swe' or
    'depth'): (median, pct_of_median, percentile), each rounded to 0.1, None where there is no normal (the median
    stands without a value)."""
    p50 = None if q is None else q.get("p50")
    if p50 is None or not np.isfinite(p50) or (q.get("n_seasons") or 0) < MIN_CLIM_SEASONS:
        return None, None, None
    if value is None or not np.isfinite(value):
        return round(float(p50), 1), None, None
    floor = MIN_MEDIAN["swe_mm" if measure.startswith("swe") else "depth_cm"]
    pct = 100.0 * value / p50 if p50 >= floor else None
    perc = percentile_from_quantiles(value, q)
    return (round(float(p50), 1), None if pct is None else round(float(pct), 1),
            None if perc is None else round(float(perc), 1))


def one_per_dos(df: pd.DataFrame, key: list[str], value: str = "value", date: str = "date") -> pd.DataFrame:
    """One row per key in a day-by-day table whose key holds dos: a leap year's 29 Feb shares 28 Feb's dos, so the
    row with a value wins, and of two with values 28 Feb's, as to_matrices fills the normals. The full refresh's
    SQL does the same: QUALIFY row_number() OVER (PARTITION BY key ORDER BY value IS NULL, 29 Feb) = 1."""
    d = pd.to_datetime(df[date])
    rank = df[key].reset_index(drop=True).assign(_null=df[value].isna().to_numpy(),
                                                 _feb29=((d.dt.month == 2) & (d.dt.day == 29)).to_numpy())
    keep = rank.sort_values(["_null", "_feb29"], kind="stable").drop_duplicates(key).index
    return df.iloc[np.sort(keep.to_numpy())]
