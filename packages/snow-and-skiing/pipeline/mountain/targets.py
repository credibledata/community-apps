"""Who the mountain model runs for: check stations (tuning and scoring) and model areas (the app).

Check stations: every station any operating area links to in area_station (any tier), with a measured depth or snow
water series and 10 or more complete 1991-2020 seasons of it, and a known height; SNOWGRID points are left out (a
model, not a measurement). Each is run from the ski-area cell nearest to it among the cells of the areas it serves,
so the comparison asks what an area's own cell says at the station's height.

Gate region: the area's ski_region; the large "other" group splits by continent ("other Europe", "other Asia" ...),
except Japan's few "other" areas, which go with Honshu.
Climate class: Koppen's C/D line at the target height: the coldest calendar month's 1991-2020 mean temperature,
lapsed from the cell at 6.5 C per km, above -3 C is "maritime" (mild winter), else "continental" (cold winter).
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from snowmodel import MET, START, TABLES, WORK

CONTINENT = {}
for cc in ("AD AL AT BA BE BG BY CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LI LT LV MK ME NL NO PL PT RO RS SE SI SK UA XK").split():
    CONTINENT[cc] = "Europe"
for cc in ("AM AZ CN GE IL IN IR JP KG KP KR KZ LB MN PK RU TJ TR TW UZ ID").split():
    CONTINENT[cc] = "Asia"
for cc in ("CA US MX GL").split():
    CONTINENT[cc] = "North America"
for cc in ("AR BO BR CL VE").split():
    CONTINENT[cc] = "South America"
for cc in ("AU NZ").split():
    CONTINENT[cc] = "Oceania"
for cc in ("EG LS MA ZA").split():
    CONTINENT[cc] = "Africa"



def gate_region(df: pd.DataFrame) -> np.ndarray:
    """ski_region; "other" splits by continent, except Japan, whose few "other" areas take Honshu's verdict."""
    other = df["ski_region"] == "other"
    out = np.where(other, "other " + df["continent"].fillna("world"), df["ski_region"])
    return np.where(other & (df["country"] == "JP"), "Honshu", out)


def _con():
    import duckdb

    con = duckdb.connect()
    con.execute("SET threads=4; SET memory_limit='4GB'")
    con.register("cont", pd.DataFrame({"country": list(CONTINENT), "continent": list(CONTINENT.values())}))
    return con


def stations(con=None) -> pd.DataFrame:
    con = con or _con()
    df = con.execute(f"""
        WITH links AS (
          SELECT p.station_id, p.area_id, p.distance_km, a.era5_cell, a.ski_region, a.country, c.lat AS clat, c.lon AS clon
          FROM '{TABLES}/area_station.parquet' p JOIN '{TABLES}/area_card.parquet' a USING (area_id)
          JOIN '{TABLES}/cells.parquet' c USING (era5_cell)
        ), s AS (
          SELECT station_id, source, name, lat, lon, elev_m FROM read_parquet('{TABLES}/stations/*.parquet', union_by_name=true)
        ), m AS (SELECT station_id, measure, n_norm FROM '{WORK.parent}/app/station_main.parquet')
        SELECT s.*, m.measure, m.n_norm,
          arg_min(l.era5_cell, (l.clat - s.lat) ^ 2 + ((l.clon - s.lon) * cos(radians(s.lat))) ^ 2) AS era5_cell,
          arg_min(l.ski_region, l.distance_km) AS ski_region,
          arg_min(l.country, l.distance_km) AS country,
          count(DISTINCT l.area_id) AS n_areas
        FROM s JOIN m USING (station_id) JOIN links l USING (station_id)
        WHERE s.source <> 'snowgrid' AND s.elev_m IS NOT NULL AND m.n_norm >= 10 AND m.measure IN ('depth', 'swe')
        GROUP BY ALL ORDER BY station_id""").df()
    df["continent"] = df["country"].map(CONTINENT)
    df["gate_region"] = gate_region(df)
    df["south"] = df["lat"] < 0
    df["target_m"] = df["elev_m"].astype(float)
    # deterministic split, stratified by gate region: alternate within each region in hash order
    df["h"] = df["station_id"].map(lambda s: hashlib.md5(s.encode()).hexdigest())
    df = df.sort_values(["gate_region", "h"]).reset_index(drop=True)
    df["fold"] = df.groupby("gate_region").cumcount() % 2
    return df.drop(columns="h").sort_values("station_id").reset_index(drop=True)


