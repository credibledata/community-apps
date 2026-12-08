"""BC River Forecast Centre: automated snow pillows (daily SWE, hourly depth) and manual snow surveys.

Daily values are the 16:00 UTC reading (08:00 PST, a morning reading), dated by that UTC date.
Writes raw/bc_rfc/pillow_daily.parquet (loc_id, date, swe_mm, depth_cm), raw/bc_rfc/manual.parquet
and the two DataBC location layers as JSON.
"""
from __future__ import annotations

import io
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import get, log, raw_dir  # noqa: E402

BASE = "https://www.env.gov.bc.ca/wsd/data_searches/snow/asws/data/"
WFS = ("https://openmaps.gov.bc.ca/geo/pub/wfs?service=WFS&version=2.0.0&request=GetFeature&typeName={t}"
       "&outputFormat=json&srsName=EPSG:4326")
FILES = ["SW_DailyArchive.csv", "SWDaily.csv", "SW.csv", "SD_Archive.csv", "SD.csv", "allmss_archive.csv", "allmss_current.csv"]
OUT = raw_dir("bc_rfc")


def download():
    for f in FILES:
        r = get(BASE + f, timeout=600)
        (OUT / f).write_bytes(r.content)
        log(f, len(r.content))
    for name, t in (("asws_locations.json", "WHSE_WATER_MANAGEMENT.SSL_SNOW_ASWS_STNS_SP"),
                    ("mss_locations.json", "WHSE_WATER_MANAGEMENT.SSL_SNOW_MSS_LOCS_SP")):
        r = get(WFS.format(t=t), timeout=300)
        json.loads(r.text)
        (OUT / name).write_text(r.text)


def wide_to_long(path, value_name, hourly):
    df = pd.read_csv(path, low_memory=False)
    df = df.rename(columns={df.columns[0]: "ts"})
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce")
    df = df[df["ts"].notna()]
    if hourly:
        df = df[df["ts"].dt.hour == 16]
    long = df.melt(id_vars="ts", var_name="col", value_name=value_name)
    long[value_name] = pd.to_numeric(long[value_name], errors="coerce")
    long = long[long[value_name].notna()]
    long["loc_id"] = long["col"].str.split(" ").str[0]
    long["date"] = long["ts"].dt.date
    return long[["loc_id", "date", value_name]].drop_duplicates(["loc_id", "date"], keep="last")


def build():
    swe = pd.concat([wide_to_long(OUT / "SW_DailyArchive.csv", "swe_mm", False),
                     wide_to_long(OUT / "SWDaily.csv", "swe_mm", False),
                     wide_to_long(OUT / "SW.csv", "swe_mm", True)])
    swe = swe.drop_duplicates(["loc_id", "date"], keep="first")  # archive first, then current daily, then hourly
    dep = pd.concat([wide_to_long(OUT / "SD_Archive.csv", "depth_cm", True), wide_to_long(OUT / "SD.csv", "depth_cm", True)])
    dep = dep.drop_duplicates(["loc_id", "date"], keep="first")
    df = swe.merge(dep, on=["loc_id", "date"], how="outer")
    df.to_parquet(OUT / "pillow_daily.parquet", index=False)
    log("pillow rows", len(df), df["loc_id"].nunique(), df["date"].min(), df["date"].max())
    mss = []
    for f in ("allmss_archive.csv", "allmss_current.csv"):
        m = pd.read_csv(OUT / f, skipinitialspace=True)
        m.columns = [c.strip() for c in m.columns]
        mss.append(m)
    m = pd.concat(mss).drop_duplicates()
    m = m.rename(columns={"Snow Course Name": "name", "Number": "loc_id", "Elev. metres": "elev_m", "Date of Survey": "date",
                          "Snow Depth cm": "depth_cm", "Water Equiv. mm": "swe_mm", "Survey Code": "code",
                          "Density %": "density_pct", "Survey Period": "period"})
    m["date"] = pd.to_datetime(m["date"], errors="coerce").dt.date
    for c in ("elev_m", "depth_cm", "swe_mm"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    m = m[["loc_id", "name", "elev_m", "date", "period", "depth_cm", "swe_mm", "code"]]
    m["code"] = m["code"].astype(str)
    m.to_parquet(OUT / "manual.parquet", index=False)
    log("manual rows", len(m), m["loc_id"].nunique())


if __name__ == "__main__":
    if "--no-download" not in sys.argv:
        download()
    build()
