"""ERA5-Land cell tables from the files era5_fetch.py wrote.

Writes
  cells.parquet                  one row per 0.1 degree cell holding a ski area (model elevation, flags)
  cell_daily/<decade>.parquet    era5_cell, date, season, dos, depth_cm, snowfall_cm
  cell_season, cell_climatology, cell_now, cell_weekly_odds   (same columns as the station tables,
                                 key station_id = 'era5:<cell>' plus era5_cell)
Snow depth: ERA5-Land daily mean (UTC day) of hourly snow depth, in cm.
Snowfall: ERA5 (0.25 degree, the bucket has no ERA5-Land snowfall) daily sum of hourly snowfall
water equivalent, at the 0.25 degree cell nearest the ERA5-Land cell centre, converted at 10 cm of
snow per 10 mm of water (1 cm per mm, the usual 10:1 rule).
"""
from __future__ import annotations

import sys
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, duck, log, today, write_table  # noqa: E402
from shared import seasons as S  # noqa: E402

E5 = WORK / "era5"
SNOW_CM_PER_MM = 1.0
BATCH = 150


def build_daily(con, cells):
    con.register("cells_df", cells[["era5_cell", "sf_cell", "hemi"]])
    con.execute("CREATE OR REPLACE TABLE cellmap AS SELECT * FROM cells_df")
    S.register_sql_macros(con)
    sd = f"'{E5}/sd/*.parquet'"
    sf = f"'{E5}/sf/*.parquet'"
    out = TABLES / "cell_daily"
    out.mkdir(exist_ok=True)
    last = con.execute(f"SELECT max(date) FROM read_parquet({sd}) WHERE NOT isnan(depth_cm)").fetchone()[0]
    for dec in range(1950, today().year // 10 * 10 + 1, 10):
        tmp = out / f".{dec}s.parquet.tmp"
        con.execute(f"""
            COPY (
              SELECT d.era5_cell, d.date,
                     season_of(d.date, c.hemi)::SMALLINT AS season,
                     dos_of(d.date, c.hemi)::SMALLINT AS dos,
                     CASE WHEN isnan(d.depth_cm) THEN NULL ELSE d.depth_cm END AS depth_cm,
                     CASE WHEN isnan(s.snowfall_mm) THEN NULL
                          ELSE round(s.snowfall_mm * {SNOW_CM_PER_MM}, 1)::FLOAT END AS snowfall_cm
              FROM read_parquet({sd}) d
              JOIN cellmap c USING (era5_cell)
              LEFT JOIN read_parquet({sf}) s ON s.sf_cell = c.sf_cell AND s.date = d.date
              WHERE d.date >= DATE '{dec}-01-01' AND d.date < DATE '{dec + 10}-01-01' AND d.date <= DATE '{last}'
              ORDER BY d.era5_cell, d.date
            ) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)""")
        tmp.replace(out / f"{dec}s.parquet")
        n = con.execute(f"SELECT count(*) FROM '{out}/{dec}s.parquet'").fetchone()[0]
        log(f"cell_daily/{dec}s: {n:,} rows")
    return last


def work(args):
    ids, hemis, as_of = args
    import duckdb

    con = duckdb.connect()
    con.execute("SET threads=1; SET memory_limit='900MB'")
    lst = ",".join(f"'{i}'" for i in ids)
    df = con.execute(f"SELECT era5_cell, date, depth_cm, snowfall_cm FROM read_parquet('{TABLES}/cell_daily/*.parquet') "
                     f"WHERE era5_cell IN ({lst}) ORDER BY era5_cell, date").df()
    res = {"season": [], "climatology": [], "now": [], "weekly_odds": []}
    for cid, g in df.groupby("era5_cell", sort=False):
        g = g.copy()
        g["date"] = pd.to_datetime(g["date"])
        h = hemis[cid]
        r = S.process_series(f"era5:{cid}", g, h, as_of)
        if not r:
            continue
        for k in ("season", "climatology", "weekly_odds"):
            if isinstance(r[k], pd.DataFrame) and len(r[k]):
                r[k]["era5_cell"] = cid
                r[k]["source"] = "era5_land"
                res[k].append(r[k])
        if r["now"]:
            r["now"]["era5_cell"] = cid
            res["now"].append(r["now"])
    return {k: (pd.concat(v, ignore_index=True) if v and k != "now" else v) for k, v in res.items()}


def main():
    import duckdb

    cells = pd.read_parquet(E5 / "cells.parquet")
    cells["hemi"] = np.where(cells["lat10"] < 0, "S", "N")
    con = duck()
    last = build_daily(con, cells)
    log(f"ERA5-Land runs through {last}")

    # cells table
    cells["lat"] = cells["lat10"] / 10
    cells["lon"] = cells["lon10"] / 10
    cells["cell_elev_m"] = cells["cell_elev_m"].round().astype(int)  # HSURF of the cell read (see data_cell)
    cells["data_cell"] = cells["src_cell"]
    cells["sf_lat"] = cells["i25"] / 4 - 90
    cells["sf_lon"] = np.where(cells["j25"] / 4 - 180 >= 180, cells["j25"] / 4 - 540, cells["j25"] / 4 - 180)
    areas = duckdb.sql(f"""SELECT era5_cell, count(*) n_areas, count(*) FILTER (WHERE status = 'operating') n_operating,
                               mode(ski_region) ski_region, round(median(base_m)) median_base_m, round(median(summit_m)) median_summit_m
                           FROM '{TABLES / 'ski_areas.parquet'}' WHERE era5_cell IS NOT NULL GROUP BY 1""").df()
    cells = cells.merge(areas, on="era5_cell", how="left")
    # glacier-like cells: ERA5-Land keeps a large fixed snow store on glaciers, so the snow never melts out
    gl = con.execute(f"""
        SELECT era5_cell, median(mn) AS median_season_min_cm, count(*) AS n
        FROM (SELECT era5_cell, season, min(depth_cm) mn, count(*) nd FROM read_parquet('{TABLES}/cell_daily/*.parquet')
              GROUP BY 1, 2 HAVING nd >= 360) GROUP BY 1""").df()
    cells = cells.merge(gl, on="era5_cell", how="left")
    cells["glacier_like"] = cells["median_season_min_cm"].fillna(0) > 10
    cells["hemisphere"] = np.where(cells["hemi"] == "S", "south", "north")
    cells["data_through"] = pd.Timestamp(last).date()
    out = cells[["era5_cell", "lat", "lon", "hemisphere", "cell_elev_m", "data_cell", "sf_lat", "sf_lon", "n_areas", "n_operating", "ski_region",
                 "median_base_m", "median_summit_m", "glacier_like", "median_season_min_cm", "data_through"]]
    write_table(out, "cells")

    as_of = today()
    hemis = dict(zip(cells["era5_cell"], cells["hemi"]))
    ids = cells["era5_cell"].tolist()
    jobs = [(ids[i : i + BATCH], {c: hemis[c] for c in ids[i : i + BATCH]}, as_of) for i in range(0, len(ids), BATCH)]
    acc = {"season": [], "climatology": [], "now": [], "weekly_odds": []}
    with get_context("spawn").Pool(3) as pool:
        for k, res in enumerate(pool.imap_unordered(work, jobs)):
            for key in acc:
                if isinstance(res[key], pd.DataFrame):
                    acc[key].append(res[key])
                elif res[key]:
                    acc[key] += res[key]
            if k % 5 == 0:
                log(f"cell batches {k + 1}/{len(jobs)}")
    season = pd.concat(acc["season"], ignore_index=True)
    for c in ("total_snowfall_cm", "max_24h_snowfall_cm", "peak_depth_cm"):
        season[c] = season[c].round(1)
    clim = pd.concat(acc["climatology"], ignore_index=True)
    for c in ("p10", "p25", "p50", "p75", "p90", "min", "max"):
        clim[c] = clim[c].round(1)
    write_table(season, "cell_season")
    write_table(clim, "cell_climatology")
    now = pd.DataFrame(acc["now"])
    write_table(now, "cell_now")
    write_table(pd.concat(acc["weekly_odds"], ignore_index=True), "cell_weekly_odds")


if __name__ == "__main__":
    main()
