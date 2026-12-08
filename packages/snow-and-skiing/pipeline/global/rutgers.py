"""Rutgers Global Snow Lab snow cover extent -> nh_snow_week and nh_snow_month.

Weekly and monthly area of snow-covered land for the Northern Hemisphere, Eurasia and North America
(with Greenland), from the NOAA CDR of NH snow cover extent (Robinson and Estilow). The Rutgers
weekly files carry (year, map week, km2) but no dates; the NOAA CDR netCDF (same weekly maps) has
one time stamp per week, the last day of the 7-day map week. Rows are matched by order and checked
by value: the CDR's NH land extent equals the Rutgers NH figure to the km2.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, fetch, log, write_table  # noqa: E402
from shared.seasons import NORMAL_FIRST, NORMAL_LAST, dos_of, season_of  # noqa: E402

BASE = "https://climate.rutgers.edu/snowcover/190km/files/"
REGIONS = {"nh": "nhland", "eurasia": "eurasia", "north_america": "namgnld"}
CDR_INDEX = "https://www.ncei.noaa.gov/data/snow-cover-extent/access/"


def download():
    d = RAW / "rutgers"
    for kind in ("wkcov", "moncov"):
        for reg in REGIONS.values():
            fetch(f"{BASE}{kind}.{reg}.txt", d / f"{kind}.{reg}.txt")
    html = fetch(CDR_INDEX).decode("utf-8", "replace")
    import re

    names = sorted(set(re.findall(r"nhsce_v01r01_\d{8}_\d{8}\.nc", html)))
    nc_path = RAW / "nhsce" / names[-1]
    if not nc_path.exists():
        for old in (RAW / "nhsce").glob("*.nc"):
            old.unlink()
        fetch(CDR_INDEX + names[-1], nc_path, timeout=600)
    return d, nc_path


def read_txt(p):
    return pd.read_csv(p, sep=r"\s+", header=None, names=["year", "period", "extent_km2"])


def cdr_weeks(nc_path):
    import netCDF4 as nc

    with nc.Dataset(nc_path) as ds:
        t = ds.variables["time"]
        ends = pd.to_datetime([str(x)[:10] for x in nc.num2date(t[:], t.units)])
        s = ds.variables["snow_cover_extent"][:]
        area = ds.variables["area"][:]
        land = ds.variables["land"][:]
        ext = np.asarray(((s == 1) * area * (land > 0)).sum(axis=(1, 2)), dtype=float)
    return pd.DataFrame({"week_end": ends, "cdr_nh_km2": ext})


def rank_table(df, key):
    """Per key group: normal = 1991-2020 median, anomaly, rank (1 = least snow) among all seasons."""
    g = df.groupby(key)
    df["n_seasons"] = g["extent_km2"].transform("count")
    norm = df[(df["season"] >= NORMAL_FIRST) & (df["season"] <= NORMAL_LAST)].groupby(key)["extent_km2"].median()
    df["normal_km2"] = df.set_index(key).index.map(norm)
    df["anomaly_km2"] = df["extent_km2"] - df["normal_km2"]
    df["rank_low"] = g["extent_km2"].rank(method="min", ascending=True).astype(int)
    df["rank_high"] = g["extent_km2"].rank(method="min", ascending=False).astype(int)
    return df


def main():
    d, nc_path = download()
    cdr = cdr_weeks(nc_path)
    weeks = []
    nh = read_txt(d / "wkcov.nhland.txt")
    # Match each Rutgers NH weekly value to the CDR week with the same extent, in order.
    j = 0
    end_dates = []
    vals = cdr["cdr_nh_km2"].to_numpy()
    for v in nh["extent_km2"].to_numpy():
        while j < len(vals) and abs(vals[j] - v) > 50:
            j += 1
        if j >= len(vals):
            raise SystemExit(f"could not match Rutgers weekly value {v} to the CDR")
        end_dates.append(cdr["week_end"].iloc[j])
        j += 1
    nh["week_end"] = end_dates
    datemap = nh.set_index(["year", "period"])["week_end"]
    for region, f in REGIONS.items():
        w = read_txt(d / f"wkcov.{f}.txt")
        w["week_end"] = w.set_index(["year", "period"]).index.map(datemap)
        if w["week_end"].isna().any():
            raise SystemExit(f"{region}: weeks without a date")
        w["region"] = region
        weeks.append(w)
    w = pd.concat(weeks, ignore_index=True)
    w["week_start"] = w["week_end"] - pd.Timedelta(days=6)
    mid = w["week_start"] + pd.Timedelta(days=3)  # the middle day of the map week names its season week
    w["season"] = season_of(mid, "N")
    w["week_of_season"] = dos_of(mid, "N") // 7
    w = w.rename(columns={"period": "map_week", "year": "map_year"})
    # one row per (region, season, week_of_season); a 53-week year can put two maps in one slot: keep the later
    w = w.sort_values("week_end").drop_duplicates(["region", "season", "week_of_season"], keep="last")
    w = rank_table(w, ["region", "week_of_season"])
    w = w[["region", "season", "week_of_season", "week_start", "week_end", "map_year", "map_week", "extent_km2",
           "normal_km2", "anomaly_km2", "rank_low", "rank_high", "n_seasons"]]
    w["week_start"] = w["week_start"].dt.date
    w["week_end"] = w["week_end"].dt.date
    w["extent_km2"] = w["extent_km2"].astype("int64")
    write_table(w.sort_values(["region", "season", "week_of_season"]), "nh_snow_week")

    months = []
    for region, f in REGIONS.items():
        m = read_txt(d / f"moncov.{f}.txt").rename(columns={"period": "month"})
        m["region"] = region
        months.append(m)
    m = pd.concat(months, ignore_index=True)
    m["season"] = np.where(m["month"] >= 8, m["year"], m["year"] - 1)
    m = rank_table(m, ["region", "month"])
    m = m[["region", "year", "month", "season", "extent_km2", "normal_km2", "anomaly_km2", "rank_low", "rank_high", "n_seasons"]]
    write_table(m.sort_values(["region", "year", "month"]), "nh_snow_month")
    last = w[w.region == "nh"].sort_values("week_end").iloc[-1]
    log(f"weekly through {last.week_end} (map week {last.map_year}-{last.map_week}); monthly through {m.year.max()}-{m[m.year==m.year.max()].month.max()}")


if __name__ == "__main__":
    main()
