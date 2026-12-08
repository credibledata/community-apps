"""Derived station tables for the na sources, using pipeline/shared/seasons.py.

Reads tables/station_daily/{snotel,ghcnd,eccc,bc_pillow,canswe}.parquet and tables/stations/na.parquet. Writes
  station_season/na.parquet, station_climatology/na.parquet, station_now/na.parquet,
  station_weekly_odds/na.parquet, records/na.parquet, region_early_vs_april.parquet
"""
from __future__ import annotations

import os
import sys
from multiprocessing import get_context

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NAWORK, TABLES, TODAY, log  # noqa: E402
from shared import seasons as S  # noqa: E402

SOURCES = ["snotel", "ghcnd", "eccc", "bc_pillow", "canswe"]
DAILY = TABLES / "station_daily"
BATCH = 120
CAP = {"snowfall_24h": 195.0, "snowfall_3day": 400.0, "depth": 1200.0, "swe": 4000.0, "swe_gain_24h": 250.0, "swe_gain_3day": 500.0}
UNIT = {"snowfall_24h": "cm", "snowfall_3day": "cm", "depth": "cm", "swe": "mm", "swe_gain_24h": "mm", "swe_gain_3day": "mm"}
TOP = 3


def _top(sid, kind, s: pd.Series, end=None, min_gap=3):
    """Top values of a date-indexed series, at least `min_gap` days apart (one storm, one record)."""
    s = s[(s > 0) & (s <= CAP[kind])].sort_values(ascending=False)
    picked = []
    for d, v in s.items():
        if all(abs((d - p).days) >= min_gap for p, _ in picked):
            picked.append((d, v))
        if len(picked) == TOP + 2:
            break
    # a lone value more than twice the next one at the same station is an error more often than a storm
    while len(picked) >= 2 and picked[0][1] > 2 * picked[1][1]:
        picked.pop(0)
    picked = picked[:TOP]
    out = []
    for i, (d, v) in enumerate(picked, 1):
        start = d - pd.Timedelta(days=2) if kind.endswith("3day") else d
        out.append({"station_id": sid, "record_type": kind, "rank": i, "value": round(float(v), 1), "unit": UNIT[kind],
                    "date": start.date(), "end_date": d.date(), "season": int(S.season_of([d], "N")[0])})
    return out


def _not_spike(x: pd.Series) -> pd.Series:
    """A value counts only if the 3 days either side were measured (2 of 3 each side) and it is no more than
    30% (+10 units) above the largest of them."""
    prev = x.shift(1).rolling(3, min_periods=2).max()
    nxt = x[::-1].shift(1).rolling(3, min_periods=2).max()[::-1]
    nb = pd.concat([prev, nxt], axis=1).max(axis=1)
    return prev.notna() & nxt.notna() & (x <= 1.3 * nb + 10)


def records_rows(sid, d: pd.DataFrame, source: str):
    d = d.set_index(pd.DatetimeIndex(d["date"])).asfreq("D")
    out = []
    if d["snowfall_cm"].notna().any():
        sf = d["snowfall_cm"]
        dj = d["depth_cm"] - d["depth_cm"].shift(1)
        ok = dj > 0  # a same-day jump in measured depth
        if "precip_mm" in d and d["precip_mm"].notna().any():
            ok &= ~((sf >= 25) & (d["precip_mm"] == 0))
        out += _top(sid, "snowfall_24h", sf[ok])
        s3 = sf.rolling(3, min_periods=3).sum()
        ok3 = (d["depth_cm"] - d["depth_cm"].shift(3)) > 0
        ok3 &= ok.rolling(3, min_periods=1).max().astype(bool)
        out += _top(sid, "snowfall_3day", s3[ok3])
    if d["depth_cm"].notna().any():
        x = d["depth_cm"]
        ok = _not_spike(x)
        if d["swe_mm"].notna().any():  # where SWE is measured the same day, the density must be believable
            dens = d["swe_mm"] / (10 * x)
            ok &= ~(dens.notna() & ((dens < 0.08) | (dens > 0.65)))
        out += _top(sid, "depth", x[ok], min_gap=60)
    if d["swe_mm"].notna().any() and source in ("snotel", "bc_pillow"):
        w = d["swe_mm"]
        out += _top(sid, "swe", w[_not_spike(w)], min_gap=60)
        # Start-of-day SWE: the gain from day D to D+1 fell on day D. Shift so each gain is dated by its day.
        g1 = (w.shift(-1) - w)
        persist = (w.shift(-3) - w) >= 0.7 * g1  # still there two days later
        winter = pd.Series(d.index.month.isin([10, 11, 12, 1, 2, 3, 4, 5]), index=d.index)
        ok = persist & (g1 <= CAP["swe_gain_24h"]) & winter
        if source == "snotel" and d["precip_mm"].notna().any():
            p = d["precip_mm"].rolling(3, center=True, min_periods=1).sum()
            ok &= p >= 0.5 * g1
        out += _top(sid, "swe_gain_24h", g1[ok])
        g3 = (w.shift(-1) - w.shift(2))  # three days ending on day D
        ok3 = ((w.shift(-3) - w.shift(2)) >= 0.7 * g3) & (g3 <= CAP["swe_gain_3day"]) & winter
        out += _top(sid, "swe_gain_3day", g3[ok3])
    return out


