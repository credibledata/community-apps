"""Shared pieces for the Kalshi builder: paths, polite HTTP, DuckDB settings.

Everything here reads public, unauthenticated Kalshi data. Downloads are untrusted data:
they are parsed as JSON and never executed.
"""
from __future__ import annotations

import json
import os
import random
import threading
from concurrent.futures import ThreadPoolExecutor
import time
from pathlib import Path

import duckdb
import requests

PKG = Path(__file__).resolve().parents[2]
RAW = PKG / "data-local" / "raw" / "kalshi"
WORK = PKG / "data-local" / "work" / "kalshi"
TABLES = PKG / "data-local" / "tables"
TMP = WORK / "tmp"

API = "https://api.elections.kalshi.com/trade-api/v2"
ASSETS = "https://assets.kalshi.com/reporting"
EXCHANGE = "https://kalshi-public-docs.s3.amazonaws.com/exchange-data/v1"

for p in (RAW, WORK, TABLES, TMP):
    p.mkdir(parents=True, exist_ok=True)


def duck(memory: str = "4GB", threads: int = 3) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(config={
        "memory_limit": memory,
        "threads": threads,
        "temp_directory": str(TMP),
        "preserve_insertion_order": False,
    })
    con.execute("set enable_progress_bar=false")
    con.execute("set TimeZone='UTC'")
    return con


class TokenBucket:
    """Kalshi charges about 10 tokens a list call and 50 a candlestick call, refilling near
    200 tokens a second for anonymous callers. We refill slower than that to stay polite."""

    def __init__(self, rate: float = 150.0, capacity: float = 300.0):
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        self.t = time.monotonic()
        self.lock = threading.Lock()

    def take(self, cost: float) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.capacity, self.tokens + (now - self.t) * self.rate)
                self.t = now
                if self.tokens >= cost:
                    self.tokens -= cost
                    return
                wait = (cost - self.tokens) / self.rate
            time.sleep(wait)


BUCKET = TokenBucket(rate=float(os.environ.get("KALSHI_TOKENS_PER_S", "150")))
_local = threading.local()


def session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = "local-research-client/1.0"
        _local.s = s
    return s


class HttpError(Exception):
    def __init__(self, status: int, url: str, body: str = ""):
        super().__init__(f"HTTP {status} for {url}: {body[:200]}")
        self.status = status


def get_json(path: str, params: dict | None = None, cost: float = 10, tries: int = 8,
             base: str = API, timeout: float = 60):
    url = path if path.startswith("http") else base + path
    for i in range(tries):
        BUCKET.take(cost)
        try:
            r = session().get(url, params=params, timeout=timeout)
        except requests.RequestException:
            time.sleep(min(60, 2 ** i + random.random()))
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code == 429 or r.status_code >= 500:
            ra = r.headers.get("retry-after") or r.headers.get("x-ratelimit-reset")
            try:
                wait = float(ra) + 0.2 + random.random() * 0.5
            except (TypeError, ValueError):
                wait = min(60, 2 ** i + random.random())
            time.sleep(wait)
            continue
        raise HttpError(r.status_code, r.url, r.text)
    raise HttpError(-1, url, "retries exhausted")


def download(url: str, dest: Path, tries: int = 6) -> int:
    """Stream a file to disk. Returns the HTTP status (200 or 404)."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    for i in range(tries):
        try:
            with session().get(url, stream=True, timeout=120) as r:
                if r.status_code == 404 or r.status_code == 403:
                    return r.status_code
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(min(60, 2 ** i + random.random()))
                    continue
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                exp = r.headers.get("content-length")
                if exp and tmp.stat().st_size != int(exp):
                    raise IOError("short read")
            os.replace(tmp, dest)
            return 200
        except (requests.RequestException, IOError):
            time.sleep(min(60, 2 ** i + random.random()))
    raise HttpError(-1, url, "download failed")


def download_parts(url: str, dest: Path, parts: int = 2, min_size: int = 200_000_000, tries: int = 6) -> int:
    """Like download(), but a large file comes down as `parts` byte ranges in parallel."""
    h = session().head(url, timeout=60)
    if h.status_code in (403, 404):
        return h.status_code
    size = int(h.headers.get("content-length") or 0)
    if size < min_size or h.headers.get("accept-ranges") != "bytes":
        return download(url, dest, tries)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with open(tmp, "wb") as f:
        f.truncate(size)
    bounds = [(k * size // parts, (k + 1) * size // parts - 1) for k in range(parts)]

    def one(b):
        lo, hi = b
        for i in range(tries):
            try:
                s = requests.Session()
                with s.get(url, headers={"Range": f"bytes={lo}-{hi}"}, stream=True, timeout=120) as r:
                    if r.status_code != 206:
                        raise IOError(f"range status {r.status_code}")
                    pos = lo
                    with open(tmp, "r+b") as f:
                        f.seek(lo)
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                            pos += len(chunk)
                if pos != hi + 1:
                    raise IOError("short range")
                return
            except (requests.RequestException, IOError):
                time.sleep(min(60, 2 ** i + random.random()))
        raise HttpError(-1, url, "range download failed")

    with ThreadPoolExecutor(parts) as ex:
        list(ex.map(one, bounds))
    os.replace(tmp, dest)
    return 200


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj))
    os.replace(tmp, path)
