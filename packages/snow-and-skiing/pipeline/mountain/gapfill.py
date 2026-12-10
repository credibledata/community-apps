"""The gap fill: ECMWF IFS weather for the days after ERA5-Land's last day, to drive the same mountain model.

ERA5-Land arrives about 6 days late. For the days from the day after its last day to yesterday (UTC), the model is
driven by ECMWF IFS (Open-Meteo bucket s3://openmeteo/data/ecmwf_ifs, CC BY 4.0, hourly, the O1280 reduced Gaussian
grid, about 9 km; history kept since 2017). Those days are marked provisional and are replaced when ERA5-Land arrives
(the next refresh reruns the model from ERA5 for every day ERA5 now covers).

Each ERA5-Land cell reads the IFS grid point nearest its centre. IFS temperatures are moved from the IFS surface height
(ecmwf_ifs/static/HSURF) to the ERA5-Land cell height with the model's tuned lapse rate; then the model treats them as
it treats ERA5-Land (load_met in snowmodel.py). Precipitation is the IFS value at the point.

Writes data-local/work/mountain/met/ifs/<file>.parquet: era5_cell, date, tmean_c, tmin_c, tmax_c, tpw_c, precip_mm,
ifs_elev_m (raw IFS values; temperatures at the IFS height). Only whole UTC days up to yesterday are kept, so forecast
hours in the newest chunk are never used. Resumable: existing files are skipped except the newest two chunks.

Usage: gapfill.py fetch [--from 2025-10-01] [--cells all|model]
"""
from __future__ import annotations

import argparse
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from httpom import HttpOm  # noqa: E402
from omfiles import OmFileReader  # noqa: E402
import snowmodel as SM  # noqa: E402

OUT = SM.MET / "ifs"
EPOCH = pd.Timestamp("1970-01-01")
VARS = {"t": "ecmwf_ifs/temperature_2m", "p": "ecmwf_ifs/precipitation"}
REFRESH_LAST = 2


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def today():
    import os

    t = os.environ.get("SNOWLINE_TODAY")
    return pd.Timestamp(t) if t else pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


def o1280():
    """Latitudes (north to south) and the first index and length of each row of the O1280 grid."""
    x, _ = np.polynomial.legendre.leggauss(2560)
    lats = np.degrees(np.arcsin(x))[::-1]
    nl = np.array([4 * i + 16 for i in range(1, 1281)])
    nl = np.concatenate([nl, nl[::-1]])
    off = np.concatenate([[0], np.cumsum(nl)[:-1]])
    return lats, nl, off


def grid_index(lat, lon):
    lats, nl, off = o1280()
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    r = np.abs(lats[None, :] - lat[:, None]).argmin(axis=1)
    n = nl[r]
    j = np.round((lon % 360) / (360 / n)).astype(int) % n
    return off[r] + j


def cell_points(which="model"):
    c = pd.read_parquet(SM.TABLES / "cells.parquet")[["era5_cell", "lat", "lon", "cell_elev_m"]]
    if which == "model":
        d = pd.read_parquet(SM.TABLES / "area_driver.parquet")
        a = pd.read_parquet(SM.TABLES / "area_card.parquet", columns=["area_id", "era5_cell"])
        keep = set(a[a["area_id"].isin(d.loc[d["snow_source"] == "era5", "area_id"])]["era5_cell"])
        c = c[c["era5_cell"].isin(keep)]
    c = c.copy()
    c["k"] = grid_index(c["lat"], c["lon"])
    return c.sort_values("k").reset_index(drop=True)


def list_chunks():
    import requests

    r = requests.get("https://openmeteo.s3.us-west-2.amazonaws.com/",
                     params={"list-type": "2", "prefix": f"data/{VARS['t']}/"}, timeout=60)
    r.raise_for_status()
    return sorted(int(m) for m in re.findall(r"chunk_(\d+)\.om</Key>", r.text))


