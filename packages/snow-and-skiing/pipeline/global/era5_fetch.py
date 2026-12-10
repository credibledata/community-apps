"""ERA5-Land snow depth (0.1 deg) and ERA5 snowfall (0.25 deg) at every cell holding a ski area.

Source: Open-Meteo's public AWS bucket (s3://openmeteo/data/copernicus_era5_land/snow_depth and
copernicus_era5/snowfall_water_equivalent), keyless, CC BY 4.0, hourly. Year files (year_YYYY.om)
until the last full year archived, then 21-day chunk files (chunk_N.om, N * 504 h after 1970-01-01).

Writes one small Parquet per source file under data-local/work/global/era5/{sd,sf}/ (resumable:
existing files are skipped, except the last few chunks, which are re-read because Open-Meteo
appends to them). Daily values are UTC days: mean snow depth, summed snowfall water.

Usage: era5_fetch.py [--only sd|sf] [--years 2020-2022] [--workers 4]
"""
from __future__ import annotations

import argparse
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, log  # noqa: E402
from omread import BlockCachedS3  # noqa: E402
import s3fs  # noqa: E402
from omfiles import OmFileReader  # noqa: E402

FIRST_YEAR = 1950
EPOCH = pd.Timestamp("1970-01-01")
VARS = {
    # key: (bucket path, grid step deg, n lat, n lon)
    "sd": ("copernicus_era5_land/snow_depth", 0.1, 1801, 3600),
    "sf": ("copernicus_era5/snowfall_water_equivalent", 0.25, 721, 1440),
}
OUT = WORK / "era5"
REFRESH_LAST_CHUNKS = 3


def cell_list() -> pd.DataFrame:
    import duckdb

    df = duckdb.sql(
        f"select distinct era5_cell from '{TABLES / 'ski_areas.parquet'}' where era5_cell is not null"
    ).df()
    p = df["era5_cell"].str.split("_", expand=True).astype(int)
    df["lat10"], df["lon10"] = p[0], p[1]
    df["i"] = df["lat10"] + 900
    df["j"] = (df["lon10"] + 1800) % 3600
    lat, lon = df["lat10"] / 10, df["lon10"] / 10
    df["i25"] = np.floor((lat + 90) * 4 + 0.5).astype(int)
    df["j25"] = (np.floor((lon + 180) * 4 + 0.5).astype(int)) % 1440
    df["sf_cell"] = df["i25"].astype(str) + "_" + df["j25"].astype(str)
    # Coastal cells that ERA5-Land treats as sea have no data: read the nearest land cell instead.
    from omread import open_om

    i0, i1 = int(df["i"].min()) - 5, int(df["i"].max()) + 5
    hs = np.asarray(open_om(BlockCachedS3(skip_instance_cache=True), "copernicus_era5_land/static/HSURF.om")[i0 : i1 + 1, :])
    land = hs > -500
    df["src_cell"] = df["era5_cell"]
    for k in np.where(~land[df["i"] - i0, df["j"]])[0]:
        ci, cj = int(df.at[k, "i"]) - i0, int(df.at[k, "j"])
        best = None
        for di in range(-5, 6):
            for dj in range(-5, 6):
                a, b = ci + di, (cj + dj) % 3600
                if 0 <= a < land.shape[0] and land[a, b]:
                    dist = di * di + (dj * np.cos(np.radians(df.at[k, "lat10"] / 10))) ** 2
                    if best is None or dist < best[0]:
                        best = (dist, a, b)
        if best is not None:
            df.at[k, "i"], df.at[k, "j"] = best[1] + i0, best[2]
            df.at[k, "src_cell"] = f"{best[1] + i0 - 900}_{best[2] - 1800}"
    df["cell_elev_m"] = hs[df["i"] - i0, df["j"]]
    return df.sort_values(["i", "j"]).reset_index(drop=True)


def file_list(fs, var):
    path = VARS[var][0]
    names = [p.split("/")[-1] for p in fs.ls(f"openmeteo/data/{path}/")]
    years = sorted(int(m.group(1)) for n in names if (m := re.match(r"year_(\d{4})\.om$", n)))
    chunks = sorted(int(m.group(1)) for n in names if (m := re.match(r"chunk_(\d+)\.om$", n)))
    last_year = years[-1]
    out = [(f"year_{y}.om", pd.Timestamp(y, 1, 1)) for y in years if y >= FIRST_YEAR]
    year_end = pd.Timestamp(last_year + 1, 1, 1)
    for n in chunks:
        t0 = EPOCH + pd.Timedelta(hours=n * 504)
        if t0 + pd.Timedelta(hours=504) <= year_end:
            continue
        out.append((f"chunk_{n}.om", t0))
    return out, year_end


def runs(cols: np.ndarray, gap=12):
    """Group sorted column indices into runs read in one call."""
    out = []
    s = cols[0]
    p = cols[0]
    for c in cols[1:]:
        if c - p > gap:
            out.append((s, p))
            s = c
        p = c
    out.append((s, p))
    return out


