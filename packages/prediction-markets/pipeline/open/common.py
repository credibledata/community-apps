"""Shared plumbing for the open-data builder: paths, a polite HTTP client, checkpoints, DuckDB."""
from __future__ import annotations

import json
import os
import random
import threading
import time
from pathlib import Path

import duckdb
import requests

PKG = Path(__file__).resolve().parents[2]
RAW = PKG / "data-local" / "raw" / "open"
WORK = PKG / "data-local" / "work" / "open"
TABLES = PKG / "data-local" / "tables"
DESIGN = PKG / "design"
for d in (RAW, WORK, TABLES, WORK / "tmp"):
    d.mkdir(parents=True, exist_ok=True)

UA = "pm-local-research/0.1 (private local analysis; no redistribution)"


class RateLimiter:
    """At most `per_minute` calls per rolling minute, shared across threads."""

    def __init__(self, per_minute: int, min_gap: float = 0.0):
        self.per_minute = per_minute
        self.min_gap = min_gap
        self.lock = threading.Lock()
        self.stamps: list[float] = []
        self.last = 0.0

    def wait(self) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                self.stamps = [t for t in self.stamps if now - t < 60]
                gap_ok = now - self.last >= self.min_gap
                if len(self.stamps) < self.per_minute and gap_ok:
                    self.stamps.append(now)
                    self.last = now
                    return
                sleep = max(0.05, self.min_gap - (now - self.last)) if not gap_ok else 0.2
            time.sleep(sleep)


_session_local = threading.local()


def session() -> requests.Session:
    s = getattr(_session_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = UA
        _session_local.s = s
    return s


def get(url: str, params=None, limiter: RateLimiter | None = None, tries: int = 8,
        timeout: float = 60, as_json: bool = True, headers=None, ok404: bool = False):
    """GET with backoff on 429 and 5xx. Returns parsed JSON (or text, or None on an allowed 404)."""
    delay = 2.0
    for attempt in range(tries):
        if limiter:
            limiter.wait()
        try:
            r = session().get(url, params=params, timeout=timeout, headers=headers)
        except (requests.ConnectionError, requests.Timeout) as e:
            err = str(e)
        else:
            if r.status_code == 200:
                if as_json:
                    return r.json()
                enc = r.encoding if r.encoding and r.encoding.lower() not in ("iso-8859-1", "latin-1") else "utf-8"
                return r.content.decode(enc, errors="replace")
            if r.status_code == 404 and ok404:
                return None
            if r.status_code not in (429, 500, 502, 503, 504, 520, 522, 524):
                raise RuntimeError(f"{r.status_code} for {r.url}: {r.text[:300]}")
            err = f"{r.status_code}"
            ra = r.headers.get("Retry-After")
            if ra and ra.isdigit():
                delay = max(delay, float(ra))
        time.sleep(delay + random.random())
        delay = min(delay * 2, 120)
    raise RuntimeError(f"gave up on {url} {params}: {err}")


def ckpt_load(name: str, default):
    p = WORK / f"{name}.ckpt.json"
    if p.exists():
        return json.loads(p.read_text())
    return default


def ckpt_save(name: str, value) -> None:
    p = WORK / f"{name}.ckpt.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(value))
    os.replace(tmp, p)


def db(path: str | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(path or ":memory:")
    con.execute("SET memory_limit='4GB'")
    con.execute("SET threads=3")
    con.execute(f"SET temp_directory='{WORK / 'tmp'}'")
    con.execute("SET preserve_insertion_order=false")
    con.execute("SET TimeZone='UTC'")
    return con


def write_table(con: duckdb.DuckDBPyConnection, sql: str, name: str, keys: list[str],
                order: list[str] | None = None) -> int:
    """Materialise `sql`, check key uniqueness, write data-local/tables/<name>.parquet ordered by keys."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE _w AS {sql}")
    n = con.execute("SELECT count(*) FROM _w").fetchone()[0]
    kcols = ", ".join(keys)
    dup = con.execute(f"SELECT count(*) FROM (SELECT {kcols} FROM _w GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
    if dup:
        raise ValueError(f"{name}: {dup} duplicate keys on ({kcols})")
    nullk = con.execute(f"SELECT count(*) FROM _w WHERE " + " OR ".join(f"{k} IS NULL" for k in keys)).fetchone()[0]
    if nullk:
        raise ValueError(f"{name}: {nullk} rows with a null key")
    out = TABLES / f"{name}.parquet"
    tmp = out.with_suffix(".parquet.tmp")
    ob = ", ".join(order or keys)
    con.execute(f"COPY (SELECT * FROM _w ORDER BY {ob}) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 200000)")
    os.replace(tmp, out)
    con.execute("DROP TABLE _w")
    print(f"wrote {name}: {n} rows, {out.stat().st_size/1e6:.1f} MB")
    return n
