"""Paths and helpers for the global builder. Downloads are untrusted data: read, never executed."""
from __future__ import annotations

import math
import os
import sys
import threading
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

PKG = Path(__file__).resolve().parents[2]
RAW = PKG / "data-local" / "raw"
TABLES = Path(os.environ.get("SNOWLINE_TABLES", PKG / "data-local" / "tables"))  # tooling/refresh.sh builds into a staging copy
WORK = PKG / "data-local" / "work" / "global"
for _p in (RAW, TABLES, WORK):
    _p.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(PKG / "pipeline"))  # for `shared.seasons`

UA = "snowline-community-app/0.1 (data pipeline; polite, cached)"
TODAY = os.environ.get("SNOWLINE_TODAY")  # optional override, ISO date
# the daily refresh (pipeline/daily) fetches this season only, from this day: no history, nothing cached
SEASON_FROM = os.environ.get("SNOWLINE_SEASON_FROM")


def today():
    import pandas as pd

    return pd.Timestamp(TODAY) if TODAY else pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


def duck():
    """A DuckDB connection inside the machine budget: 3 GB, 3 threads, temp dir in data-local/work."""
    import duckdb

    con = duckdb.connect()
    tmp = WORK / "duckdb_tmp"
    tmp.mkdir(exist_ok=True)
    con.execute(f"SET memory_limit='3GB'; SET threads=3; SET temp_directory='{tmp}'")
    return con


def round_half_away(x):
    """Same rounding as DuckDB round() and the ski builder, so every builder gets the same cell."""
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def era5_cell(lat, lon):
    return f"{round_half_away(lat * 10)}_{round_half_away(lon * 10)}"


_session = None


def http():
    global _session
    if _session is None:
        import requests

        _session = requests.Session()
        _session.headers["User-Agent"] = UA
    return _session


def fetch(url, dest: Path | None = None, *, tries=5, timeout=120, min_interval=0.0, params=None, ok404=False):
    """GET with retries and backoff. Writes to dest when given (atomic), else returns bytes."""
    last = None
    for k in range(tries):
        try:
            if min_interval:
                _pace(url, min_interval)
            r = http().get(url, timeout=timeout, params=params)
            if r.status_code == 404 and ok404:
                return None
            if r.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            data = r.content
            if dest is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".part")
                tmp.write_bytes(data)
                os.replace(tmp, dest)
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(min(60, 2 ** k * 2))
    raise RuntimeError(f"fetch failed after {tries} tries: {url}: {last}")


_pace_lock = threading.Lock()
_pace_last: dict[str, float] = {}


def _pace(url, interval):
    host = url.split("/")[2]
    with _pace_lock:
        wait = _pace_last.get(host, 0) + interval - time.time()
        if wait > 0:
            time.sleep(wait)
        _pace_last[host] = time.time()


def write_table(df, name, *, sub: str | None = None, partition_cols=None):
    """Atomic write of tables/<name>.parquet or tables/<name>/<sub>.parquet."""
    if sub:
        out = TABLES / name / f"{sub}.parquet"
    else:
        out = TABLES / f"{name}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name("." + out.name + ".tmp")
    table = df if isinstance(df, pa.Table) else pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, tmp, compression="zstd")
    os.replace(tmp, out)
    print(f"wrote {out.relative_to(TABLES)}: {table.num_rows:,} rows, {out.stat().st_size/1e6:.1f} MB", flush=True)
    return out


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)
