"""Shared helpers for the Polymarket builder: paths, a polite HTTP client, DuckDB settings."""
import json
import os
import random
import threading
import time
from pathlib import Path

import httpx

PKG = Path(__file__).resolve().parents[2]
RAW = PKG / "data-local" / "raw" / "polymarket"
WORK = PKG / "data-local" / "work" / "polymarket"
TABLES = PKG / "data-local" / "tables"
TMP = WORK / "tmp"
for p in (RAW, WORK, TABLES, TMP):
    p.mkdir(parents=True, exist_ok=True)

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
DATA = "https://data-api.polymarket.com"
UA = {"User-Agent": "pm-research-local/0.1", "Accept-Encoding": "gzip"}


class RateGate:
    """Simple shared limiter: at most `rate` calls per second across threads."""

    def __init__(self, rate):
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next = time.monotonic()

    def wait(self):
        with self.lock:
            now = time.monotonic()
            if self.next < now:
                self.next = now
            t = self.next
            self.next += self.interval
        d = t - time.monotonic()
        if d > 0:
            time.sleep(d)


_local = threading.local()


def client():
    c = getattr(_local, "c", None)
    if c is None:
        c = httpx.Client(timeout=httpx.Timeout(60, connect=20), headers=UA)
        _local.c = c
    return c


def get_json(url, params=None, gate=None, tries=8, ok_status=(200,)):
    """GET with backoff on 429, 5xx and network errors. Returns (status, json or None)."""
    delay = 1.0
    last = None
    for _ in range(tries):
        if gate:
            gate.wait()
        try:
            r = client().get(url, params=params)
            if r.status_code in ok_status:
                return r.status_code, r.json()
            if r.status_code == 429 or r.status_code >= 500:
                last = f"http {r.status_code}"
                print(time.strftime("%H:%M:%S"), "retry", url, last, flush=True)
                ra = r.headers.get("retry-after")
                time.sleep(float(ra) if ra and ra.isdigit() else delay + random.random())
                delay = min(delay * 2, 60)
                continue
            return r.status_code, None
        except (httpx.HTTPError, json.JSONDecodeError) as e:
            last = repr(e)
            print(time.strftime("%H:%M:%S"), "retry", url, last[:200], flush=True)
            time.sleep(delay + random.random())
            delay = min(delay * 2, 60)
    raise RuntimeError(f"gave up on {url}: {last}")


def duck(threads=3, mem="4GB"):
    import duckdb

    c = duckdb.connect(config={"memory_limit": mem, "threads": threads, "temp_directory": str(TMP)})
    c.execute("set enable_progress_bar=false")
    c.execute("set TimeZone='UTC'")
    return c


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)
