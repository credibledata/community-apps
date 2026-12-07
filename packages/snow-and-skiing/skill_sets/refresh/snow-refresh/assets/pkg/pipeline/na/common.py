"""Paths, polite HTTP and DuckDB settings for the na (US and Canada) station builder."""
from __future__ import annotations

import datetime as dt
import os
import sys
import time
from pathlib import Path

import requests

PIPE = Path(__file__).resolve().parents[1]
PKG = PIPE.parent
DATA = PKG / "data-local"
RAW = DATA / "raw"
TABLES = Path(os.environ.get("SNOWLINE_TABLES", DATA / "tables"))  # tooling/refresh.sh builds into a staging copy
WORK = DATA / "work"
NAWORK = WORK / "na"
for p in (RAW, TABLES, NAWORK):
    p.mkdir(parents=True, exist_ok=True)
if str(PIPE) not in sys.path:
    sys.path.insert(0, str(PIPE))

TODAY = dt.date.fromisoformat(os.environ.get("SNOWLINE_TODAY", dt.date.today().isoformat()))
UA = "snowline-community-app/0.1 (open-data research pipeline; python-requests)"

_session = requests.Session()
_session.headers["User-Agent"] = UA


def get(url, params=None, timeout=120, retries=6, stream=False, headers=None, ok=(200,)):
    """GET with retries and exponential backoff. Returns the Response (raises after the last try)."""
    err = None
    for i in range(retries):
        try:
            r = _session.get(url, params=params, timeout=timeout, stream=stream, headers=headers)
            if r.status_code in ok:
                return r
            if r.status_code == 404:
                return r
            err = RuntimeError(f"HTTP {r.status_code} for {r.url}: {r.text[:200]}")
        except requests.RequestException as e:
            err = e
        time.sleep(min(60, 2 ** i + 0.5))
    raise err


def raw_dir(source: str) -> Path:
    p = RAW / source
    p.mkdir(parents=True, exist_ok=True)
    return p


def duck():
    import duckdb

    tmp = WORK / "duckdb_tmp_na"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit='3GB'; SET threads=3; SET temp_directory='{tmp}'; SET preserve_insertion_order=false; SET enable_progress_bar=false;")
    return con


def log(*a):
    print(dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)
