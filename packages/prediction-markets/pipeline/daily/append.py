"""The daily refresh's appends: each daily table as built for the day (OUT/built, written by the steps) against what is
stored (read back by run.py into data-local/work/daily/stored), written as only the rows that must be added. A stored
row is never changed.

  append.py OUT

A versioned table (tooling/tables.txt: a key, no "append") gets, stamped with this run's built_at (newer than every
stored one, so its key plus built_at is one no stored row has): a built row whose key has no stored version, or whose
newest stored version is removed, or differs from it in any column (removed false); and, for each stored key in the
table's daily part that the build no longer has, a row with that key, every other column null and removed true. An
unchanged row is not written, so a rerun with nothing new adds nothing. The daily part of a table is every row, except
where DAILY_PART narrows it: pm_app_volume_month's is Kalshi's rows for the month of the day before the run's day (the
last complete day), the only ones the refresh builds; the question pages' price paths and news counts are history, so
none of their stored days is ever removed; and a question page's markets are removed only for a question and venue the
build still lists. The refresh fetches open listings only, so a listing that closed keeps its last stored rows, and its
question page its history, until a person's full rebuild. Numbers count as equal within 1e-9 of their size; timestamps
compare as UTC times.

pm_scored ("append") gets every built row, stamped with built_at: the step builds only markets settled after the newest
stored settlement, so each row's key (venue, market_id, horizon) is new, and a load that finds it stored replaces a
row, which the load plan's caller treats as a stop. Its columns must be the stored table's (read back as one row), and
are written in the stored order, as every table's are.

Writes OUT/<table>.parquet for each table with rows to add (the built table's columns, then built_at, then removed for
a versioned table) and OUT/manifest.json: the day, built_at, the newest stored built_at, and per table its load key,
file, rows and how many rows were new, changed, removed and unchanged, and per venue (where the key has one) the
removed keys against the stored keys in the daily part (removed_by_venue), for the load plan's guard. PM_BUILT_AT is this run's stamp (run.py sets it).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

PKG = Path(__file__).resolve().parents[2]
DAILY = PKG / "data-local" / "work" / "daily"
STORED = DAILY / "stored"
REL_TOL = 1e-9
# table: the SQL over a stored row (s) that puts it in the daily part, the rows a build can mark removed (else every row)
DAILY_PART = {
    "pm_app_q_path": "false",
    "pm_app_q_news": "false",
    "pm_app_q_markets": "(s.question_id, s.venue) in (select (question_id, venue) from built)",
}


def tables_txt() -> dict[str, tuple[list[str], bool]]:
    """table: (key, append) for every keyed table in tooling/tables.txt (the job copies it with the pipeline)."""
    out = {}
    for line in (PKG / "tooling" / "tables.txt").read_text().splitlines():
        p = line.split()
        if p and not p[0].startswith("#") and len(p) >= 2:
            out[p[0]] = (p[1].split(","), len(p) > 2 and p[2] == "append")
    return out


def stored_built_at() -> datetime | None:
    """The newest built_at among the stored versions run.py read back."""
    con = duckdb.connect()
    con.execute("set TimeZone='UTC'")
    stamps = [con.execute(f"select max(built_at)::TIMESTAMP from '{f}'").fetchall()[0][0] for f in STORED.glob("*.parquet")]
    stamps = [s for s in stamps if s is not None]
    return max(stamps) if stamps else None


def _cmp(col: str, t: pa.DataType) -> str:
    """SQL that is true when b.col and s.col differ."""
    c = f'"{col}"'
    if pa.types.is_floating(t) or pa.types.is_integer(t) or pa.types.is_decimal(t):
        return (f"(b.{c} is null) <> (s.{c} is null) or abs(b.{c}::DOUBLE - s.{c}::DOUBLE) > "
                f"{REL_TOL} * greatest(1, abs(b.{c}::DOUBLE))")
    if pa.types.is_timestamp(t):
        return f"b.{c}::TIMESTAMP is distinct from s.{c}::TIMESTAMP"
    if pa.types.is_date(t):
        return f"b.{c}::DATE is distinct from s.{c}::DATE"
    if pa.types.is_boolean(t):
        return f"b.{c}::BOOLEAN is distinct from s.{c}::BOOLEAN"
    return f"b.{c}::VARCHAR is distinct from s.{c}::VARCHAR"


def in_stored_order(name: str, rows: pa.Table, stored: Path) -> pa.Table:
    """rows with the stored table's columns, in its order (read back as one row); a column on one side only stops."""
    scols = pq.read_schema(stored).names
    if sorted(scols) != sorted(rows.column_names):
        raise SystemExit(f"{name}: stored columns {sorted(set(scols) - set(rows.column_names))} are not built and built "
                         f"{sorted(set(rows.column_names) - set(scols))} are not stored; a changed table needs a "
                         "person's full rebuild")
    return rows.select(scols)


