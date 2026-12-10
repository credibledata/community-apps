"""MeteoSwiss manual network (ogd-nime): daily snow depth at 06 UTC, new snow, precipitation.

Every station that measures snow depth (hto000d0). Files are keyless on data.geo.admin.ch, CC BY 4.0,
"Source: MeteoSwiss". The historical file runs to the last 31 Dec and is cached; the recent file
(this year to today) is fetched on every run.
"""
from __future__ import annotations

import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SEASON_FROM, fetch, log  # noqa: E402

BASE = "https://data.geo.admin.ch/ch.meteoschweiz.ogd-nime/"
HEROES = {"SAE", "DAV", "ARO"}  # Weissfluhjoch's hero series is SLF's (from 1936)
COLS = {"hto000d0": "depth_cm", "hns000d0": "snowfall_cm", "rre150d0": "precip_mm"}


def read_csv(b: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(b), sep=";", encoding="latin-1", dtype=str)
    df.columns = [c.strip() for c in df.columns]
    return df


def fetch_station(abbr: str, d: Path) -> pd.DataFrame:
    low = abbr.lower()
    hist = d / f"{low}_d_historical.csv"
    rec = fetch(f"{BASE}{low}/ogd-nime_{low}_d_recent.csv", ok404=True)
    # season only: the historical file is needed only when the recent one starts after the season
    need_hist = not SEASON_FROM or not rec or \
        pd.to_datetime(read_csv(rec)["reference_timestamp"].str[:10], format="%d.%m.%Y").min() > pd.Timestamp(SEASON_FROM)
    if need_hist and not hist.exists():
        fetch(f"{BASE}{low}/ogd-nime_{low}_d_historical.csv", hist, ok404=True)
    parts = []
    if hist.exists():
        parts.append(read_csv(hist.read_bytes()))
    if rec:
        parts.append(read_csv(rec))
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts, ignore_index=True)
    out = pd.DataFrame({"date": pd.to_datetime(df["reference_timestamp"].str[:10], format="%d.%m.%Y")})
    for src, dst in COLS.items():
        out[dst] = pd.to_numeric(df[src], errors="coerce") if src in df.columns else float("nan")
    out = out.dropna(subset=["depth_cm", "snowfall_cm"], how="all")
    out = out.drop_duplicates("date", keep="last")
    out["station_id"] = f"meteoswiss:{abbr}"
    return out


def build():
    d = RAW / "meteoswiss"
    d.mkdir(parents=True, exist_ok=True)
    meta = read_csv(fetch(BASE + "ogd-nime_meta_stations.csv"))
    inv = read_csv(fetch(BASE + "ogd-nime_meta_datainventory.csv"))
    snow = sorted(set(inv.loc[inv["parameter_shortname"] == "hto000d0", "station_abbr"]))
    log(f"meteoswiss: {len(snow)} stations with snow depth")
    with ThreadPoolExecutor(4) as ex:
        frames = list(ex.map(lambda a: fetch_station(a, d), snow))
    daily = pd.concat([f for f in frames if len(f)], ignore_index=True)
    m = meta[meta["station_abbr"].isin(snow)].copy()
    st = pd.DataFrame({
        "source": "meteoswiss",
        "station_id": "meteoswiss:" + m["station_abbr"],
        "name": m["station_name"],
        "lat": pd.to_numeric(m["station_coordinates_wgs84_lat"]),
        "lon": pd.to_numeric(m["station_coordinates_wgs84_lon"]),
        "elev_m": pd.to_numeric(m["station_height_masl"]),
        "country": "CH",
        "network": "MeteoSwiss manual network",
        "is_hero": m["station_abbr"].isin(HEROES),
        "credit": "meteoswiss",
    })
    return st, daily


if __name__ == "__main__":
    st, daily = build()
    print(st.head(), len(st), len(daily))
