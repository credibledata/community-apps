"""NOAA IMS 4 km daily snow cover at every northern ski area -> ims_area, ims_area_season.

Source: U.S. National Ice Center IMS via NSIDC (G02156), keyless HTTPS, gzipped ASCII grids of
6144 x 6144 one-character cells (0 outside, 1 open water, 2 land without snow, 3 sea or lake ice,
4 snow-covered land), first data row at the bottom. Polar stereographic, true at 60 N, central
meridian 80 W, WGS84; 4 km cells from x = y = -12,288,000 m (transform from the research script
scripts-global/ims_point.py). Each file is streamed, sampled at the ski areas and discarded.
The date stored is the "Julian day of IMS data log" in the file header (the day analysed; the
file name carries the next day).

Usage: ims.py [--from-year 2004]
"""
from __future__ import annotations

import argparse
import gzip
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, fetch, log, today, write_table  # noqa: E402
from shared.seasons import COMPLETE_FRAC, SNOW_ON_RUN_DAYS, COVER_FILL_DAYS, season_of  # noqa: E402

BASE = "https://noaadata.apps.nsidc.org/NOAA/G02156/4km/"
N = 6144
OUT = WORK / "ims"

_a = 6378137.0
_b = 6356752.314245
_e = math.sqrt(1 - (_b / _a) ** 2)
_lon0 = -80.0
_phic = math.radians(60)


def _t(phi):
    return math.tan(math.pi / 4 - phi / 2) / ((1 - _e * math.sin(phi)) / (1 + _e * math.sin(phi))) ** (_e / 2)


_mc = math.cos(_phic) / math.sqrt(1 - _e * _e * math.sin(_phic) ** 2)
_tc = _t(_phic)


def cell(lat, lon):
    """(row from the top, column) of the 4 km cell holding (lat, lon)."""
    phi = math.radians(lat)
    lam = math.radians(lon - _lon0)
    rho = _a * _mc * _t(phi) / _tc
    x, y = rho * math.sin(lam), -rho * math.cos(lam)
    return int((12288000 - y) / 4000), int((x + 12288000) / 4000)


def areas() -> pd.DataFrame:
    import duckdb

    df = duckdb.sql(f"select area_id, lat, lon from '{TABLES / 'ski_areas.parquet'}' where lat > 0 and lat is not null").df()
    rc = [cell(a, b) for a, b in zip(df["lat"], df["lon"])]
    df["row_top"] = [r for r, _ in rc]
    df["col"] = [c for _, c in rc]
    return df.sort_values("area_id").reset_index(drop=True)


def sample(raw: bytes, rows_file: np.ndarray, cols: np.ndarray):
    """Returns (data day, codes per area) from one decompressed file."""
    head = raw[:4000].decode("latin-1", "replace")
    m = re.search(r"Julian day of IMS data log:\s*(\d{7})", head)
    day = pd.Timestamp(int(m.group(1)[:4]), 1, 1) + pd.Timedelta(days=int(m.group(1)[4:]) - 1) if m else None
    body = raw.rstrip(b"\r\n")
    lines = body.split(b"\n")[-N:]
    if len(lines) != N or any(len(lines[k].rstrip(b"\r")) < N for k in (0, N // 2, N - 1)):
        raise ValueError("unexpected IMS layout")
    codes = np.fromiter((lines[r][c] - 48 for r, c in zip(rows_file, cols)), dtype=np.int16, count=len(cols))
    return day, codes.astype(np.uint8)


def list_year(y):
    h = fetch(f"{BASE}{y}/").decode("latin-1", "replace")
    return sorted(set(re.findall(rf"ims{y}\d{{3}}_00UTC_4km_v[\d.]+\.asc\.gz", h)))


def fetch_year(y, ar, done_names: set):
    names = [n for n in list_year(y) if n not in done_names]
    rows_file = (N - 1 - ar["row_top"].to_numpy())
    cols = ar["col"].to_numpy()

    def one(name):
        try:
            b = fetch(f"{BASE}{y}/{name}", timeout=120)
            day, codes = sample(gzip.decompress(b), rows_file, cols)
            if day is None:
                d = re.search(r"ims(\d{4})(\d{3})", name)
                day = pd.Timestamp(int(d.group(1)), 1, 1) + pd.Timedelta(days=int(d.group(2)) - 2)
            return name, day, codes
        except Exception as e:  # noqa: BLE001
            log(f"ims skip {name}: {e!r}")
            return name, None, None

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, names))
    return [r for r in res if r[1] is not None]


