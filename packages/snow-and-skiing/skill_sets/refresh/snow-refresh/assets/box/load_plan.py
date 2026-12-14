"""The load plan for one daily run: checks every file of rows to add that the manifest names and writes, in load
order, what each `load_database_table` call takes. Every load is a merge that only adds rows: each row carries this
run's built_at, newer than every stored one, so no stored row shares its key. A table with nothing to add is not
loaded. area_now loads last: the app dates itself from its newest as_of (snow_meta), so the pages never show a day
whose other tables have not landed.

  python -I load_plan.py OUT DAY > load_plan.json

OUT is the daily job's output (pipeline/daily/run.py OUT) and DAY the day it was run for. Each file must exist, hold
the rows the manifest says, have every key column present, never null and never repeated, built_at equal to the
run's on every row and newer than the stored one, and removed never null; and no table may remove more than a
tenth of its stored keys, or 25 if that is more. Otherwise nothing is planned and the exit status is 1. The plan
names each table as snow_and_skiing.<name> in the `community` database, with its key (the table's key and built_at)
and each file's name, size, SHA-256 (hex) and MD5 (base64). It also names the sources the run held (run.py) with the
reason each gave, and the tables held whole, which keep their stored rows and are not loaded.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq

DATABASE = "community"
SCHEMA = "snow_and_skiing"
LAST = "area_now"  # dates the app (index.malloy snow_meta)
MAX_REMOVED = 0.1  # of a table's stored keys: a source that answers empty would otherwise remove its whole network
MIN_REMOVED = 25  # removals allowed whatever the table's size (a station or a few areas leaving)


def digests(f: Path) -> tuple[str, str]:
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with open(f, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            sha.update(block)
            md5.update(block)
    return sha.hexdigest(), base64.b64encode(md5.digest()).decode()


def main(out: Path, day: str) -> int:
    man = json.loads((out / "manifest.json").read_text())
    faults = []
    if man.get("day") != day:
        faults.append(f"the manifest is for {man.get('day')}, not {day}")
    names = [t["table"] for t in man["tables"]]
    if LAST not in names:
        faults.append(f"the manifest has no {LAST}, the table that dates the app")
    stamp, stored = man.get("built_at"), man.get("stored_built_at")
    if not stamp or (stored is not None and not dt.datetime.fromisoformat(stamp) > dt.datetime.fromisoformat(stored)):
        faults.append(f"this run's built_at {stamp} is not newer than the stored {stored}")
    plan, skipped, held_tables = [], [], []
    for t in sorted(man["tables"], key=lambda t: t["table"] == LAST):
        if t.get("held") and t["rows"] == 0 and not t.get("file"):
            held_tables.append(t["table"])
            continue
        stored_keys = t.get("changed", 0) + t.get("removed", 0) + t.get("unchanged", 0)
        if t.get("removed", 0) > max(MIN_REMOVED, MAX_REMOVED * stored_keys):
            faults.append(f"{t['table']}: {t['removed']} of {stored_keys} stored keys would be removed, more than a "
                          f"tenth: a source may have answered empty; a person's full refresh can remove them")
        if t["rows"] == 0:
            skipped.append(t["table"])
            continue
        f = out / t["file"]
        if not f.is_file():
            faults.append(f"{t['table']}: {f} is missing")
            continue
        tab = pq.read_table(f)
        df = tab.select([k for k in t["key"] if k in tab.column_names]).to_pandas()
        missing = [k for k in t["key"] if k not in tab.column_names]
        if tab.num_rows != t["rows"]:
            faults.append(f"{t['table']}: {tab.num_rows} rows in the file, {t['rows']} in the manifest")
        if missing:
            faults.append(f"{t['table']}: no key column {missing}")
        elif df.isna().any(axis=1).any() or df.duplicated().any():
            faults.append(f"{t['table']}: a key {t['key']} is null or repeated")
        if "built_at" not in tab.column_names or \
                set(pc.unique(tab["built_at"]).to_pylist()) != {dt.datetime.fromisoformat(stamp)}:
            faults.append(f"{t['table']}: a row's built_at is not this run's {stamp}")
        if "removed" not in tab.column_names or tab["removed"].null_count:
            faults.append(f"{t['table']}: removed is missing or null")
        sha, md5 = digests(f)
        plan.append({"table": f"{SCHEMA}.{t['table']}", "database": DATABASE, "key": t["key"], "rows": t["rows"],
                     "dir": str(out), "files": [{"name": f.name, "size_bytes": f.stat().st_size, "sha256": sha, "content_md5": md5}]})
    if faults:
        print("\n".join(f"refused: {x}" for x in faults), file=sys.stderr)
        print("nothing is planned: load nothing", file=sys.stderr)
        return 1
    held = man.get("held", {})
    json.dump({"day": day, "built_at": stamp, "loads": plan, "nothing_to_add": skipped, "held_sources": held,
               "held_tables": held_tables}, sys.stdout, indent=1)
    print()
    for p in plan:
        print(f"{p['table']:36} {p['rows']:>8} rows to add  key {', '.join(p['key'])}", file=sys.stderr)
    if skipped:
        print(f"nothing to add: {', '.join(skipped)}", file=sys.stderr)
    for group, why in sorted(held.items()):
        print(f"held source {group}: its stored rows stay as they were ({why})", file=sys.stderr)
    if held_tables:
        print(f"held whole, not loaded: {', '.join(held_tables)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