def read_file(var, name, t0, keep_from, cells):
    path, step, nlat, nlon = VARS[var]
    # Whole-file download, read locally, delete: per-cell range reads are latency bound, and the
    # ski-area rows cover most of each file anyway. At most 4 files are in flight (4 workers).
    fs = s3fs.S3FileSystem(anon=True, skip_instance_cache=True)
    tmp = OUT / "tmp" / f"{var}_{name}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    t0_fetch = time.time()
    for k in range(5):
        try:
            fs.get_file(f"openmeteo/data/{path}/{name}", str(tmp))
            break
        except Exception:  # noqa: BLE001
            if k == 4:
                raise
            time.sleep(5 * 2 ** k)
    fetch_s = time.time() - t0_fetch
    nbytes = tmp.stat().st_size
    r = OmFileReader.from_path(str(tmp))
    T = r.shape[2]
    ndays = T // 24
    if var == "sd":
        key, ii, jj = "era5_cell", "i", "j"
    else:
        key, ii, jj = "sf_cell", "i25", "j25"
    sub = cells[[key, ii, jj]].drop_duplicates(key)
    frames = []
    for i, g in sub.groupby(ii):
        cols = np.sort(g[jj].unique())
        for c0, c1 in runs(cols):
            a = np.asarray(r[int(i) : int(i) + 1, int(c0) : int(c1) + 1, :], dtype=np.float32).reshape(c1 - c0 + 1, T)
            a = a[:, : ndays * 24].reshape(c1 - c0 + 1, ndays, 24)
            if var == "sd":
                d = a.mean(axis=2)  # NaN if any hour is missing
            else:
                d = a.sum(axis=2)
            gg = g[(g[jj] >= c0) & (g[jj] <= c1)]
            for _, row in gg.iterrows():
                frames.append((row[key], d[int(row[jj]) - int(c0)]))
    dates = pd.date_range(t0, periods=ndays, freq="D")
    keep = dates >= keep_from
    ids = np.repeat([f[0] for f in frames], keep.sum())
    vals = np.concatenate([f[1][keep] for f in frames])
    dd = np.tile(dates[keep].values, len(frames))
    if var == "sd":
        vals = np.round(vals * 100, 1)  # m -> cm
        col = "depth_cm"
    else:
        vals = np.round(vals, 1)  # mm water
        col = "snowfall_mm"
    tab = pa.table({key: ids, "date": pa.array(dd).cast(pa.date32()), col: pa.array(vals, pa.float32())})
    r.close()
    tmp.unlink()
    return tab, 1, nbytes, fetch_s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["sd", "sf"], default=None)
    ap.add_argument("--years", default=None, help="e.g. 2020-2022 (year files only)")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    cells = cell_list()
    log(f"{len(cells)} cells, {cells['sf_cell'].nunique()} snowfall cells")
    OUT.mkdir(parents=True, exist_ok=True)
    cells.to_parquet(OUT / "cells.parquet")
    fs = BlockCachedS3(skip_instance_cache=True)
    jobs = []
    for var in (["sd", "sf"] if args.only is None else [args.only]):
        (OUT / var).mkdir(parents=True, exist_ok=True)
        files, year_end = file_list(fs, var)
        chunk_files = [f for f in files if f[0].startswith("chunk")]
        refresh = {f[0] for f in chunk_files[-REFRESH_LAST_CHUNKS:]}
        for name, t0 in files:
            if args.years:
                y0, y1 = map(int, args.years.split("-"))
                if not (name.startswith("year") and y0 <= t0.year <= y1):
                    continue
            dest = OUT / var / name.replace(".om", ".parquet")
            if dest.exists() and name not in refresh:
                continue
            keep_from = t0 if name.startswith("year") else max(t0, year_end)
            jobs.append((var, name, t0, keep_from, dest))
    log(f"{len(jobs)} files to read")
    lock = threading.Lock()
    done = 0
    failed = []
    t_start = time.time()

    def work(job):
        var, name, t0, keep_from, dest = job
        t = time.time()
        tab, nreq, nbytes, fetch_s = read_file(var, name, t0, keep_from, cells)
        tmp = dest.with_name(dest.name + ".tmp")
        pq.write_table(tab, tmp, compression="zstd")
        tmp.replace(dest)
        return f"{var}/{name}: {tab.num_rows:,} rows, {nreq} requests, {nbytes/1e6:.0f} MB, {fetch_s:.0f}s fetching, {time.time()-t:.0f}s"

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, j): j for j in jobs}
        for f in as_completed(futs):
            with lock:
                done += 1
            try:
                log(f"[{done}/{len(jobs)} {time.time()-t_start:.0f}s]", f.result())
            except Exception as e:  # noqa: BLE001
                failed.append(futs[f][1])
                log("FAILED", futs[f][:2], repr(e))
    if failed:
        log(f"FAILED {len(failed)} files; rerun to retry them")
        sys.exit(1)


if __name__ == "__main__":
    main()
