"""NOHRSC National Snowfall Analysis v2: 24 h snowfall at US ski-area points, 1 Oct to 15 Jun, since Oct 2008.

One file per day, the 24 h ending 12:00 UTC (about 5 am in the Rockies), dated by the day it ends, like a
morning observation. Each grid is downloaded to memory, sampled at the points in
tables/ua_swe_area_points.parquet (run fetch_ua_swe.py first), and discarded.

Outlier QC, because the grid carries occasional spurious bullseyes (2.09 m near Death Valley on 2026-12-02):
  over_cap       more than 120 cm in 24 h (the analysis puts 1-3 m bullseyes in big atmospheric rivers)
  isolated_peak  more than twice the 90th percentile of the surrounding 5x5 cells plus 15 cm
Flagged values keep raw_cm but snowfall_cm is null.
Writes tables/nohrsc_area_daily.parquet.
"""
from __future__ import annotations

import io
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import h5py
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NAWORK, TABLES, TODAY, get, log  # noqa: E402
from shared.seasons import dos_of, season_of  # noqa: E402

URL = "https://www.nohrsc.noaa.gov/snowfall_v2/data/{ym}/sfav2_CONUS_24h_{ymdh}.nc"
PARTS = NAWORK / "nohrsc"
PARTS.mkdir(parents=True, exist_ok=True)
CAP_CM = 120.0


def days_for(season):
    d = pd.date_range(f"{season}-10-01", f"{season + 1}-06-15", freq="D")
    return [x for x in d if x.date() < TODAY]


def sample_day(day, I, J):
    url = URL.format(ym=day.strftime("%Y%m"), ymdh=day.strftime("%Y%m%d") + "12")
    r = get(url, timeout=120)
    if r.status_code == 404:
        return day, None
    with h5py.File(io.BytesIO(r.content), "r") as h:
        a = h["Data"][:].astype("float32")
        lat = h["lat"][:]
        lon = h["lon"][:]
    a[a < 0] = np.nan
    return day, (a, lat, lon)


def season_part(season, pts):
    part = PARTS / f"S{season}.parquet"
    if part.exists() and season < (TODAY.year if TODAY.month >= 8 else TODAY.year - 1):
        return season, "cached"
    days = days_for(season)
    rows = []
    with ThreadPoolExecutor(4) as ex:
        for day, res in ex.map(lambda d: sample_day(d, None, None), days):
            if res is None:
                continue
            a, lat, lon = res
            I = np.abs(lat[None, :] - pts["lat"].to_numpy()[:, None]).argmin(axis=1)
            J = np.abs(lon[None, :] - pts["lon"].to_numpy()[:, None]).argmin(axis=1)
            v = a[I, J] * 100.0
            p90 = np.empty(len(I), dtype="float32")
            for k, (i, j) in enumerate(zip(I, J)):
                blk = a[max(i - 2, 0) : i + 3, max(j - 2, 0) : j + 3].copy() * 100.0
                ci, cj = i - max(i - 2, 0), j - max(j - 2, 0)
                blk[ci, cj] = np.nan
                p90[k] = np.nanpercentile(blk, 90) if np.isfinite(blk).any() else np.nan
            flag = np.where(v > CAP_CM, "over_cap", np.where(v > 2 * np.nan_to_num(p90, nan=0) + 15, "isolated_peak", None))
            rows.append(pd.DataFrame({"area_id": pts["area_id"].to_numpy(), "point": pts["point"].to_numpy(),
                                      "date": day.date(), "raw_cm": v.round(1), "qc_flag": flag}))
    if not rows:
        return season, 0
    df = pd.concat(rows, ignore_index=True)
    df["snowfall_cm"] = np.where(df["qc_flag"].isna(), df["raw_cm"], np.nan)
    df.to_parquet(part, index=False)
    return season, len(days)


def main():
    pts = pd.read_parquet(TABLES / "ua_swe_area_points.parquet")
    cur = TODAY.year if TODAY.month >= 8 else TODAY.year - 1
    for s in range(2008, cur + 1):
        log("NOHRSC season", *season_part(s, pts))
    df = pd.concat([pd.read_parquet(p) for p in sorted(PARTS.glob("S*.parquet"))], ignore_index=True)
    df.loc[df["qc_flag"].isna() & (df["raw_cm"] > CAP_CM), "qc_flag"] = "over_cap"
    df["snowfall_cm"] = np.where(df["qc_flag"].isna(), df["raw_cm"], np.nan)
    d = pd.to_datetime(df["date"])
    df["season"] = season_of(d, "N").astype("int16")
    df["dos"] = dos_of(d, "N").astype("int16")
    df = df[["area_id", "point", "date", "season", "dos", "snowfall_cm", "raw_cm", "qc_flag"]].sort_values(["area_id", "point", "date"])
    df.to_parquet(TABLES / "nohrsc_area_daily.parquet", index=False, compression="zstd")
    log("nohrsc_area_daily", len(df), df["date"].min(), df["date"].max(), df["qc_flag"].value_counts().to_dict())


if __name__ == "__main__":
    main()
