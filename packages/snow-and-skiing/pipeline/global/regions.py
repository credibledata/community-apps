"""region_year_clock and snowline_decade.

region_year_clock: per ski region and day of season, the typical (1991-2020 median) ERA5-Land snow
depth across the region's operating ski areas, the share of those areas whose normal is 30 cm or
more, and the same two numbers for this season so far. Each area counts once (through its cell);
glacier-like cells are left out.

snowline_decade: the elevation where a typical season (the decade's median) reaches 100 days with
at least 30 cm of snow on the ground, by decade: a logistic fit, across stations (Swiss, Austrian,
French networks) or ERA5-Land cells holding ski areas (by ski region), of whether a site's
decade-median season reaches 100 such days, read where the chance is one half, with a bootstrap
range (200 resamples of the sites). Null when the sites do not bracket it.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck, log, today, write_table  # noqa: E402
from shared import seasons as S  # noqa: E402

TARGET_DAYS = 100
MIN_SEASONS_PER_DECADE = 5
MIN_SITES = 12
RNG = np.random.default_rng(20261203)


def region_year_clock():
    con = duck()
    as_of = today()
    areas = con.execute(f"""
        SELECT a.area_id, a.ski_region, a.hemisphere, a.era5_cell
        FROM '{TABLES / 'ski_areas.parquet'}' a JOIN '{TABLES / 'cells.parquet'}' c USING (era5_cell)
        WHERE a.status = 'operating' AND a.ski_region IS NOT NULL AND NOT c.glacier_like""").df()
    areas["ski_region"] = np.where(areas["ski_region"] == "other",
                                   "other (" + areas["hemisphere"] + ")", areas["ski_region"])
    hemi = areas.groupby("ski_region")["hemisphere"].agg(lambda s: s.mode().iloc[0])
    areas = areas[areas["hemisphere"] == areas["ski_region"].map(hemi)]
    con.register("areas_df", areas)
    clim = con.execute(f"""
        SELECT a.ski_region, c.dos, a.area_id, c.p50
        FROM areas_df a JOIN '{TABLES / 'cell_climatology.parquet'}' c ON c.era5_cell = a.era5_cell
        WHERE c.measure = 'depth'""").df()
    cur_n = int(S.season_of([as_of], "N")[0])
    cur_s = int(S.season_of([as_of], "S")[0])
    now = con.execute(f"""
        SELECT a.ski_region, d.dos, a.area_id, d.depth_cm
        FROM areas_df a JOIN read_parquet('{TABLES}/cell_daily/*.parquet') d ON d.era5_cell = a.era5_cell
        WHERE d.season = CASE WHEN a.hemisphere = 'south' THEN {cur_s} ELSE {cur_n} END
          AND d.depth_cm IS NOT NULL""").df()
    g = clim.groupby(["ski_region", "dos"])
    out = pd.DataFrame({
        "median_depth_cm": g["p50"].median(),
        "share_areas_ge_30cm": g["p50"].apply(lambda s: float((s >= 30).mean())),
        "n_areas": g["area_id"].nunique(),
    }).reset_index()
    if len(now):
        gn = now.groupby(["ski_region", "dos"])
        nn = pd.DataFrame({
            "this_season_depth_cm": gn["depth_cm"].median(),
            "this_season_share_ge_30cm": gn["depth_cm"].apply(lambda s: float((s >= 30).mean())),
        }).reset_index()
        out = out.merge(nn, on=["ski_region", "dos"], how="left")
    out["hemisphere"] = out["ski_region"].map(hemi)
    out["season"] = np.where(out["hemisphere"] == "south", cur_s, cur_n)
    out["calendar_date"] = [S.date_of(s, d, "S" if h == "south" else "N").date()
                            for s, d, h in zip(out["season"], out["dos"], out["hemisphere"])]
    out["n_cells"] = out["ski_region"].map(areas.groupby("ski_region")["era5_cell"].nunique())
    for c in ("median_depth_cm", "this_season_depth_cm"):
        out[c] = out[c].round(1)
    out = out[["ski_region", "hemisphere", "dos", "calendar_date", "median_depth_cm", "share_areas_ge_30cm",
               "season", "this_season_depth_cm", "this_season_share_ge_30cm", "n_areas", "n_cells"]]
    write_table(out.sort_values(["ski_region", "dos"]), "region_year_clock")


MIN_PER_SIDE = 5  # sites below and above the line, and sites in each class (reaching 100 days or not)
EDGE_Q = (0.05, 0.95)  # the line must fall inside the middle 90% of the sites' elevations
MIN_BOOT_OK = 0.7  # share of bootstrap resamples that must give a line inside the data
MAX_BOOT_SPREAD_M = 450  # p10 to p90 of the bootstrap wider than this: unstable


def crossing(elev, days):
    """(elevation, status). Elevation where a logistic fit of "the site's typical season reaches 100
    days with 30+ cm" on elevation gives a chance of one half, or None with the reason:
    no_site_reaches, all_sites_reach, too_few_each_side, clean_split (no elevation band where sites of
    both kinds mix, so the line is only known to lie in a gap between two sites), not_rising (more
    snow lower down), outside_data (the line falls in the lowest or highest 10% of the sites)."""
    x = np.asarray(elev, float)
    y = np.asarray(days, float) >= TARGET_DAYS
    if not y.any():
        return None, "no_site_reaches"
    if y.all():
        return None, "all_sites_reach"
    if y.sum() < MIN_PER_SIDE or (~y).sum() < MIN_PER_SIDE:
        return None, "too_few_each_side"
    if x[y].min() > x[~y].max():
        return None, "clean_split"
    m, sd = x.mean(), x.std() or 1.0
    z = (x - m) / sd
    X = np.column_stack([np.ones_like(z), z])
    b = np.zeros(2)
    yf = y.astype(float)
    for _ in range(100):
        p = 1 / (1 + np.exp(-X @ b))
        W = p * (1 - p)
        H = X.T @ (X * W[:, None]) + 1e-6 * np.eye(2)
        step = np.linalg.solve(H, X.T @ (yf - p))
        b += step
        if np.abs(step).max() < 1e-8:
            break
    if b[1] <= 0:
        return None, "not_rising"
    e = m + sd * (-b[0] / b[1])
    lo, hi = np.quantile(x, EDGE_Q)
    if e < lo or e > hi or (x < e).sum() < MIN_PER_SIDE or (x > e).sum() < MIN_PER_SIDE:
        return None, "outside_data"
    return float(e), "ok"


def fit_groups(df, key_cols, site_col, elev_col, method, region_type):
    """df: one row per site-season with days_depth_ge_30. Returns snowline rows per key and decade."""
    df = df.copy()
    df["decade"] = (df["season"] // 10) * 10
    per = (df.groupby(key_cols + ["decade", site_col, elev_col])["days_depth_ge_30"]
             .agg(["median", "count"]).reset_index())
    per = per[per["count"] >= MIN_SEASONS_PER_DECADE]
    rows = []
    for key, g in per.groupby(key_cols + ["decade"]):
        key = key if isinstance(key, tuple) else (key,)
        region, decade = key[0], key[-1]
        n = len(g)
        e = g[elev_col].to_numpy()
        dd = g["median"].to_numpy()
        reach = dd >= TARGET_DAYS
        rec = {"region": region, "region_type": region_type, "decade": int(decade), "elevation_m": None,
               "elev_p10_m": None, "elev_p90_m": None, "status": None, "method": method, "n": n,
               "n_reaching": int(reach.sum()), "n_site_seasons": int(g["count"].sum()),
               "min_elev_m": float(e.min()), "max_elev_m": float(e.max()),
               "highest_not_reaching_m": float(e[~reach].max()) if (~reach).any() else None,
               "lowest_reaching_m": float(e[reach].min()) if reach.any() else None}
        if n < MIN_SITES:
            rec["status"] = "too_few_sites"
            rows.append(rec)
            continue
        c, status = crossing(e, dd)
        rec["status"] = status
        if c is None:
            rows.append(rec)
            continue
        boots = []
        for _ in range(200):
            idx = RNG.integers(0, n, n)
            bc, _s = crossing(e[idx], dd[idx])
            if bc is not None:
                boots.append(bc)
        if len(boots) < MIN_BOOT_OK * 200 or np.percentile(boots, 90) - np.percentile(boots, 10) > MAX_BOOT_SPREAD_M:
            rec["status"] = "unstable"
            rows.append(rec)
            continue
        rec["elevation_m"] = round(c)
        rec["elev_p10_m"] = round(float(np.percentile(boots, 10)))
        rec["elev_p90_m"] = round(float(np.percentile(boots, 90)))
        rows.append(rec)
    return rows


def dedupe_swiss(st):
    """MeteoSwiss and SLF run some plots together: keep one of any pair within 2 km and 100 m."""
    ms = st[st["source"] == "meteoswiss"]
    slf = st[st["source"] == "slf"]
    drop = set()
    for _, a in slf.iterrows():
        d = np.hypot((ms["lat"] - a["lat"]) * 111, (ms["lon"] - a["lon"]) * 111 * math.cos(math.radians(a["lat"])))
        near = ms[(d < 2) & ((ms["elev_m"] - a["elev_m"]).abs() < 100)]
        for _, b in near.iterrows():
            drop.add(a["station_id"] if b["n_complete"] >= a["n_complete"] else b["station_id"])
    return st[~st["station_id"].isin(drop)]


def snowline_decade():
    con = duck()
    st = con.execute(f"SELECT * FROM '{TABLES}/stations/global.parquet'").df()
    ss = con.execute(f"""SELECT station_id, season, days_depth_ge_30 FROM '{TABLES}/station_season/global.parquet'
                         WHERE complete AND complete_depth AND days_depth_ge_30 IS NOT NULL""").df()
    st = st.merge(ss.groupby("station_id").size().rename("n_complete"), left_on="station_id", right_index=True, how="left").fillna({"n_complete": 0})
    st = st[~st["network"].str.contains("spliced", na=False)]
    st = dedupe_swiss(st)
    country = {"meteoswiss": "Switzerland", "slf": "Switzerland", "geosphere": "Austria", "meteofrance": "France"}
    st["region"] = st["source"].map(country) + " (stations)"
    x = ss.merge(st[st["region"].notna()][["station_id", "region", "elev_m"]], on="station_id")
    rows = fit_groups(x, ["region"], "station_id", "elev_m",
                      "logistic fit, against station elevation, of whether a station's decade-median season has 100+ days with 30+ cm; elevation where the chance is one half", "stations")
    # The station set changes from decade to decade. A fixed panel (the same stations in every decade
    # from the 1970s) shows the climb without that composition effect.
    xf = x[x["season"] >= 1970].copy()
    xf["decade"] = (xf["season"] // 10) * 10
    cnt = xf.groupby(["station_id", "decade"]).size().unstack(fill_value=0)
    panel = cnt.index[(cnt >= MIN_SEASONS_PER_DECADE).all(axis=1)]
    xf = xf[xf["station_id"].isin(panel)].drop(columns="decade")
    xf["region"] = xf["region"].str.replace("(stations)", "(same stations since the 1970s)", regex=False)
    rows += fit_groups(xf, ["region"], "station_id", "elev_m",
                       "as above, restricted to stations with 5+ complete seasons in every decade from the 1970s",
                       "stations_fixed_panel")
    cs = con.execute(f"""
        SELECT s.era5_cell, s.season, s.days_depth_ge_30, c.cell_elev_m, c.ski_region AS region
        FROM '{TABLES}/cell_season.parquet' s JOIN '{TABLES}/cells.parquet' c USING (era5_cell)
        WHERE s.complete AND NOT c.glacier_like AND c.ski_region IS NOT NULL AND c.ski_region <> 'other'
          AND s.days_depth_ge_30 IS NOT NULL""").df()
    rows += fit_groups(cs, ["region"], "era5_cell", "cell_elev_m",
                       "logistic fit, against the cell's model elevation, of whether an ERA5-Land cell's decade-median season has 100+ days with 30+ cm; elevation where the chance is one half",
                       "era5_land")
    out = pd.DataFrame(rows)
    write_table(out.sort_values(["region_type", "region", "decade"]), "snowline_decade")


if __name__ == "__main__":
    which = sys.argv[1:] or ["clock", "snowline"]
    if "clock" in which:
        region_year_clock()
    if "snowline" in which:
        snowline_decade()