def areas(con=None) -> pd.DataFrame:
    """Every operating area with a cell (the model areas are those with snow_source era5 in area_driver)."""
    con = con or _con()
    df = con.execute(f"""
        SELECT a.area_id, a.name, a.country, a.ski_region, a.lat, a.lon, a.base_m, a.summit_m,
          coalesce(a.mid_m, (a.base_m + a.summit_m) / 2) AS mid_m, a.era5_cell, c.glacier_like, c.cell_elev_m,
          d.snow_source AS driver_source, d.station_id AS driver_station
        FROM '{TABLES}/area_card.parquet' a JOIN '{TABLES}/cells.parquet' c USING (era5_cell)
        LEFT JOIN '{TABLES}/area_driver.parquet' d USING (area_id)
        WHERE NOT a.is_lost ORDER BY a.area_id""").df()
    df["continent"] = df["country"].map(CONTINENT)
    df["gate_region"] = gate_region(df)
    df["south"] = df["lat"] < 0
    df["target_m"] = df["mid_m"].astype(float)
    return df


def observations(st: pd.DataFrame, end: pd.Timestamp, con=None) -> np.ndarray:
    """[K, D] float32 of each station's main measure (depth cm or SWE mm), START..end."""
    con = con or _con()
    con.register("want", pd.DataFrame({"station_id": st["station_id"], "k": np.arange(len(st)), "measure": st["measure"]}))
    df = con.execute(f"""
        SELECT w.k, date_diff('day', DATE '{START.date()}', x.date) AS d,
          CASE w.measure WHEN 'swe' THEN x.swe_mm ELSE x.depth_cm END AS v
        FROM read_parquet('{TABLES}/station_daily/*.parquet', union_by_name=true) x JOIN want w USING (station_id)
        WHERE x.date BETWEEN DATE '{START.date()}' AND DATE '{end.date()}'
          AND CASE w.measure WHEN 'swe' THEN x.swe_mm ELSE x.depth_cm END IS NOT NULL""").fetchnumpy()
    D = (end - START).days + 1
    out = np.full((len(st), D), np.nan, np.float32)
    out[np.asarray(df["k"]), np.asarray(df["d"])] = np.asarray(df["v"], np.float32)
    return out


def raw_cell(cells: list[str], end: pd.Timestamp, con=None) -> np.ndarray:
    """[K, D] ERA5-Land snow depth (cm) of each cell, as the app reads it today."""
    con = con or _con()
    con.register("want", pd.DataFrame({"era5_cell": cells, "k": np.arange(len(cells))}))
    df = con.execute(f"""
        SELECT w.k, date_diff('day', DATE '{START.date()}', x.date) AS d, x.depth_cm AS v
        FROM read_parquet('{TABLES}/cell_daily/*.parquet') x JOIN want w USING (era5_cell)
        WHERE x.date BETWEEN DATE '{START.date()}' AND DATE '{end.date()}' AND x.depth_cm IS NOT NULL""").fetchnumpy()
    D = (end - START).days + 1
    out = np.full((len(cells), D), np.nan, np.float32)
    out[np.asarray(df["k"]), np.asarray(df["d"])] = np.asarray(df["v"], np.float32)
    return out


def climate_class(met: dict, dz_m: np.ndarray) -> np.ndarray:
    """'maritime' or 'continental' per target (Koppen C/D line, -3 C, at the target height, 6.5 C per km)."""
    d = met["dates"]
    sel = (d.year >= 1991) & (d.year <= 2020)
    T = met["tmean_c"][:, sel]
    months = d[sel].month.to_numpy()
    mm = np.stack([np.nanmean(T[:, months == m], axis=1) for m in range(1, 13)], axis=1)
    coldest = mm.min(axis=1) - 6.5 * np.asarray(dz_m) / 1000.0
    return np.where(coldest > -3.0, "maritime", "continental")
