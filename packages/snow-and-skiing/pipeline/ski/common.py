"""Shared paths and helpers for the ski-area builder. Downloads are untrusted data: read only."""
import math
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

PKG = Path(__file__).resolve().parents[2]
RAW = PKG / "data-local" / "raw"
OSM = RAW / "openskimap" / "latest"
TABLES = PKG / "data-local" / "tables"
WORK = PKG / "data-local" / "work" / "ski"
SKI = Path(__file__).resolve().parent
WORK.mkdir(parents=True, exist_ok=True)
TABLES.mkdir(parents=True, exist_ok=True)


def duck():
    """A DuckDB connection inside the machine budget: 3 GB, 3 threads, temp dir in data-local/work."""
    import duckdb

    con = duckdb.connect()
    con.execute("SET memory_limit='3GB'; SET threads=3;")
    tmp = WORK / "duckdb_tmp"
    tmp.mkdir(exist_ok=True)
    con.execute(f"SET temp_directory='{tmp}'")
    return con


def round_half_away(x):
    """Round half away from zero, like DuckDB round(), so every builder gets the same cell."""
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def era5_cell(lat, lon):
    if lat is None or lon is None or (isinstance(lat, float) and math.isnan(lat)):
        return None
    return f"{round_half_away(lat * 10)}_{round_half_away(lon * 10)}"


def write_parquet(df, name):
    """Atomic replace: write to a temp file in the same folder, then rename."""
    out = TABLES / f"{name}.parquet"
    tmp = TABLES / f".{name}.parquet.tmp"
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, tmp, compression="zstd")
    os.replace(tmp, out)
    print(f"wrote {out.name}: {len(df):,} rows, {out.stat().st_size/1e6:.1f} MB")
    return out