def work(args):
    source, ids = args
    import duckdb

    con = duckdb.connect()
    con.execute("SET threads=1; SET memory_limit='900MB'")
    lst = ",".join(f"'{i}'" for i in ids)
    df = con.execute(f"SELECT * FROM '{DAILY}/{source}.parquet' WHERE station_id IN ({lst}) ORDER BY station_id, date").df()
    res = {"season": [], "climatology": [], "now": [], "weekly_odds": [], "records": []}
    for sid, g in df.groupby("station_id", sort=False):
        g = g.copy()
        g["date"] = pd.to_datetime(g["date"])
        r = S.process_series(sid, g, "N", TODAY)
        if not r:
            continue
        for k in ("season", "climatology", "weekly_odds"):
            if isinstance(r[k], pd.DataFrame) and len(r[k]):
                res[k].append(r[k])
        if r["now"]:
            res["now"].append(r["now"])
        res["records"] += records_rows(sid, g, source)
    out = {k: (pd.concat(v, ignore_index=True) if v and k not in ("now", "records") else v) for k, v in res.items()}
    for k in ("season", "climatology", "weekly_odds"):
        if isinstance(out[k], pd.DataFrame):
            out[k]["source"] = source
    return out


def clean_records(rec, season):
    """Station-level outlier pass: a deepest-snowpack or biggest-SWE record more than 3 times the station's
    median season peak (complete seasons, 5 or more) and over it by 100 cm (300 mm SWE) is dropped, as is a depth record in Jul-Sep; then re-rank."""
    comp = season[season["complete"]]
    med = comp.groupby("station_id").agg(n=("season", "size"), pd_=("peak_depth_cm", "median"), ps=("peak_swe_mm", "median"))
    r = rec.merge(med, left_on="station_id", right_index=True, how="left")
    bad = ((r["record_type"] == "depth") & (r["n"] >= 5) & (r["value"] > 3 * r["pd_"]) & (r["value"] > r["pd_"] + 100)) | \
          ((r["record_type"] == "swe") & (r["n"] >= 5) & (r["value"] > 3 * r["ps"]) & (r["value"] > r["ps"] + 300)) | \
          ((r["record_type"] == "depth") & pd.to_datetime(r["date"]).dt.month.isin([7, 8, 9]))
    log("records dropped by the station-level outlier pass", int(bad.sum()))
    r = r[~bad].drop(columns=["n", "pd_", "ps"])
    r["rank"] = r.groupby(["station_id", "record_type"])["value"].rank(method="first", ascending=False).astype(int)
    return r.sort_values(["station_id", "record_type", "rank"]).reset_index(drop=True)


