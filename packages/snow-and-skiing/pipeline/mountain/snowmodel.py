"""The mountain snow model: a daily temperature-index snow model run at a chosen height from one ERA5-Land cell.

Inputs per target (a station's height, or a ski area's mid height) and day, from fetch.py:
  ERA5-Land 2 m temperature of the cell (daily mean, min, max, and the mean while it precipitated), the cell's model
  height (HSURF), and ERA5 (0.25 degree) precipitation at the nearest ERA5 cell.

Each day, at the target height z, with dz = z - cell height:
  1. Temperature: every temperature is lowered by LAPSE (C per km) times dz.
  2. Precipitation: P x PMULT x clip(1 + PGRAD x dz_km, 0.5, PCAP), so it grows with height up to a cap.
  3. Rain or snow: the snow share falls linearly from 1 at TSNOW - 1 C to 0 at TSNOW + 1 C, on the temperature
     while it precipitated (the daily mean when the reanalysis has no precipitating hour).
  4. Melt: DDF x positive degree-days. Degree-days above 0 C come from the day's min and max as a straight-line
     daily cycle (Tmax^2 / (2 (Tmax - Tmin)) when it crosses 0 C). DDF follows the sun: DDF_MAX at the summer
     solstice, DDF_MAX x DDF_WINTER_SHARE at the winter one, a sine between.
  5. Snow water: SWE = SWE + snow - melt, never below 0, capped at 5,000 mm (glacier guard).
  6. Depth: fresh snow arrives at a temperature-dependent density (Hedstrom and Pomeroy 1998, 68 to 200 kg/m3); the
     whole pack then settles toward RHO_MAX (dry) or RHO_WET (a melt day) at the rate SETTLE per day.
     Depth (cm) = 100 x SWE (mm) / density (kg/m3).

Tuned parameters are in PARAMS (set by tune.py, logged in design/mountain-model.md); the rest are fixed.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import pandas as pd

PKG = Path(__file__).resolve().parents[2]
WORK = PKG / "data-local" / "work" / "mountain"
MET = WORK / "met"
TABLES = Path(os.environ.get("SNOWLINE_TABLES", PKG / "data-local" / "tables"))
START = pd.Timestamp("1990-01-01")

RAMP_WIDTH_C = 2.0
RHO_WET = 450.0
SWE_CAP_MM = 5000.0


@dataclass
class Params:
    lapse_c_per_km: float = 6.5
    pgrad_per_km: float = 0.5
    pcap: float = 2.0
    pmult: float = 1.0
    tsnow_c: float = 1.0
    ddf_max: float = 5.0  # mm per C per day at the summer solstice
    ddf_winter_share: float = 0.4
    rho_max: float = 330.0  # kg/m3, dry settled snow
    settle_per_day: float = 0.05

    def as_dict(self):
        return asdict(self)


TUNED = ("lapse_c_per_km", "pgrad_per_km", "pcap", "pmult", "tsnow_c", "ddf_max", "rho_max", "settle_per_day")
BOUNDS = {
    "lapse_c_per_km": (3.0, 9.0),
    "pgrad_per_km": (0.0, 1.5),
    "pcap": (1.0, 3.0),
    "pmult": (0.6, 2.0),
    "tsnow_c": (-1.0, 3.0),
    "ddf_max": (1.5, 9.0),
    "rho_max": (200.0, 450.0),
    "settle_per_day": (0.005, 0.3),
}


# ---------------------------------------------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------------------------------------------
def met_last_day(con=None):
    import duckdb

    con = con or duckdb.connect()
    q = f"""SELECT max(date) FROM read_parquet('{MET}/t/*.parquet') WHERE tmin_c IS NOT NULL AND NOT isnan(tmin_c)"""
    t = con.execute(q).fetchone()[0]
    p = con.execute(f"SELECT max(date) FROM read_parquet('{MET}/p/*.parquet') WHERE NOT isnan(precip_mm)").fetchone()[0]
    return pd.Timestamp(min(t, p))


def load_met(cells: list[str], end: pd.Timestamp, con=None):
    """Arrays [len(cells), D] of tmean, tmin, tmax, tpw (NaN when dry), precip, for START..end."""
    import duckdb

    con = con or duckdb.connect()
    con.execute("SET threads=4; SET memory_limit='4GB'")
    cm = pd.read_parquet(WORK.parent / "global" / "era5" / "cells.parquet")[["era5_cell", "sf_cell"]]
    cm = cm[cm["era5_cell"].isin(set(cells))]
    con.register("cm", cm)
    con.register("want", pd.DataFrame({"era5_cell": cells, "k": np.arange(len(cells))}))
    df = con.execute(f"""
        SELECT w.k, date_diff('day', DATE '{START.date()}', t.date) AS d, t.tmean_c, t.tmin_c, t.tmax_c, t.tpw_c, p.precip_mm
        FROM read_parquet('{MET}/t/*.parquet') t JOIN want w USING (era5_cell) JOIN cm USING (era5_cell)
        LEFT JOIN read_parquet('{MET}/p/*.parquet') p ON p.sf_cell = cm.sf_cell AND p.date = t.date
        WHERE t.date BETWEEN DATE '{START.date()}' AND DATE '{end.date()}'""").fetchnumpy()
    D = (end - START).days + 1
    K = len(cells)
    out = {}
    for c in ("tmean_c", "tmin_c", "tmax_c", "tpw_c", "precip_mm"):
        a = np.full((K, D), np.nan, dtype=np.float32)
        v = np.asarray(df[c], dtype=np.float32)
        a[np.asarray(df["k"]), np.asarray(df["d"])] = v
        out[c] = a
    out["dates"] = pd.date_range(START, end, freq="D")
    return out


def ifs_last_day(cells: list[str], con=None):
    """Last day the IFS gap-fill files hold for every one of these cells (None when there are none)."""
    import duckdb

    if not list((MET / "ifs").glob("*.parquet")):
        return None
    con = con or duckdb.connect()
    con.register("want_c", pd.DataFrame({"era5_cell": cells}))
    r = con.execute(f"""SELECT min(last) FROM (SELECT w.era5_cell, max(i.date) AS last FROM want_c w
                        LEFT JOIN read_parquet('{MET}/ifs/*.parquet') i USING (era5_cell) GROUP BY 1)""").fetchone()[0]
    return None if r is None else pd.Timestamp(r)


def load_ifs(cells: list[str], start: pd.Timestamp, end: pd.Timestamp, lapse_c_per_km: float, con=None):
    """IFS daily arrays [K, D] for start..end, temperatures moved from the IFS height to the ERA5-Land cell height."""
    import duckdb

    con = con or duckdb.connect()
    con.register("want", pd.DataFrame({"era5_cell": cells, "k": np.arange(len(cells))}))
    df = con.execute(f"""
        SELECT w.k, date_diff('day', DATE '{start.date()}', i.date) AS d, i.tmean_c, i.tmin_c, i.tmax_c, i.tpw_c, i.precip_mm, i.ifs_elev_m
        FROM read_parquet('{MET}/ifs/*.parquet') i JOIN want w USING (era5_cell)
        WHERE i.date BETWEEN DATE '{start.date()}' AND DATE '{end.date()}'""").fetchnumpy()
    zc = cell_heights(cells)
    D = (end - start).days + 1
    out = {}
    k, d = np.asarray(df["k"]), np.asarray(df["d"])
    shift = lapse_c_per_km * (np.asarray(df["ifs_elev_m"], float) - zc[k]) / 1000.0
    for c in ("tmean_c", "tmin_c", "tmax_c", "tpw_c", "precip_mm"):
        a = np.full((len(cells), D), np.nan, dtype=np.float32)
        v = np.asarray(df[c], dtype=np.float64)
        a[k, d] = (v + shift if c != "precip_mm" else v).astype(np.float32)
        out[c] = a
    out["dates"] = pd.date_range(start, end, freq="D")
    return out


def append_met(met: dict, more: dict) -> dict:
    out = {c: np.concatenate([met[c], more[c]], axis=1) for c in ("tmean_c", "tmin_c", "tmax_c", "tpw_c", "precip_mm")}
    out["dates"] = met["dates"].append(more["dates"])
    return out


def cell_heights(cells: list[str]) -> np.ndarray:
    c = pd.read_parquet(TABLES / "cells.parquet")[["era5_cell", "cell_elev_m"]].set_index("era5_cell")["cell_elev_m"]
    return c.reindex(cells).to_numpy(dtype=float)


# ---------------------------------------------------------------------------------------------------------------
# The model
# ---------------------------------------------------------------------------------------------------------------
def run(p: Params, met: dict, dz_m: np.ndarray, south: np.ndarray, rows=None, init=None, snaps=None):
    """Daily SWE (mm) and depth (cm), arrays [K, D] float32. `dz_m` target minus cell height, `south` bool [K].

    init: (swe, density) to start from instead of bare ground. snaps: day indices whose end-of-day (swe, density)
    are returned as a third value {day: (swe, density)}.
    """
    sl = slice(None) if rows is None else rows
    Tm, Tn, Tx, Tp, P = (met[c][sl] for c in ("tmean_c", "tmin_c", "tmax_c", "tpw_c", "precip_mm"))
    dz = np.asarray(dz_m, dtype=np.float32)[:, None]
    K, D = Tm.shape
    adj = (p.lapse_c_per_km * dz / 1000.0).astype(np.float32)
    doy = met["dates"].dayofyear.to_numpy()
    # DDF by day of year: max at the summer solstice of each hemisphere
    ph = 2 * math.pi * (doy - 81) / 365.0
    season = (1 + np.sin(ph)) / 2  # 1 at 21 Jun, 0 at 21 Dec
    lo = p.ddf_max * p.ddf_winter_share
    ddf_n = lo + (p.ddf_max - lo) * season
    ddf_s = lo + (p.ddf_max - lo) * (1 - season)
    ddf = np.where(np.asarray(south)[:, None], ddf_s[None, :], ddf_n[None, :]).astype(np.float32)
    pf = np.clip(1 + p.pgrad_per_km * dz / 1000.0, 0.5, p.pcap).astype(np.float32) * p.pmult
    swe = np.zeros(K, np.float32) if init is None else init[0].astype(np.float32).copy()
    rho = np.full(K, 100.0, np.float32) if init is None else init[1].astype(np.float32).copy()
    snapset = set(snaps or [])
    states = {}
    SWE = np.empty((K, D), np.float32)
    DEP = np.empty((K, D), np.float32)
    keep = math.exp(-p.settle_per_day)
    for t in range(D):
        tm = Tm[:, t] - adj[:, 0]
        tx = Tx[:, t] - adj[:, 0]
        tn = Tn[:, t] - adj[:, 0]
        tp = Tp[:, t]
        tp = np.where(np.isnan(tp), Tm[:, t], tp) - adj[:, 0]
        pr = np.nan_to_num(P[:, t], nan=0.0) * pf[:, 0]
        frac = np.nan_to_num(np.clip(0.5 - (tp - p.tsnow_c) / RAMP_WIDTH_C, 0.0, 1.0), nan=0.0)
        snow = pr * frac
        # positive degree-days from a straight-line daily cycle
        span = np.maximum(tx - tn, 0.1)
        pdd = np.where(tx <= 0, 0.0, np.where(tn >= 0, tm, tx * tx / (2 * span)))
        pdd = np.nan_to_num(pdd, nan=0.0)
        rho_new = np.nan_to_num(np.clip(67.92 + 51.25 * np.exp(np.minimum(tp, 3.0) / 2.59), 50.0, 200.0), nan=100.0)
        vol = np.where(swe > 0, swe / rho, 0.0) + snow / rho_new
        tot = swe + snow
        rho_b = np.where(vol > 0, tot / np.maximum(vol, 1e-6), 100.0)
        melt = np.minimum(tot, ddf[:, t] * pdd)
        swe = np.minimum(tot - melt, SWE_CAP_MM)
        target = np.where(pdd > 0.5, RHO_WET, p.rho_max)
        rho_b = target - (target - rho_b) * keep
        rho = np.where(swe > 0, rho_b, 100.0).astype(np.float32)
        swe = swe.astype(np.float32)
        SWE[:, t] = swe
        DEP[:, t] = 100.0 * swe / rho
        if t in snapset:
            states[t] = (swe.copy(), rho.copy())
    if snaps is not None:
        return SWE, DEP, states
    return SWE, DEP


# ---------------------------------------------------------------------------------------------------------------
# Season matrices and scores (the app's definitions, see pipeline/shared/seasons.py and model/snow_pages.malloy)
# ---------------------------------------------------------------------------------------------------------------
import sys  # noqa: E402

sys.path.insert(0, str(PKG / "pipeline"))
from shared import seasons as S  # noqa: E402

# seasons 1991 to the last complete one (seasons are labelled by their start year; the current one began on 1 Aug)
_t = __import__("datetime").date.today()
FIRST_SEASON, LAST_SEASON = 1991, (_t.year - (_t.month < 8)) - 1
WEEKS = np.arange(13, 44)  # 31 Oct to 4 Jun (north); 1 May to 3 Dec (south): the ski season and its edges
PCT_DOS = np.arange(122, 270, 7)  # 1 Dec to 27 Apr (north), 1 Jun to 27 Oct (south), weekly


class Calendar:
    def __init__(self, dates: pd.DatetimeIndex):
        self.dates = dates
        self.idx = {}
        for h in ("N", "S"):
            s = S.season_of(dates, h)
            d = S.dos_of(dates, h).astype(int)
            ok = ~((dates.month == 2) & (dates.day == 29)) & (s >= FIRST_SEASON) & (s <= LAST_SEASON)
            self.idx[h] = (np.where(ok)[0], s[ok] - FIRST_SEASON, d[ok])
        self.ns = LAST_SEASON - FIRST_SEASON + 1

    def matrix(self, X: np.ndarray, south: np.ndarray) -> np.ndarray:
        """[K, D] -> [K, seasons, 365] (NaN where no value)."""
        K = X.shape[0]
        M = np.full((K, self.ns, 365), np.nan, np.float32)
        for h, sel in (("N", ~south), ("S", south)):
            if not sel.any():
                continue
            ti, si, di = self.idx[h]
            rows = np.where(sel)[0]
            M[rows[:, None], si[None, :], di[None, :]] = X[rows][:, ti]
        return M


def complete_seasons(M_obs: np.ndarray, south: np.ndarray) -> np.ndarray:
    """[K, seasons] bool: 90% of the in-season window present (shared rule)."""
    out = np.zeros(M_obs.shape[:2], bool)
    for h, sel in (("N", ~south), ("S", south)):
        w0, w1 = S._window(h, S.WINDOW_MD)
        need = S._need(w0, w1)
        out[sel] = np.isfinite(M_obs[sel, :, w0 : w1 + 1]).sum(axis=2) >= need
    return out


def scores(M_obs, M_src, comp, base_thr, deep_thr, rank=True):
    """Per-target scores of a source against the observations, on the same days and complete seasons.

    Returns a DataFrame: peak_obs, peak_src (median season peak), base_days_obs, base_days_src (median over complete
    1991-2020 seasons, else all complete seasons, of days at or above deep_thr), p_base_mae (mean over WEEKS of the
    absolute difference in the weekly chance of a day at or above base_thr), pct_rho (Spearman correlation of the
    percentile of each date's value against its own 1991-2020 normal), n_seasons.
    """
    from scipy.stats import spearmanr

    K, NS, _ = M_obs.shape
    seasons = np.arange(FIRST_SEASON, LAST_SEASON + 1)
    src = np.where(np.isnan(M_obs), np.nan, M_src)
    res = {k: np.full(K, np.nan) for k in ("peak_obs", "peak_src", "base_days_obs", "base_days_src", "p_base_mae", "pct_rho")}
    res["n_seasons"] = comp.sum(axis=1)
    norm = (seasons >= 1991) & (seasons <= 2020)
    wk = np.arange(365) // 7
    bt = np.asarray(base_thr, float)
    dt = np.asarray(deep_thr, float)
    for k in range(K):
        c = comp[k]
        if c.sum() < 5:
            continue
        O, X = M_obs[k, c], src[k, c]
        with np.errstate(all="ignore"):
            res["peak_obs"][k] = np.median(np.nanmax(O, axis=1))
            res["peak_src"][k] = np.median(np.nanmax(X, axis=1))
            cn = norm[c] if norm[c].sum() >= 10 else np.ones(c.sum(), bool)
            res["base_days_obs"][k] = np.median((np.nan_to_num(O[cn], nan=-1) >= dt[k, 0]).sum(axis=1))
            res["base_days_src"][k] = np.median((np.nan_to_num(X[cn], nan=-1) >= dt[k, 1]).sum(axis=1))
            io = np.where(np.isnan(O), np.nan, (O >= bt[k, 0]).astype(float))
            ix = np.where(np.isnan(X), np.nan, (X >= bt[k, 1]).astype(float))
            po = np.array([np.nanmean(io[:, wk == w]) for w in WEEKS])
            px = np.array([np.nanmean(ix[:, wk == w]) for w in WEEKS])
            ok = np.isfinite(po) & np.isfinite(px)
            if ok.sum() >= 10:
                res["p_base_mae"][k] = np.mean(np.abs(po[ok] - px[ok]))
        if rank:
            cnorm = c & norm
            if cnorm.sum() < 10:
                continue
            A, B = M_obs[k][:, PCT_DOS], src[k][:, PCT_DOS]
            both = np.isfinite(A) & np.isfinite(B)
            Ra = np.where(both & cnorm[:, None], A, np.nan)  # the normal: 1991-2020 complete seasons
            Rb = np.where(both & cnorm[:, None], B, np.nan)
            nref = np.isfinite(Ra).sum(axis=0)
            okj = nref >= 10

            def pct(X, R):
                lt = (R[None, :, :] < X[:, None, :]).sum(axis=1)
                eq = (R[None, :, :] == X[:, None, :]).sum(axis=1)
                return (lt + 0.5 * eq) / np.maximum(nref, 1)[None, :]

            sel = both & c[:, None] & okj[None, :]
            pa_, pb_ = pct(A, Ra)[sel], pct(B, Rb)[sel]
            if len(pa_) >= 30 and np.std(pa_) > 0 and np.std(pb_) > 0:
                res["pct_rho"][k] = spearmanr(pa_, pb_).statistic
    return pd.DataFrame(res)
