"""GeoSphere Austria SNOWGRID-CL: 1 km modelled snow depth and snow water, daily from 1961, at each
operating Austrian ski area's label point. Stored as pseudo-stations (source "snowgrid",
station_id "snowgrid:<area_id>") so the shared season derivations apply unchanged.

Keyless API, CC BY 4.0, credit GeoSphere Austria with DOI 10.60669/fsxx-6977. Ten points per
request, at most one request every 16 s (the API allows 240 an hour). Raw CSVs are cached and
only the current one is refreshed. The grid gives no elevation per point, so elev_m is null. With SNOWLINE_SINCE set,
only the days from then on are fetched and merged with the stored table (a refresh takes about a minute, not 45).
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, fetch, log, today  # noqa: E402

API = "https://dataset.api.hub.geosphere.at/v1/timeseries/historical/snowgrid_cl-v2-1d-1km"
PER_REQUEST = 10
START = "1961-01-01"
# SNOWLINE_SINCE (set by tooling/refresh.sh): fetch only from this day and keep the stored days before it
SINCE = __import__("os").environ.get("SNOWLINE_SINCE")


def build():
    d = RAW / "snowgrid"
    d.mkdir(parents=True, exist_ok=True)
    ar = duckdb.sql(f"""SELECT area_id, name, lat, lon FROM '{TABLES / 'ski_areas.parquet'}'
                        WHERE country = 'AT' AND status = 'operating' AND lat IS NOT NULL ORDER BY area_id""").df()
    log(f"snowgrid: {len(ar)} Austrian ski areas")
    end = (today() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    frames = []
    for k in range(0, len(ar), PER_REQUEST):
        g = ar.iloc[k : k + PER_REQUEST]

        params = [("parameters", "snow_depth,swe_tot"), ("start", SINCE or START), ("end", end), ("output_format", "csv")]
        params += [("lat_lon", f"{la:.5f},{lo:.5f}") for la, lo in zip(g["lat"], g["lon"])]
        b = fetch(API, None, params=params, min_interval=16.0, timeout=600)
        df = pd.read_csv(io.BytesIO(b))
        if df.empty:
            continue
        t = pd.to_datetime(df["time"].str[:10])
        # each returned grid point (cell centre) belongs to the nearest requested point
        import numpy as np

        u = df[["lat", "lon"]].drop_duplicates()
        dist = np.hypot(u["lat"].to_numpy()[:, None] - g["lat"].to_numpy()[None, :],
                        (u["lon"].to_numpy()[:, None] - g["lon"].to_numpy()[None, :]) * 0.68)
        u["area_id"] = g["area_id"].to_numpy()[dist.argmin(axis=1)]
        u["dist"] = dist.min(axis=1)
        u = u[u["dist"] < 0.02].sort_values("dist").drop_duplicates("area_id").drop(columns="dist")  # one cell per area
        df = df.merge(u, on=["lat", "lon"], how="inner")
        t = pd.to_datetime(df["time"].str[:10])
        df["glat"], df["glon"] = df["lat"], df["lon"]
        out = pd.DataFrame({
            "station_id": "snowgrid:" + df["area_id"],
            "date": t,
            "depth_cm": pd.to_numeric(df["snow_depth [m]"], errors="coerce") * 100,
            "swe_mm": pd.to_numeric(df["swe_tot [kg m-2]"], errors="coerce"),
            "glat": df["glat"], "glon": df["glon"],
        })
        frames.append(out)
    daily = pd.concat(frames, ignore_index=True)
    pts = daily.groupby("station_id")[["glat", "glon"]].first()
    st = ar.assign(station_id="snowgrid:" + ar["area_id"]).merge(pts, left_on="station_id", right_index=True)
    stations = pd.DataFrame({
        "source": "snowgrid",
        "station_id": st["station_id"],
        "name": st["name"] + " (SNOWGRID 1 km)",
        "lat": st["glat"].round(5),
        "lon": st["glon"].round(5),
        "elev_m": float("nan"),
        "country": "AT",
        "network": "GeoSphere Austria SNOWGRID-CL 1 km grid (model)",
        "is_hero": False,
        "credit": "geosphere_snowgrid",
    })
    daily = daily.drop(columns=["glat", "glon"])
    prev = TABLES / "station_daily" / "snowgrid.parquet"
    if SINCE and prev.exists():  # incremental: keep the stored days before SINCE, add the refetched ones
        old = pd.read_parquet(prev)
        old = old[pd.to_datetime(old["date"]) < pd.Timestamp(SINCE)]
        daily = pd.concat([old[[c for c in old.columns if c in daily.columns]], daily], ignore_index=True)
        log(f"snowgrid: kept {len(old):,} stored rows before {SINCE}")
    return stations, daily