def versioned_rows(con, name: str, key: list[str], built: pa.Table, stored: Path, day: date, stamp: datetime):
    """The rows to add to one versioned table, and the counts (new, changed, removed, unchanged)."""
    con.register("built", built)
    con.execute(f"create or replace temp table st as select * from '{stored}'")
    scols = [r[0] for r in con.execute("describe st").fetchall()]
    lost = [c for c in scols if c not in built.column_names and c not in ("built_at", "removed")]
    if lost:
        raise SystemExit(f"{name}: stored column(s) {lost} are not built; a changed table needs a person's full rebuild")
    extra = [c for c in built.column_names if c not in scols]
    if extra:
        raise SystemExit(f"{name}: column(s) {extra} are built but not stored; a new column needs a person's full rebuild")
    on = " and ".join(f'b."{k}"::VARCHAR = s."{k}"::VARCHAR' for k in key)
    diff = " or ".join(f"({_cmp(f.name, f.type)})" for f in built.schema if f.name not in key) or "false"
    con.execute("create or replace temp table live as select * from st where not coalesce(removed, false)")
    part = DAILY_PART.get(name, "true")
    if name == "pm_app_volume_month":
        last = date.fromordinal(day.toordinal() - 1)
        part = f"s.venue = 'kalshi' and s.month::DATE = DATE '{last.replace(day=1)}'"
    cols = ", ".join(f'b."{c}"' for c in built.column_names)
    rows = con.execute(f"""
        select {cols}, s."{key[0]}" is null _pm_new, s."{key[0]}" is not null and ({diff}) _pm_changed
        from built b left join live s on {on}""").to_arrow_table()
    n_new = rows["_pm_new"].to_pylist().count(True)
    n_changed = rows["_pm_changed"].to_pylist().count(True)
    keep = rows.filter(pc.or_(rows["_pm_new"], rows["_pm_changed"])).drop(["_pm_new", "_pm_changed"])
    bkey = ", ".join(f'"{k}"::VARCHAR' for k in key)
    lost_keys = con.execute(f"""
        select {", ".join(f's."{k}"' for k in key)} from live s
        where ({part}) and ({", ".join(f's."{k}"::VARCHAR' for k in key)}) not in (select ({bkey}) from built)""").to_arrow_table()
    gone = pa.table({f.name: (lost_keys[f.name].cast(f.type) if f.name in key else pa.nulls(lost_keys.num_rows, f.type))
                     for f in built.schema})
    out = pa.concat_tables([keep.cast(built.schema), gone])
    out = out.append_column("built_at", pa.array([stamp] * out.num_rows, pa.timestamp("us")))
    out = out.append_column("removed", pa.array([False] * keep.num_rows + [True] * gone.num_rows, pa.bool_()))
    out = out.select(scols)  # the stored table's column order
    unchanged = built.num_rows - n_new - n_changed
    # per venue (where the key has one): the stored live keys in the daily part, and how many of them this run removes
    by = 's."venue"' if "venue" in key else "'all'"
    stored_in_part = dict(con.execute(f"select {by}, count(*) from live s where ({part}) group by 1").fetchall())
    lost = {}
    for v in (lost_keys["venue"].to_pylist() if "venue" in key else ["all"] * lost_keys.num_rows):
        lost[v] = lost.get(v, 0) + 1
    con.unregister("built")
    return out, {"new": n_new, "changed": n_changed, "removed": gone.num_rows, "unchanged": unchanged,
                 "removed_by_venue": {v: [lost.get(v, 0), n] for v, n in sorted(stored_in_part.items())}}


def main(out: Path) -> list[dict]:
    man = json.loads((out / "built" / "manifest.json").read_text())
    day = date.fromisoformat(man["day"])
    stamp = datetime.fromisoformat(os.environ["PM_BUILT_AT"])
    newest = stored_built_at()
    if newest is not None and stamp <= newest:
        raise SystemExit(f"this run's built_at {stamp} is not newer than the stored {newest}: nothing written")
    spec = tables_txt()
    con = duckdb.connect()
    con.execute("set TimeZone='UTC'")
    tables = []
    for t in man["tables"]:
        name = t["table"]
        key, append = spec[name]
        built = pq.read_table(out / "built" / t["file"])
        if append:
            con.register("built", built)
            n = con.execute(f"select count(*) - count(distinct ({', '.join(key)})) from built").fetchall()[0][0]
            con.unregister("built")
            if n:
                raise SystemExit(f"{name}: {n} rows repeat a key ({', '.join(key)})")
            rows = built.append_column("built_at", pa.array([stamp] * built.num_rows, pa.timestamp("us")))
            rows = in_stored_order(name, rows, STORED / f"{name}.parquet")
            counts = {"new": built.num_rows, "changed": 0, "removed": 0, "unchanged": 0}
            load_key = key
        else:
            rows, counts = versioned_rows(con, name, key, built, STORED / f"{name}.parquet", day, stamp)
            load_key = key + ["built_at"]
        f = None
        if rows.num_rows:
            f = f"{name}.parquet"
            pq.write_table(rows, out / f)
        tables.append({"table": name, "key": load_key, "append": append, "file": f, "rows": rows.num_rows, **counts})
    (out / "manifest.json").write_text(json.dumps({"day": man["day"], "built_at": str(stamp), "stored_built_at":
                                                   None if newest is None else str(newest), "tables": tables,
                                                   "steps_failed": man.get("steps_failed", [])}, indent=1))
    return tables


if __name__ == "__main__":
    for t in main(Path(sys.argv[1])):
        print(f"{t['table']:22} {t['rows']:>8} rows to add: {t['new']} new, {t['changed']} changed, {t['removed']} removed, "
              f"{t['unchanged']} unchanged")
