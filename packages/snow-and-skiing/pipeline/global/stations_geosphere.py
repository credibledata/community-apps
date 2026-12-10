"""GeoSphere Austria daily climate stations (klima-v2-1d): snow depth (hand, else gauge), new snow, precipitation.

Keyless API, CC BY 4.0, credit GeoSphere Austria with the dataset DOI 10.60669/gs6w-jd70.
Limits: 5 requests a second and 240 an hour; this asks one station at a time, 2 s apart.
"-1" means no snow (or no precipitation) and becomes 0.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SEASON_FROM, fetch, log, today  # noqa: E402

API = "https://dataset.api.hub.geosphere.at/v1/station/historical/klima-v2-1d"
MIN_ELEV = 900
HEROES = {213}  # Sonnblick, 3,109 m, snow depth from 1938


def build():
    d = RAW / "geosphere"
    d.mkdir(parents=True, exist_ok=True)
    meta = json.loads(fetch(API + "/metadata"))
    st = [s for s in meta["stations"] if s["type"] == "COMBINED" and s["is_active"] and (s["altitude"] or 0) >= MIN_ELEV]
    log(f"geosphere: {len(st)} stations at {MIN_ELEV} m or higher")
    end = (today() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    frames = []
    for s in st:
        sid = s["id"]
        p = d / f"klima_{sid}.csv"
        params = {"parameters": "sh,sh_manu,shneu_manu,rr", "station_ids": str(sid), "start": SEASON_FROM or "1900-01-01",
                  "end": end, "output_format": "csv"}
        b = fetch(API, p, params=params, min_interval=2.0, timeout=300)
        df = pd.read_csv(io.BytesIO(b))
        if df.empty:
            continue
        for c in ("sh", "sh_manu", "shneu_manu", "rr"):
            df[c] = pd.to_numeric(df[c], errors="coerce") if c in df.columns else np.nan
            df.loc[df[c] == -1, c] = 0.0
        out = pd.DataFrame({
            "station_id": f"geosphere:{sid}",
            "date": pd.to_datetime(df["time"].str[:10]),
            "depth_cm": df["sh_manu"].fillna(df["sh"]),
            "snowfall_cm": df["shneu_manu"],
            "precip_mm": df["rr"],
        })
        frames.append(out.dropna(subset=["depth_cm", "snowfall_cm"], how="all"))
    daily = pd.concat(frames, ignore_index=True).drop_duplicates(["station_id", "date"], keep="last")
    stations = pd.DataFrame({
        "source": "geosphere",
        "station_id": [f"geosphere:{s['id']}" for s in st],
        "name": [s["name"] for s in st],
        "lat": [s["lat"] for s in st],
        "lon": [s["lon"] for s in st],
        "elev_m": [s["altitude"] for s in st],
        "country": "AT",
        "network": "GeoSphere Austria climate stations",
        "is_hero": [s["id"] in HEROES for s in st],
        "credit": "geosphere",
    })
    return stations, daily
