"""Daily weather at every ERA5-Land cell that holds a ski area, for the mountain snow model.

Source: Open-Meteo's public AWS bucket (s3://openmeteo/data, keyless, CC BY 4.0), hourly:
  copernicus_era5_land/temperature_2m   0.1 deg, the cell read is cells.parquet's data cell (i, j)
  copernicus_era5/precipitation         0.25 deg, the ERA5 cell nearest the ERA5-Land cell (i25, j25)
Year files (year_YYYY.om) until the last archived year, then 21-day chunk files (chunk_N.om, N * 504 h after
1970-01-01). Only the cells needed are read, by HTTP range requests (httpom.py), at most 4 at a time.

Writes one Parquet per source file (resumable: existing files are skipped, except the last few chunks, which
Open-Meteo appends to):
  data-local/work/mountain/met/t/<file>.parquet  era5_cell, date, tmean_c, tmin_c, tmax_c, tpw_c
  data-local/work/mountain/met/p/<file>.parquet  sf_cell, date, precip_mm
Days are UTC days. tpw_c is the precipitation-weighted mean temperature of the day (the temperature while it
was precipitating, at the ERA5 precipitation cell's hourly rates), null when the day had under 0.1 mm.

Usage: fetch.py [--from-year 1990] [--files N] [--workers 4]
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

PKG = HERE.parents[1]
CELLS = PKG / "data-local" / "work" / "global" / "era5" / "cells.parquet"
OUT = PKG / "data-local" / "work" / "mountain" / "met"
EPOCH = pd.Timestamp("1970-01-01")
T_PATH = "copernicus_era5_land/temperature_2m"
P_PATH = "copernicus_era5/precipitation"
REFRESH_LAST_CHUNKS = 3


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def file_list(path, first_year):
    import requests

    # S3 list (public, XML), so no s3fs round trips
    names, token = [], None
    while True:
        params = {"list-type": "2", "prefix": f"data/{path}/"}
        if token:
            params["continuation-token"] = token
        r = requests.get("https://openmeteo.s3.us-west-2.amazonaws.com/", params=params, timeout=60)
        r.raise_for_status()
        names += re.findall(r"<Key>[^<]*/([^/<]+)</Key>", r.text)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", r.text)
        if not m:
            break
        token = m.group(1)
    years = sorted(int(m.group(1)) for n in names if (m := re.match(r"year_(\d{4})\.om$", n)))
    chunks = sorted(int(m.group(1)) for n in names if (m := re.match(r"chunk_(\d+)\.om$", n)))
    year_end = pd.Timestamp(years[-1] + 1, 1, 1)
    out = [(f"year_{y}.om", pd.Timestamp(y, 1, 1)) for y in years if y >= first_year]
    for n in chunks:
        t0 = EPOCH + pd.Timedelta(hours=n * 504)
        if t0 + pd.Timedelta(hours=504) <= year_end:
            continue
        out.append((f"chunk_{n}.om", t0))
    return out, year_end


def read_cells(fs, path, keys, ii, jj, workers):
    """Hourly series for each (key, i, j): dict key -> float32 array [T]."""
    tl = threading.local()
    rows = {}
    for k, i, j in zip(keys, ii, jj):
        rows.setdefault(int(i), []).append((k, int(j)))

    def one_row(i):
        r = getattr(tl, "r", None)
        if r is None:
            r = tl.r = OmFileReader.from_fsspec(fs, path)
        out = {}
        for k, j in rows[i]:
            out[k] = np.asarray(r[i : i + 1, j : j + 1, :], dtype=np.float32).ravel()
        return out

    res = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for part in ex.map(one_row, sorted(rows)):
            res.update(part)
    return res


def do_file(name, t0, keep_from, cells, workers):
    fs = HttpOm(block=64 * 1024)
    sf = cells[["sf_cell", "i25", "j25"]].drop_duplicates("sf_cell")
    P = read_cells(fs, f"openmeteo/data/{P_PATH}/{name}", sf["sf_cell"], sf["i25"], sf["j25"], workers)
    T = read_cells(fs, f"openmeteo/data/{T_PATH}/{name}", cells["era5_cell"], cells["i"], cells["j"], workers)
    nT = min(len(next(iter(T.values()))), len(next(iter(P.values()))))
    nd = nT // 24
    dates = pd.date_range(t0, periods=nd, freq="D")
    keep = np.asarray(dates >= keep_from)
    dd = dates[keep].values
    # precipitation per ERA5 cell
    pk, pv = [], []
    Pd = {}
    for k, a in P.items():
        h = a[: nd * 24].reshape(nd, 24)
        Pd[k] = h
        pk.append(k)
        pv.append(h.sum(axis=1))  # NaN if any hour missing
    ptab = pa.table({
        "sf_cell": np.repeat(pk, keep.sum()),
        "date": pa.array(np.tile(dd, len(pk))).cast(pa.date32()),
        "precip_mm": pa.array(np.round(np.concatenate([v[keep] for v in pv]), 2), pa.float32()),
    })
    tk, cols = [], {"tmean_c": [], "tmin_c": [], "tmax_c": [], "tpw_c": []}
    for k, sfk in zip(cells["era5_cell"], cells["sf_cell"]):
        h = T[k][: nd * 24].reshape(nd, 24)
        ph = np.clip(Pd[sfk], 0, None)
        psum = ph.sum(axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            tpw = np.where(psum >= 0.1, (h * ph).sum(axis=1) / np.where(psum > 0, psum, 1), np.nan)
        tk.append(k)
        cols["tmean_c"].append(h.mean(axis=1)[keep])
        cols["tmin_c"].append(h.min(axis=1)[keep])
        cols["tmax_c"].append(h.max(axis=1)[keep])
        cols["tpw_c"].append(tpw[keep])
    ttab = pa.table({
        "era5_cell": np.repeat(tk, keep.sum()),
        "date": pa.array(np.tile(dd, len(tk))).cast(pa.date32()),
        **{c: pa.array(np.round(np.concatenate(v), 2), pa.float32()) for c, v in cols.items()},
    })
    return ttab, ptab, fs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=1990)
    ap.add_argument("--files", type=int, default=None, help="stop after N files (testing)")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    cells = pd.read_parquet(CELLS)
    (OUT / "t").mkdir(parents=True, exist_ok=True)
    (OUT / "p").mkdir(parents=True, exist_ok=True)
    tf, t_end = file_list(T_PATH, args.from_year)
    pf, p_end = file_list(P_PATH, args.from_year)
    assert t_end == p_end, (t_end, p_end)
    pnames = {n for n, _ in pf}
    files = [(n, t0) for n, t0 in tf if n in pnames]  # both variables must have the file
    chunks = [n for n, _ in files if n.startswith("chunk")]
    refresh = set(chunks[-REFRESH_LAST_CHUNKS:])
    jobs = []
    for n, t0 in files:
        dest = OUT / "t" / n.replace(".om", ".parquet")
        if dest.exists() and (OUT / "p" / dest.name).exists() and n not in refresh:
            continue
        keep_from = t0 if n.startswith("year") else max(t0, t_end)
        jobs.append((n, t0, keep_from))
    if args.files:
        jobs = jobs[: args.files]
    log(f"{len(cells)} cells, {cells['sf_cell'].nunique()} precipitation cells; {len(jobs)} files to read")
    t_start = time.time()
    for k, (n, t0, keep_from) in enumerate(jobs, 1):
        t = time.time()
        ttab, ptab, fs = do_file(n, t0, keep_from, cells, args.workers)
        for tab, sub in ((ttab, "t"), (ptab, "p")):
            dest = OUT / sub / n.replace(".om", ".parquet")
            tmp = dest.with_name("." + dest.name + ".tmp")
            pq.write_table(tab, tmp, compression="zstd")
            tmp.replace(dest)
        log(f"[{k}/{len(jobs)} {time.time() - t_start:.0f}s] {n}: {ttab.num_rows:,} t rows, {ptab.num_rows:,} p rows, "
            f"{fs.requests} requests, {fs.bytes / 1e6:.0f} MB, {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
