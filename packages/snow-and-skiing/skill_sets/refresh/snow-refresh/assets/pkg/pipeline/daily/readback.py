"""Read the published tables back through a Publisher: the named daily_* queries at the end of index.malloy.

SNOWLINE_PUBLISHER is the Publisher's base URL and SNOWLINE_ENVIRONMENT its environment (defaults: the box's own
Publisher, http://127.0.0.1:4000, environment box). A query that returns the row limit stops the run, since its
rows may be cut short.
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


def query(name: str, givens: dict | None = None) -> pd.DataFrame:
    """Rows of one named query as a DataFrame, typed from the result schema."""
    url = f"{BASE}/api/v0/environments/{ENV}/packages/{PACKAGE}/models/index.malloy/query"
    r = requests.post(url, json={"queryName": name, "givens": givens or {}}, timeout=900)
    if r.status_code != 200:
        raise RuntimeError(f"{name}: HTTP {r.status_code}: {r.text[:300]}")
    res = json.loads(r.json()["result"])
    fields = res["schema"]["fields"]
    rows = res["data"]["array_value"]
    if len(rows) >= ROW_LIMIT:
        raise RuntimeError(f"{name}: {len(rows)} rows, at the limit; narrow the query")
    cols = {f["name"]: [_cell(rec["record_value"][i]) for rec in rows] for i, f in enumerate(fields)}
    df = pd.DataFrame(cols)
    for f in fields:
        t, n = f["type"], f["name"]
        if t["kind"] == "number_type":
            df[n] = pd.array(df[n], dtype="Int64") if t.get("subtype") in ("integer", "bigint") else df[n].astype("float64")
        elif t["kind"] == "boolean_type":
            df[n] = pd.array(df[n], dtype="boolean")
        elif t["kind"] == "date_type":
            df[n] = df[n].astype("object")
    return df
