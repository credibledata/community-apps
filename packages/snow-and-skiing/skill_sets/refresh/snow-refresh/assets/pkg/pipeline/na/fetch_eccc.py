"""ECCC climate daily (MSC GeoMet OGC API) for Canadian mountain and ski-area stations, this season.

Station set: Canadian climate stations reporting daily since 1 Oct of this year that are at 900 m or
higher, or within 30 km of a Canadian ski area in data-local/tables/ski_areas.parquet (if present).
History for the same stations comes from GHCN-Daily (CAN* ids hold the same ECCC observations).
Writes raw/eccc/stations.json, raw/eccc/selected.parquet and raw/eccc/daily.parquet.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import TABLES, TODAY, get, log, raw_dir  # noqa: E402

API = "https://api.weather.gc.ca/collections"
OUT = raw_dir("eccc")
SEASON_START = f"{TODAY.year if TODAY.month >= 8 else TODAY.year - 1}-08-01"


def hav_km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(a))


def stations():
    path = OUT / "stations.json"
    r = get(f"{API}/climate-stations/items", params={"f": "json", "limit": 10000, "COUNTRY": "CAN"}, timeout=600)
    path.write_text(r.text)
    feats = json.loads(r.text)["features"]
    rows = []
    for f in feats:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2] if f.get("geometry") else (None, None)
        rows.append({"climate_id": p["CLIMATE_IDENTIFIER"], "name": p["STATION_NAME"], "prov": p["PROV_STATE_TERR_CODE"],
                     "lat": lat, "lon": lon, "elev_m": pd.to_numeric(p.get("ELEVATION"), errors="coerce"),
                     "dly_first": p.get("DLY_FIRST_DATE"), "dly_last": p.get("DLY_LAST_DATE")})
    return pd.DataFrame(rows)


def select(st):
    st = st[st["dly_last"].notna() & (st["dly_last"] >= f"{TODAY.year if TODAY.month >= 10 else TODAY.year - 1}-10-01")].copy()
    st = st[st["lat"].notna()]
    st["near_ski_km"] = np.nan
    ski = TABLES / "ski_areas.parquet"
    if ski.exists():
        a = pd.read_parquet(ski, columns=["country", "lat", "lon", "is_lost"])
        a = a[(a["country"] == "CA") & ~a["is_lost"].fillna(False) & a["lat"].notna()]
        d = hav_km(st["lat"].to_numpy()[:, None], st["lon"].to_numpy()[:, None], a["lat"].to_numpy()[None, :], a["lon"].to_numpy()[None, :])
        st["near_ski_km"] = d.min(axis=1)
    keep = (st["elev_m"] >= 900) | (st["near_ski_km"] <= 30)
    return st[keep]


def daily(cid):
    r = get(f"{API}/climate-daily/items", params={"f": "json", "limit": 10000, "CLIMATE_IDENTIFIER": cid,
                                                   "datetime": f"{SEASON_START}/{TODAY.isoformat()}"}, timeout=300)
    feats = json.loads(r.text).get("features", [])
    out = []
    for f in feats:
        p = f["properties"]
        out.append({"climate_id": cid, "date": p["LOCAL_DATE"][:10], "depth_cm": p.get("SNOW_ON_GROUND"),
                    "depth_flag": p.get("SNOW_ON_GROUND_FLAG"), "snowfall_cm": p.get("TOTAL_SNOW"), "snowfall_flag": p.get("TOTAL_SNOW_FLAG"),
                    "precip_mm": p.get("TOTAL_PRECIPITATION"), "precip_flag": p.get("TOTAL_PRECIPITATION_FLAG"),
                    "tmax_c": p.get("MAX_TEMPERATURE"), "tmin_c": p.get("MIN_TEMPERATURE")})
    return out


def main():
    st = stations()
    sel = select(st)
    sel.to_parquet(OUT / "selected.parquet", index=False)
    log("ECCC stations", len(st), "selected", len(sel))
    rows = []
    with ThreadPoolExecutor(3) as ex:
        for out in ex.map(daily, sel["climate_id"]):
            rows.extend(out)
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    for c in ("depth_cm", "snowfall_cm", "precip_mm", "tmax_c", "tmin_c"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("depth_flag", "snowfall_flag", "precip_flag"):
        df[c] = df[c].astype("string")
    df.to_parquet(OUT / "daily.parquet", index=False)
    log("ECCC daily rows", len(df), df["date"].min(), df["date"].max())


if __name__ == "__main__":
    main()