def region_table(season, clim):
    """Rank correlation between percent of median SWE in early December (and 1 Jan) and on 1 April."""
    st = pd.read_parquet(TABLES / "stations" / "na.parquet")
    st = st[st["source"].isin(["snotel", "bc_pillow"])][["station_id", "source", "admin_region"]]
    group = {"CO": "Rockies US", "UT": "Rockies US", "WY": "Rockies US", "MT": "Rockies US", "ID": "Rockies US", "NM": "Rockies US",
             "AZ": "Rockies US", "SD": "Rockies US", "CA": "Sierra and Cascades", "OR": "Sierra and Cascades",
             "WA": "Sierra and Cascades", "NV": "Sierra and Cascades", "AK": "Alaska", "BC": "BC and Alberta"}
    st["ski_region"] = st["admin_region"].map(group)
    daily = pd.concat([pd.read_parquet(DAILY / f"{s}.parquet", columns=["station_id", "season", "dos", "swe_mm"],
                                       filters=[("dos", "in", [S.md_dos(12, 3), S.md_dos(1, 1), S.md_dos(4, 1)])])
                       for s in ("snotel", "bc_pillow")])
    med = clim[(clim["measure"] == "swe") & clim["p50"].notna()][["station_id", "dos", "p50"]]
    x = daily.merge(med, on=["station_id", "dos"])
    x = x[x["p50"] >= 10]
    x["pct"] = 100 * x["swe_mm"] / x["p50"]
    comp = season[season["complete"]][["station_id", "season"]]
    x = x.merge(comp, on=["station_id", "season"])
    piv = x.pivot_table(index=["station_id", "season"], columns="dos", values="pct").reset_index()
    piv = piv.merge(st, on="station_id")
    apr = S.md_dos(4, 1)
    rows = []
    for early_md, early in (("12-03", S.md_dos(12, 3)), ("01-01", S.md_dos(1, 1))):
        if early not in piv.columns:
            continue
        p = piv[piv[early].notna() & piv[apr].notna()]
        for rtype, col in (("state_or_province", "admin_region"), ("ski_region", "ski_region")):
            for reg, g in p.groupby(col):
                if len(g) < 20:
                    continue
                idx = g.groupby("season")[[early, apr]].median()
                idx = idx[g.groupby("season").size() >= 3]
                rows.append({"region_type": rtype, "region": reg, "early_date": early_md, "late_date": "04-01",
                             "n_sites": g["station_id"].nunique(), "n_site_seasons": len(g),
                             "rho_site_seasons": round(float(g[[early, apr]].corr(method="spearman").iloc[0, 1]), 3),
                             "n_seasons": len(idx),
                             "rho_regional_index": round(float(idx.corr(method="spearman").iloc[0, 1]), 3) if len(idx) >= 10 else None,
                             "first_season": int(g["season"].min()), "last_season": int(g["season"].max()),
                             "share_below_70_early_ending_below_90": round(float((g.loc[g[early] < 70, apr] < 90).mean()), 3) if (g[early] < 70).sum() >= 10 else None,
                             "n_below_70_early": int((g[early] < 70).sum())})
    df = pd.DataFrame(rows)
    df.to_parquet(TABLES / "region_early_vs_april.parquet", index=False)
    log("region_early_vs_april", len(df))


def main():
    import duckdb

    jobs = []
    for src in SOURCES:
        f = DAILY / f"{src}.parquet"
        if not f.exists():
            log("missing", f)
            continue
        ids = [r[0] for r in duckdb.sql(f"SELECT DISTINCT station_id FROM '{f}' ORDER BY 1").fetchall()]
        jobs += [(src, ids[i : i + BATCH]) for i in range(0, len(ids), BATCH)]
    log("jobs", len(jobs))
    acc = {"season": [], "climatology": [], "now": [], "weekly_odds": [], "records": []}
    with get_context("spawn").Pool(3) as pool:
        for i, out in enumerate(pool.imap_unordered(work, jobs)):
            for k in acc:
                if isinstance(out[k], pd.DataFrame):
                    acc[k].append(out[k])
                elif out[k]:
                    acc[k] += out[k]
            if i % 10 == 0:
                log("batch", i + 1, "of", len(jobs))
    season = pd.concat(acc["season"], ignore_index=True)
    # at pillows the SWE-gain version of snow_fraction runs near 1 (gauge undercatch): not informative, so null
    season.loc[season["source"].isin(["snotel", "bc_pillow", "canswe"]), "snow_fraction"] = np.nan
    clim = pd.concat(acc["climatology"], ignore_index=True)
    odds = pd.concat(acc["weekly_odds"], ignore_index=True)
    # NRCS official 1991-2020 daily medians beside ours (SNOTEL only)
    nm = pd.read_parquet(NAWORK / "snotel_nrcs_median.parquet")
    nm = pd.concat([nm[["station_id", "dos", "swe_median_mm"]].rename(columns={"swe_median_mm": "official_median"}).assign(measure="swe"),
                    nm[["station_id", "dos", "depth_median_mm"]].rename(columns={"depth_median_mm": "official_median"}).assign(measure="depth")])
    clim = clim.merge(nm, on=["station_id", "measure", "dos"], how="left")
    now = pd.DataFrame(acc["now"])
    rec = clean_records(pd.DataFrame(acc["records"]), season)
    for name, df in (("station_season", season), ("station_climatology", clim), ("station_now", now),
                     ("station_weekly_odds", odds), ("records", rec)):
        d = TABLES / name
        d.mkdir(exist_ok=True)
        df.to_parquet(d / "na.parquet", index=False)
        log(name, len(df))
    region_table(season, clim)


if __name__ == "__main__":
    main()
