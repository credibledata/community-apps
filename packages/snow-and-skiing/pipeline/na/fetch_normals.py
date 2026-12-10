"""NOAA NCEI U.S. Climate Normals 1991-2020: snow fields per station, streamed from the bulk tars.

Nothing is written to disk but the result: the tar.gz is read as a stream and each station CSV parsed in
memory. Writes raw/normals/annual_snow.parquet (one row per station) and raw/normals/dec25.parquet (the
daily snow-depth odds on 25 December).
"""
from __future__ import annotations

import io
import os
import sys
import tarfile

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import _session, log, raw_dir  # noqa: E402

BASE = "https://www.ncei.noaa.gov/data/{p}/1991-2020/archive/"
ANN = BASE.format(p="normals-annualseasonal") + "us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz"
DLY = BASE.format(p="normals-daily") + "us-climate-normals_1991-2020_v1.0.1_daily_multivariate_by-station_c20230404.tar.gz"
OUT = raw_dir("normals")
ANN_FIELDS = ["ANN-SNOW-NORMAL", "DJF-SNOW-NORMAL", "MAM-SNOW-NORMAL", "SON-SNOW-NORMAL",
              "ANN-SNOW-AVGNDS-GE010TI", "ANN-SNOW-AVGNDS-GE050TI", "ANN-SNOW-AVGNDS-GE100TI",
              "ANN-SNWD-AVGNDS-GE001WI", "ANN-SNWD-AVGNDS-GE005WI", "ANN-SNWD-AVGNDS-GE010WI",
              "ANN-PRCP-NORMAL"]


def stream(url, handle):
    with _session.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        r.raw.decode_content = True
        with tarfile.open(fileobj=r.raw, mode="r|gz") as tf:
            n = 0
            for m in tf:
                if not m.isfile() or not m.name.endswith(".csv"):
                    continue
                f = tf.extractfile(m)
                if f is None:
                    continue
                handle(f.read())
                n += 1
                if n % 2000 == 0:
                    log(url.rsplit("/", 1)[-1][:40], n)


def main():
    ann_rows, dly_rows = [], []

    def ann(b):
        df = pd.read_csv(io.BytesIO(b), dtype=str)
        have = [c for c in ANN_FIELDS if c in df.columns]
        if not any(c.startswith("ANN-SNOW") for c in have):
            return
        r = df.iloc[0]
        row = {"station": r["STATION"], "name": r["NAME"], "lat": float(r["LATITUDE"]), "lon": float(r["LONGITUDE"]),
               "elev_m": float(r["ELEVATION"])}
        for c in ANN_FIELDS:
            row[c] = pd.to_numeric(r.get(c), errors="coerce") if c in df.columns else None
            row["comp_" + c] = r.get("comp_flag_" + c) if c in df.columns else None
            row["years_" + c] = pd.to_numeric(r.get("years_" + c), errors="coerce") if c in df.columns else None
        ann_rows.append(row)

    def dly(b):
        df = pd.read_csv(io.BytesIO(b), dtype=str)
        cols = [c for c in df.columns if c.startswith("DLY-SNWD-PCTALL") or c.startswith("DLY-SNOW-PCTALL")]
        if not cols:
            return
        d = df[(df["month"].astype(int) == 12) & (df["day"].astype(int) == 25)]
        if d.empty:
            return
        r = d.iloc[0]
        row = {"station": r["STATION"]}
        for c in cols:
            row[c] = pd.to_numeric(r[c], errors="coerce")
            row["comp_" + c] = r.get("comp_flag_" + c)
            row["years_" + c] = pd.to_numeric(r.get("years_" + c), errors="coerce")
        dly_rows.append(row)

    stream(ANN, ann)
    pd.DataFrame(ann_rows).to_parquet(OUT / "annual_snow.parquet", index=False)
    log("annual stations with snow normals", len(ann_rows))
    stream(DLY, dly)
    pd.DataFrame(dly_rows).to_parquet(OUT / "dec25.parquet", index=False)
    log("daily stations with snow odds", len(dly_rows))


if __name__ == "__main__":
    main()
