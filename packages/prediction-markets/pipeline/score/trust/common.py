"""Shared pieces for the score-trust builder: paths, DuckDB settings, small statistics helpers.

Reads only local tables under data-local/tables and the venue builders' work files. Writes Parquet to
data-local/tables (the tables this builder owns) and scratch to data-local/work/score-trust.
"""
from __future__ import annotations

import math
from pathlib import Path

import duckdb

PKG = Path(__file__).resolve().parents[3]
TABLES = PKG / "data-local" / "tables"
WORK = PKG / "data-local" / "work" / "score-trust"
TMP = WORK / "tmp"
KWORK = PKG / "data-local" / "work" / "kalshi"
for p in (WORK, TMP):
    p.mkdir(parents=True, exist_ok=True)

HORIZONS = {"h180": 180, "h90": 90, "h30": 30, "h7": 7, "h1": 1}
SCORE_HORIZONS = ["h180", "h90", "h30", "h7", "h1", "open_plus_7"]


def duck(memory: str = "4GB", threads: int = 3) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(config={"memory_limit": memory, "threads": threads, "temp_directory": str(TMP),
                                 "preserve_insertion_order": False})
    con.execute("set enable_progress_bar=false")
    con.execute("set TimeZone='UTC'")
    return con


def t(name: str) -> str:
    """read_parquet expression for a table that is a file or a folder of files"""
    f = TABLES / f"{name}.parquet"
    if f.exists():
        return f"read_parquet('{f}')"
    return f"read_parquet('{TABLES / name}/*.parquet')"


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float | None, float | None]:
    if not n:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(max(p * (1 - p) / n + z * z / (4 * n * n), 0)) / d
    return max(0.0, c - h), min(1.0, c + h)


def write(con: duckdb.DuckDBPyConnection, sql: str, name: str, key: list[str]) -> int:
    out = TABLES / f"{name}.parquet"
    tmp = WORK / f"{name}.tmp.parquet"
    con.execute(f"copy ({sql}) to '{tmp}' (format parquet, compression zstd)")
    n, nk, nullk = con.execute(
        f"select count(*), count(distinct ({', '.join(key)})), count(*) filter (where {' or '.join(k + ' is null' for k in key)}) "
        f"from '{tmp}'").fetchone()
    assert n == nk, f"{name}: duplicate keys {n} rows {nk} keys"
    if name not in ("pm_horizon_scored",):
        assert nullk == 0 or name in ALLOW_NULL_KEY, f"{name}: {nullk} null keys"
    tmp.replace(out)
    print(f"wrote {name}: {n} rows, {out.stat().st_size / 1e6:.2f} MB", flush=True)
    return n


ALLOW_NULL_KEY = {"pm_app_board", "pm_app_q_markets", "pm_app_q_path"}  # outcome_label is null for yes/no questions
