"""Shared helpers for the score-business builder: paths, DuckDB settings, and a checked table writer."""
from pathlib import Path

import duckdb

PKG = Path(__file__).resolve().parents[3]
TABLES = PKG / "data-local" / "tables"
WORK = PKG / "data-local" / "work" / "score-business"
TMP = WORK / "tmp"
for p in (WORK, TMP):
    p.mkdir(parents=True, exist_ok=True)

GROUP_SQL = """case
  when {c} = 'sports' then 'sports'
  when {c} = 'combos' then 'combos'
  when {c} in ('politics_us', 'elections_us', 'world') then 'politics'
  when {c} in ('economy', 'fed', 'markets_finance') then 'economy'
  when {c} = 'crypto' then 'crypto'
  else 'other' end"""


def group_sql(col="category"):
    return GROUP_SQL.format(c=col)


def t(name):
    """Path of a venue or open table: a file, or a directory of Parquet files."""
    f = TABLES / f"{name}.parquet"
    if f.exists():
        return f"'{f}'"
    d = TABLES / name
    if d.is_dir():
        return f"'{d}/*.parquet'"
    raise FileNotFoundError(name)


def connect():
    c = duckdb.connect()
    c.execute("set memory_limit='4GB'; set threads=3; set preserve_insertion_order=true")
    c.execute(f"set temp_directory='{TMP}'")
    c.execute("set TimeZone='UTC'")
    return c


# Types the contract allows. Any other type in a page table is an error.
ALLOWED = {"VARCHAR", "TIMESTAMP", "DATE", "DOUBLE", "BIGINT", "BOOLEAN"}


def write(c, sql, name, key, ceiling, expect_cols=None, page=True):
    """Materialise `sql` as table `name`, check key uniqueness, types, row ceiling and is_sample, then write Parquet."""
    c.execute(f"create or replace temp table _w as {sql}")
    n = c.execute("select count(*) from _w").fetchone()[0]
    cols = c.execute("describe _w").fetchall()
    names = [x[0] for x in cols]
    bad = [(x[0], x[1]) for x in cols if x[1] not in ALLOWED]
    assert not bad, f"{name}: types not allowed {bad}"
    if expect_cols:
        missing = [x for x in expect_cols if x not in names]
        assert not missing, f"{name}: missing columns {missing}"
    k = ", ".join(f'"{x}"' for x in key)
    dup = c.execute(f"select count(*) from (select {k} from _w group by all having count(*) > 1)").fetchone()[0]
    nul = c.execute(f"select count(*) from _w where " + " or ".join(f'"{x}" is null' for x in key)).fetchone()[0]
    assert dup == 0, f"{name}: {dup} duplicate keys"
    assert nul == 0, f"{name}: {nul} null keys"
    assert n <= ceiling, f"{name}: {n} rows over the ceiling {ceiling}"
    if page:
        assert "is_sample" in names, f"{name}: no is_sample"
        s = c.execute("select count(*) from _w where is_sample is distinct from false").fetchone()[0]
        assert s == 0, f"{name}: is_sample must be false"
    order = ", ".join(f'"{x}"' for x in key)
    out = TABLES / f"{name}.parquet"
    tmp = TABLES / f".{name}.tmp.parquet"
    c.execute(f"copy (select * from _w order by {order}) to '{tmp}' (format parquet, compression zstd)")
    tmp.replace(out)
    print(f"wrote {name}: {n} rows, {out.stat().st_size/1e6:.2f} MB; columns {', '.join(f'{a}:{b}' for a, b, *_ in cols)}")
    return n
