"""NOAA U.S. Climate Normals 1991-2020, snow fields, in metric, with white Christmas odds.

Writes tables/noaa_normals.parquet: one row per US station that has snow normals. station_id uses the
ghcnd: prefix (normals stations are GHCN-Daily stations); in_stations says whether it is in the na station set.
"""
from __future__ import annotations

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import RAW, TABLES, log  # noqa: E402

IN = 2.54


def main():
    a = pd.read_parquet(RAW / "normals" / "annual_snow.parquet")
    d = pd.read_parquet(RAW / "normals" / "dec25.parquet")
    st = pd.read_parquet(TABLES / "stations" / "na.parquet", columns=["station_id"])
    out = pd.DataFrame({
        "station_id": "ghcnd:" + a["station"],
        "name": a["name"],
        "lat": a["lat"], "lon": a["lon"], "elev_m": a["elev_m"],
        "snowfall_normal_cm": (a["ANN-SNOW-NORMAL"] * IN).round(1),
        "snowfall_djf_cm": (a["DJF-SNOW-NORMAL"] * IN).round(1),
        "snowfall_mam_cm": (a["MAM-SNOW-NORMAL"] * IN).round(1),
        "snowfall_son_cm": (a["SON-SNOW-NORMAL"] * IN).round(1),
        "days_snowfall_ge_2_5cm": a["ANN-SNOW-AVGNDS-GE010TI"],
        "days_snowfall_ge_12_7cm": a["ANN-SNOW-AVGNDS-GE050TI"],
        "days_snowfall_ge_25_4cm": a["ANN-SNOW-AVGNDS-GE100TI"],
        "days_depth_ge_2_5cm": a["ANN-SNWD-AVGNDS-GE001WI"],
        "days_depth_ge_12_7cm": a["ANN-SNWD-AVGNDS-GE005WI"],
        "days_depth_ge_25_4cm": a["ANN-SNWD-AVGNDS-GE010WI"],
        "snowfall_normal_flag": a["comp_ANN-SNOW-NORMAL"],
        "snowfall_normal_years": a["years_ANN-SNOW-NORMAL"],
    })
    dd = pd.DataFrame({
        "station_id": "ghcnd:" + d["station"],
        "white_christmas_pct": d["DLY-SNWD-PCTALL-GE001WI"],
        "dec25_depth_ge_12_7cm_pct": d["DLY-SNWD-PCTALL-GE005WI"],
        "dec25_snowfall_ge_2_5cm_pct": d["DLY-SNOW-PCTALL-GE010TI"],
        "white_christmas_flag": d["comp_DLY-SNWD-PCTALL-GE001WI"],
        "white_christmas_years": d["years_DLY-SNWD-PCTALL-GE001WI"],
    })
    out = out.merge(dd, on="station_id", how="left")
    out["in_stations"] = out["station_id"].isin(st["station_id"])
    out.to_parquet(TABLES / "noaa_normals.parquet", index=False)
    log("noaa_normals", len(out), int(out["in_stations"].sum()), "in the station set")


if __name__ == "__main__":
    main()
