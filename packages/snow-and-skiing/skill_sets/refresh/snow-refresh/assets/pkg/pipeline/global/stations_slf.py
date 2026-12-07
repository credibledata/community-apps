"""SLF study plots (manual, daily at about 06 UTC): snow depth HS, new snow HN_1D, its water HNW_1D.

https://measurement-data.slf.ch/ , keyless, CC BY 4.0, credit "WSL Institute for Snow and Avalanche
Research SLF" with a link to www.slf.ch. Bulk files are refreshed every few days; one file per plot.
"""
from __future__ import annotations

import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, fetch, log  # noqa: E402

BASE = "https://measurement-data.slf.ch/study-plot/"
HEROES = {"5WJ0"}  # Weissfluhjoch, daily since 26 Sep 1936


def fetch_plot(code: str, d: Path) -> pd.DataFrame:
    p = d / f"{code}.csv"
    if not p.exists() or time.time() - p.stat().st_mtime > 6 * 3600:
        fetch(f"{BASE}data/by_station/{code}.csv", p, ok404=True)
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_csv(p, dtype={"station_code": str})
    out = pd.DataFrame({
        "station_id": "slf:" + code,
        "date": pd.to_datetime(df["measure_date"].str[:10]),
        "depth_cm": pd.to_numeric(df.get("HS"), errors="coerce"),
        "snowfall_cm": pd.to_numeric(df.get("HN_1D"), errors="coerce"),
    })
    out = out.dropna(subset=["depth_cm", "snowfall_cm"], how="all").drop_duplicates("date", keep="last")
    return out


def build():
    d = RAW / "slf"
    d.mkdir(parents=True, exist_ok=True)
    st = pd.read_csv(io.BytesIO(fetch(BASE + "stations.csv")), dtype={"station_code": str})
    log(f"slf: {len(st)} study plots")
    with ThreadPoolExecutor(3) as ex:
        frames = list(ex.map(lambda c: fetch_plot(c, d), st["station_code"]))
    daily = pd.concat([f for f in frames if len(f)], ignore_index=True)
    stations = pd.DataFrame({
        "source": "slf",
        "station_id": "slf:" + st["station_code"],
        "name": st["label"],
        "lat": st["lat"],
        "lon": st["lon"],
        "elev_m": st["elevation"].astype(float),
        "country": "CH",
        "network": "SLF study plot (" + st["network"].astype(str) + ")",
        "is_hero": st["station_code"].isin(HEROES),
        "credit": "slf",
    })
    return stations, daily
