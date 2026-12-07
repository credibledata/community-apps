"""Read the published tables back through a Publisher: the named daily_* queries at the end of index.malloy.

SNOWLINE_PUBLISHER is the Publisher's base URL and SNOWLINE_ENVIRONMENT its environment (defaults: the box's own
Publisher, http://127.0.0.1:4000, environment box). A query that returns the row limit, or an answer over the
Publisher's response size, stops the run, since its rows may be cut short; query_parts splits a query's range
(PART_FROM, PART_TO) until no part does.
"""
from __future__ import annotations

import json
import os

import pandas as pd
import requests

BASE = os.environ.get("SNOWLINE_PUBLISHER", "http://127.0.0.1:4000").rstrip("/")
ENV = os.environ.get("SNOWLINE_ENVIRONMENT", "box")
PACKAGE = "snow-and-skiing"
ROW_LIMIT = 100_000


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
    url = f"{BASE}/api/v0/environments/{ENV}/packages/{PACKAGE}/models/index.malloy/query"
    r = requests.post(url, json={"queryName": name, "givens": givens or {}}, timeout=900)
    if r.status_code == 413:  # the answer is over the Publisher's response size: as at the row limit, ask for less
        raise AtLimit(f"{name}: HTTP 413, the answer is too large; narrow the query")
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


def query_parts(name: str, givens: dict, lo: int = 0, hi: int = 400) -> pd.DataFrame:
    """Rows of a named query that takes PART_FROM and PART_TO (days of season), over lo to hi: the whole range when
    it answers under the row limit, else each half the same way."""
    try:
        return query(name, {**givens, "PART_FROM": lo, "PART_TO": hi})
    except AtLimit:
        if lo == hi:
            raise
        mid = (lo + hi) // 2
        parts = [query_parts(name, givens, lo, mid), query_parts(name, givens, mid + 1, hi)]
        return pd.concat([p for p in parts if len(p)] or parts[:1], ignore_index=True)