def build_seasons(dates: pd.DatetimeIndex, M: np.ndarray, ar: pd.DataFrame) -> pd.DataFrame:
    """M: [days x areas] codes. Season summaries per area (northern seasons, 1 Aug to 31 Jul)."""
    snow = np.where(M == 4, 1.0, np.where(M == 2, 0.0, np.nan))
    full = pd.date_range(dates.min(), dates.max(), freq="D")
    S = np.full((len(full), M.shape[1]), np.nan, dtype=np.float32)
    S[full.get_indexer(dates)] = snow
    seasons = season_of(full, "N")
    out = []
    cur = int(season_of([today()], "N")[0])
    for s in np.unique(seasons):
        idx = np.where(seasons == s)[0]
        d0 = full[idx[0]]
        if d0.month != 8 or d0.day != 1:
            continue  # partial first season (data start Feb 2004)
        X = S[idx]
        dd = full[idx]
        win = (dd.month >= 11) | (dd.month <= 4)
        present = np.isfinite(X[win]).sum(axis=0)
        need = math.ceil(COMPLETE_FRAC * win.sum()) if s < cur else 10**9
        # bridge gaps of up to COVER_FILL_DAYS inside runs
        C = pd.DataFrame(X).ffill(limit=COVER_FILL_DAYS).to_numpy()
        cb = np.nan_to_num(C, nan=0.0) > 0.5
        n = cb.shape[1]
        run = np.zeros(n, dtype=np.int32)
        first_on = np.full(n, -1)
        best_len = np.zeros(n, dtype=np.int32)
        best_end = np.full(n, -1)
        for j in range(cb.shape[0]):
            run = np.where(cb[j], run + 1, 0)
            hit = (run >= SNOW_ON_RUN_DAYS) & (first_on < 0)
            first_on[hit] = j - SNOW_ON_RUN_DAYS + 1
            better = run > best_len
            best_len = np.where(better, run, best_len)
            best_end = np.where(better, j, best_end)
        off = np.where((best_len >= SNOW_ON_RUN_DAYS) & (best_end + 1 < cb.shape[0]), best_end + 1, -1)
        if s == cur:
            off = np.where(best_end == cb.shape[0] - 1, -1, off)  # still snow-covered now
        df = pd.DataFrame({
            "area_id": ar["area_id"],
            "season": int(s),
            "days_present": present.astype(int),
            "complete": present >= need,
            "days_snow": np.nansum(X, axis=0).astype(int),
            "longest_run_days": best_len.astype(int),
            "snow_on": [dd[k].date() if k >= 0 else None for k in first_on],
            "snow_off": [dd[k].date() if k >= 0 else None for k in off],
        })
        out.append(df)
    return pd.concat(out, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=2004)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ar = areas()
    log(f"ims: {len(ar)} northern ski areas")
    ar[["area_id"]].to_parquet(OUT / "areas.parquet")
    t = today()
    for y in range(args.from_year, t.year + 1):
        p = OUT / f"{y}.npz"
        prev = None
        if p.exists():
            prev = np.load(p, allow_pickle=False)
            if list(prev["area_id"]) != list(ar["area_id"]):
                prev = None  # area list changed: re-read the year
        if prev is not None and y < t.year and int(prev["complete"]):
            continue
        done = set(prev["names"]) if prev is not None else set()
        res = fetch_year(y, ar, done)
        names = list(prev["names"]) if prev is not None else []
        dates = list(prev["dates"]) if prev is not None else []
        mats = [prev["codes"]] if prev is not None else []
        for name, day, codes in res:
            names.append(name)
            dates.append(np.datetime64(day.date()))
            mats.append(codes[None, :])
        codes = np.concatenate(mats, axis=0) if mats else np.zeros((0, len(ar)), np.uint8)
        complete = int(y < t.year)
        np.savez_compressed(p, area_id=ar["area_id"].to_numpy(dtype=str), names=np.array(names, dtype=str),
                            dates=np.array(dates, dtype="datetime64[D]"), codes=codes, complete=complete)
        log(f"ims {y}: {len(names)} days ({len(res)} new)")
    # assemble
    all_dates, all_codes = [], []
    for y in range(args.from_year, t.year + 1):
        z = np.load(OUT / f"{y}.npz")
        all_dates.append(z["dates"])
        all_codes.append(z["codes"])
    dates = pd.DatetimeIndex(np.concatenate(all_dates))
    M = np.concatenate(all_codes, axis=0)
    order = np.argsort(dates.values, kind="stable")
    dates, M = dates[order], M[order]
    keep = ~dates.duplicated(keep="last")
    dates, M = dates[keep], M[keep]
    cur = int(season_of([t], "N")[0])
    sel = dates >= pd.Timestamp(cur, 8, 1)
    A = M[sel]
    ims_area = pd.DataFrame({
        "area_id": np.tile(ar["area_id"].to_numpy(), sel.sum()),
        "date": np.repeat(dates[sel].date, len(ar)),
        "code": A.reshape(-1),
    })
    ims_area["snow"] = pd.array(np.where(ims_area["code"] == 4, True, np.where(ims_area["code"] == 2, False, None)), dtype="boolean")
    ims_area = ims_area[["area_id", "date", "snow", "code"]]
    ims_area["code"] = ims_area["code"].astype("int8")
    write_table(ims_area, "ims_area")
    seas = build_seasons(dates, M, ar)
    write_table(seas, "ims_area_season")
    log(f"ims: through {dates.max().date()}, {len(dates)} days since {dates.min().date()}")


if __name__ == "__main__":
    main()