def read_points(fs, path, ks, workers=4):
    """Hourly series [len(ks), T] for grid indices ks (sorted), in runs of nearby points."""
    runs, s = [], 0
    for i in range(1, len(ks) + 1):
        if i == len(ks) or ks[i] - ks[i - 1] > 12:
            runs.append((s, i))
            s = i
    tl = threading.local()

    def one(run):
        r = getattr(tl, "r", None)
        if r is None:
            r = tl.r = OmFileReader.from_fsspec(fs, path)
        a, b = run
        k0, k1 = int(ks[a]), int(ks[b - 1])
        block = np.asarray(r[0:1, k0 : k1 + 1, :], dtype=np.float32)[0]
        return a, block[np.asarray(ks[a:b]) - k0]

    T = None
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for a, blk in ex.map(one, runs):
            if T is None:
                T = np.full((len(ks), blk.shape[1]), np.nan, np.float32)
            T[a : a + len(blk)] = blk
    return T


def fetch(start: pd.Timestamp, which: str):
    OUT.mkdir(parents=True, exist_ok=True)
    pts = cell_points(which)
    uk = np.unique(pts["k"].to_numpy())
    fs = HttpOm(block=64 * 1024)
    hs = np.asarray(OmFileReader.from_fsspec(fs, "openmeteo/data/ecmwf_ifs/static/HSURF.om")[0:1, :]).ravel()
    pts["ifs_elev_m"] = hs[pts["k"]]
    last_day = today() - pd.Timedelta(days=1)
    chunks = [n for n in list_chunks() if EPOCH + pd.Timedelta(hours=(n + 1) * 504) > start]
    newest = set(chunks[-REFRESH_LAST:])
    log(f"{len(pts)} cells, {len(uk)} IFS points, chunks {chunks[0]}-{chunks[-1]}, days up to {last_day.date()}")
    t_start = time.time()
    for n in chunks:
        dest = OUT / f"chunk_{n}.parquet"
        if dest.exists() and n not in newest:
            continue
        t = time.time()
        fs = HttpOm(block=64 * 1024)
        t0 = EPOCH + pd.Timedelta(hours=n * 504)
        H = {v: read_points(fs, f"openmeteo/data/{p}/chunk_{n}.om", uk) for v, p in VARS.items()}
        nd = H["t"].shape[1] // 24
        dates = pd.date_range(t0, periods=nd, freq="D")
        th = H["t"][:, : nd * 24].reshape(len(uk), nd, 24)
        ph = np.clip(H["p"][:, : nd * 24].reshape(len(uk), nd, 24), 0, None)
        psum = ph.sum(axis=2)
        with np.errstate(invalid="ignore", divide="ignore"):
            tpw = np.where(psum >= 0.1, (th * ph).sum(axis=2) / np.where(psum > 0, psum, 1), np.nan)
        daily = {"tmean_c": th.mean(axis=2), "tmin_c": th.min(axis=2), "tmax_c": th.max(axis=2), "tpw_c": tpw, "precip_mm": psum}
        keep = np.asarray((dates >= start) & (dates <= last_day))
        if not keep.any():
            continue
        row = np.searchsorted(uk, pts["k"].to_numpy())
        nk = int(keep.sum())
        tab = pa.table({
            "era5_cell": np.repeat(pts["era5_cell"].to_numpy(), nk),
            "date": pa.array(np.tile(dates[keep].values, len(pts))).cast(pa.date32()),
            **{c: pa.array(np.round(v[row][:, keep].ravel(), 2), pa.float32()) for c, v in daily.items()},
            "ifs_elev_m": pa.array(np.repeat(pts["ifs_elev_m"].to_numpy(), nk), pa.float32()),
        })
        tmp = dest.with_name("." + dest.name + ".tmp")
        pq.write_table(tab, tmp, compression="zstd")
        tmp.replace(dest)
        log(f"[{time.time() - t_start:.0f}s] chunk_{n}: {dates[keep][0].date()} to {dates[keep][-1].date()}, {tab.num_rows:,} rows, "
            f"{fs.requests} requests, {fs.bytes / 1e6:.0f} MB, {time.time() - t:.0f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["fetch"])
    ap.add_argument("--from", dest="start", default=None, help="first day (default: 10 days before ERA5-Land's last day)")
    ap.add_argument("--cells", default="model", choices=["model", "all"])
    args = ap.parse_args()
    start = pd.Timestamp(args.start) if args.start else SM.met_last_day() - pd.Timedelta(days=10)
    fetch(start, args.cells)


if __name__ == "__main__":
    main()
