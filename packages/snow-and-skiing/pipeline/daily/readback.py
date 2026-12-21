"""Read the published tables back through a Publisher: the named daily_* queries at the end of index.malloy.

SNOWLINE_PUBLISHER is the Publisher API's base URL and SNOWLINE_ENVIRONMENT the environment the package is published
in (defaults: Credible's API at $CREDIBLE_DATA_URL, which the agent computer sets, and community-apps). A query
carries $CREDIBLE_TOKEN as its bearer token when it is set. The agent computer's own Publisher serves no published
package to a job, so the read-back never goes there. A query that returns the row limit stops the run, since its
rows may be cut short; query_parts asks for PART_DAYS days of season at a time (PART_FROM, PART_TO) and halves a part
that still reaches the limit. A Publisher short of memory refuses a query with 503 until its memory falls again:
query waits and asks again, MEMORY_WAITS long at most.
"""
from __future__ import annotations

import json
import os
import time

import pandas as pd
import requests

BASE = (os.environ.get("SNOWLINE_PUBLISHER") or os.environ.get("CREDIBLE_DATA_URL") or "").rstrip("/")
ENV = os.environ.get("SNOWLINE_ENVIRONMENT", "community-apps")
# the agent computer's proxy puts the real token in place of $CREDIBLE_TOKEN, and only in this header
HEADERS = {"Authorization": f"Bearer {os.environ['CREDIBLE_TOKEN']}"} if os.environ.get("CREDIBLE_TOKEN") else {}
PACKAGE = "snow-and-skiing"
ROW_LIMIT = 100_000
PART_DAYS = 25  # about 45,000 rows of this season's curves: a 100,000-row answer costs the Publisher the most memory
MEMORY_WAITS = (10, 20, 30, 60, 60)  # seconds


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
        return pd.Timestamp(c["date_value"][:10]).date()
    if k == "timestamp_cell":
        return pd.Timestamp(c["timestamp_value"][:19])
    raise ValueError(f"unexpected cell {k}")


class AtLimit(RuntimeError):
    pass


def query(name: str, givens: dict | None = None) -> pd.DataFrame:
    """Rows of one named query as a DataFrame, typed from the result schema."""
    if not BASE:
        raise RuntimeError("no Publisher to read back from: $CREDIBLE_DATA_URL is not set here, and SNOWLINE_PUBLISHER names none")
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
    cols = {f["name"]: [_cell(rec["record_value"][i]) for rec in rows] for i, f in enumerate(fields)}
    df = pd.DataFrame(cols)
    for f in fields:
        t, n = f["type"], f["name"]
        if t["kind"] == "number_type":
            # an INTEGER column stays 32-bit, so a file written from it has the stored table's type
            sub = t.get("subtype")
            df[n] = pd.array(df[n], dtype="Int32" if sub == "integer" else "Int64") if sub in ("integer", "bigint") else df[n].astype("float64")
        elif t["kind"] == "boolean_type":
            df[n] = pd.array(df[n], dtype="boolean")
        elif t["kind"] == "date_type":
            df[n] = df[n].astype("object")
    return df


def _part(name: str, givens: dict, lo: int, hi: int) -> pd.DataFrame:
    """Days lo to hi: the whole range when it answers under the row limit, else each half the same way."""
    try:
        return query(name, {**givens, "PART_FROM": lo, "PART_TO": hi})
    except AtLimit:
        if lo == hi:
            raise
        mid = (lo + hi) // 2
        parts = [_part(name, givens, lo, mid), _part(name, givens, mid + 1, hi)]
        return pd.concat([p for p in parts if len(p)] or parts[:1], ignore_index=True)


def query_parts(name: str, givens: dict, lo: int = 0, hi: int = 400) -> pd.DataFrame:
    """Rows of a named query that takes PART_FROM and PART_TO (days of season), over lo to hi, PART_DAYS at a time."""
    parts = [_part(name, givens, a, min(a + PART_DAYS - 1, hi)) for a in range(lo, hi + 1, PART_DAYS)]
    return pd.concat([p for p in parts if len(p)] or parts[:1], ignore_index=True)
