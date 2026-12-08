"""Fetch European and Japanese stations and write station_daily/<source>.parquet.

Usage: stations.py meteoswiss slf meteofrance geosphere dwd jma   (any subset; default all)
Each source module returns (stations, daily). Station metadata parts go to
data-local/work/global/stations/<source>.parquet; stations_derive.py combines them.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, log, write_table  # noqa: E402
from shared.seasons import dos_of, season_of  # noqa: E402

SOURCES = ["meteoswiss", "slf", "meteofrance", "geosphere", "dwd", "jma", "snowgrid"]
DAILY_COLS = ["station_id", "date", "season", "dos", "swe_mm", "depth_cm", "snowfall_cm", "precip_mm", "tmax_c", "tmin_c"]
STATION_COLS = ["source", "station_id", "name", "lat", "lon", "elev_m", "country", "network", "first_date", "last_date",
                "is_hero", "credit"]
# Plausibility limits: values outside are set to null (a gap, not a zero).
LIMITS = {"depth_cm": (0, 1500), "snowfall_cm": (0, 250), "precip_mm": (0, 700), "swe_mm": (0, 5000)}


def finish(source: str, stations: pd.DataFrame, daily: pd.DataFrame):
    for c in DAILY_COLS:
        if c not in daily.columns:
            daily[c] = np.nan
    daily = daily[daily["date"].notna()].copy()
    daily["date"] = pd.to_datetime(daily["date"])
    for c, (lo, hi) in LIMITS.items():
        v = daily[c]
        daily.loc[(v < lo) | (v > hi), c] = np.nan
    meas = ["depth_cm", "snowfall_cm", "swe_mm"]
    daily = daily.dropna(subset=meas, how="all").drop_duplicates(["station_id", "date"], keep="first")
    hemi = "N"  # every station from this builder is in the northern hemisphere
    daily["season"] = season_of(daily["date"], hemi).astype("int32")
    daily["dos"] = dos_of(daily["date"], hemi).astype("int16")
    daily = daily[DAILY_COLS].sort_values(["station_id", "date"])
    for c in ["swe_mm", "depth_cm", "snowfall_cm", "precip_mm", "tmax_c", "tmin_c"]:
        daily[c] = daily[c].astype("float32")
    daily["date"] = daily["date"].dt.date
    span = daily.groupby("station_id")["date"].agg(["min", "max"]).rename(columns={"min": "first_date", "max": "last_date"})
    stations = stations.drop(columns=[c for c in ("first_date", "last_date") if c in stations.columns])
    stations = stations.merge(span, left_on="station_id", right_index=True, how="inner")
    stations = stations[STATION_COLS].drop_duplicates("station_id")
    write_table(daily, "station_daily", sub=source)
    part = WORK / "stations" / f"{source}.parquet"
    part.parent.mkdir(parents=True, exist_ok=True)
    stations.to_parquet(part, index=False)
    log(f"{source}: {len(stations)} stations, {len(daily):,} daily rows, through {daily['date'].max()}")


def main(argv):
    for src in argv or SOURCES:
        mod = importlib.import_module(f"stations_{src}")
        st, daily = mod.build()
        finish(src, st, daily)


if __name__ == "__main__":
    main(sys.argv[1:])
