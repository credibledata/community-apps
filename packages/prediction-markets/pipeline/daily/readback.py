"""Read the published tables back through a Publisher: the named daily_* queries at the end of index.malloy.

PM_PUBLISHER is the Publisher API's base URL and PM_ENVIRONMENT the environment the package is published in
(defaults: Credible's API at $CREDIBLE_DATA_URL, which the agent computer sets, and community-apps). A query carries
$CREDIBLE_TOKEN as its bearer token when it is set. The agent computer's own Publisher serves no published package
to a job, so the read-back never goes there. A query that returns the row limit stops the run, since its rows
may be cut short; query_days asks for a range of days at a time (DAY_FROM, DAY_TO) and halves a range that still
reaches the limit. A Publisher short of memory refuses a query with 503 until its memory falls again: query waits and
asks again, MEMORY_WAITS long at most.
"""
from __future__ import annotations

import json
import os
import time
from datetime import date, datetime, timedelta

import pyarrow as pa
import requests

BASE = (os.environ.get("PM_PUBLISHER") or os.environ.get("CREDIBLE_DATA_URL") or "").rstrip("/")
ENV = os.environ.get("PM_ENVIRONMENT", "community-apps")
# the agent computer's proxy puts the real token in place of $CREDIBLE_TOKEN, and only in this header
HEADERS = {"Authorization": f"Bearer {os.environ['CREDIBLE_TOKEN']}"} if os.environ.get("CREDIBLE_TOKEN") else {}
PACKAGE = "prediction-markets"
ROW_LIMIT = 100_000
MEMORY_WAITS = (10, 20, 30, 60, 60)  # seconds


class AtLimit(RuntimeError):
    pass


def _cell(c):
    k = c.get("kind")
    if k == "null_cell":
        return None
    if k == "string_cell":
        return c["string_value"]
    if k == "number_cell":
        return int(c["string_value"]) if "string_value" in c else c["number_value"]
    if k == "boolean_cell":
        return c["boolean_value"]
    if k == "date_cell":
        return date.fromisoformat(c["date_value"][:10])
    if k == "timestamp_cell":  # UTC, milliseconds kept so a stored time compares equal to the one built
        return datetime.fromisoformat(c["timestamp_value"].replace("Z", "")[:23])
    if k == "array_cell":
        return [_cell(x) for x in c.get("array_value", [])]
    raise ValueError(f"unexpected cell {k}")


def _type(t: dict) -> pa.DataType:
    k = t["kind"]
    if k == "number_type":
        return pa.int64() if t.get("subtype") in ("integer", "bigint") else pa.float64()
    if k == "boolean_type":
        return pa.bool_()
    if k == "date_type":
        return pa.date32()
    if k == "timestamp_type":
        return pa.timestamp("us")
    if k == "timestamptz_type":
        return pa.timestamp("us", tz="UTC")
    if k == "array_type":
        return pa.list_(_type(t["element_type"]))
    return pa.string()


def query(name: str, givens: dict | None = None) -> pa.Table:
    """Rows of one named query as an Arrow table, typed from the result schema."""
    if not BASE:
        raise RuntimeError("no Publisher to read back from: $CREDIBLE_DATA_URL is not set here, and PM_PUBLISHER names none")
    url = f"{BASE}/api/v0/environments/{ENV}/packages/{PACKAGE}/models/index.malloy/query"
    for wait in (*MEMORY_WAITS, None):
        r = requests.post(url, json={"queryName": name, "givens": givens or {}}, headers=HEADERS, timeout=900)
        if wait is None or r.status_code != 503 or "memory pressure" not in r.text:
            break
        print(f"{name} {givens or ''}: the Publisher is short of memory; asking again in {wait}s", flush=True)
        time.sleep(wait)
    if r.status_code != 200:
        raise RuntimeError(f"{name}: HTTP {r.status_code}: {r.text[:300]}")
    res = json.loads(r.json()["result"])
    fields = res["schema"]["fields"]
    rows = res["data"]["array_value"]
    if len(rows) >= ROW_LIMIT:
        raise AtLimit(f"{name}: {len(rows)} rows, at the limit; narrow the query")
    return pa.table({f["name"]: pa.array([_cell(rec["record_value"][i]) for rec in rows], _type(f["type"]))
                     for i, f in enumerate(fields)})


def query_days(name: str, lo: date, hi: date, step: int = 180) -> pa.Table:
    """Rows of a named query that takes DAY_FROM and DAY_TO (days, DAY_TO excluded), over lo to hi, step days at a
    time; a range that reaches the row limit is asked for again in halves."""
    def part(a: date, b: date) -> list[pa.Table]:
        try:
            return [query(name, {"DAY_FROM": a.isoformat(), "DAY_TO": b.isoformat()})]
        except AtLimit:
            if (b - a).days <= 1:
                raise
            mid = a + timedelta(days=(b - a).days // 2)
            return part(a, mid) + part(mid, b)
    parts = []
    a = lo
    while a < hi:
        b = min(a + timedelta(days=step), hi)
        parts += part(a, b)
        a = b
    return pa.concat_tables(parts)
