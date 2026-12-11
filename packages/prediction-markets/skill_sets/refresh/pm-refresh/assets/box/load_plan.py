"""The load plan for one daily run: checks every file of rows to add that the manifest names and writes, in load
order, what each `load_database_table` call takes. Every load is a merge that only adds rows: a versioned table's rows
carry this run's built_at, newer than every stored one, so no stored row shares its key; pm_scored's rows are markets
settled after the newest stored settlement, so no stored row shares its key either. A table with nothing to add is not
loaded. pm_scored loads first, so the track records already count the newly settled markets when the day's prices
land, and pm_meta loads last: the app dates itself from it, so the pages never show a day whose other tables have not
landed.

  python -I load_plan.py OUT DAY > load_plan.json

OUT is the daily job's output (pipeline/daily/run.py OUT) and DAY the day it was run for. Each file must exist, hold
the rows the manifest says, have every key column present, never null and never repeated, and built_at equal to the
run's on every row and newer than the stored one; a versioned table's removed is never null. A versioned table may
not come back empty while rows are stored, and may not remove more than half of the stored keys in its daily part, nor
more than half of one venue's, unless that is MIN_REMOVED or fewer: a source that answered empty looks like that,
while a day on which several questions settle removes far less. Otherwise nothing is planned and the exit status is 1. The plan names each table as prediction_markets.<name> in the `community` database, with its key and each
file's name, size, SHA-256 (hex) and MD5 (base64).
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
SCHEMA = "prediction_markets"
FIRST = "pm_scored"  # the track records count the new markets before the day's prices land
LAST = "pm_meta"  # dates the app (the newest data_through_ts is the app's today)
MAX_REMOVED = 0.5  # of a table's, or one venue's, stored keys in the daily part: more looks like a source gone empty
MIN_REMOVED = 25  # removals allowed whatever the share (a few questions closing on one day)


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
    plan, skipped = [], []
    for t in sorted(man["tables"], key=lambda t: (t["table"] != FIRST, t["table"] == LAST, t["table"])):
        if not t["append"]:
            by_venue = t.get("removed_by_venue", {})
            stored = sum(n for _, n in by_venue.values())
            if stored and t["new"] + t["changed"] + t["unchanged"] == 0:
                faults.append(f"{t['table']}: the build is empty and {stored} keys are stored: a source answered empty")
            for v, (gone, n) in [("the table", (t["removed"], stored))] + \
                    [(f"venue {v}", x) for v, x in by_venue.items() if len(by_venue) > 1]:
                if gone > max(MIN_REMOVED, MAX_REMOVED * n):
                    faults.append(f"{t['table']}: {gone} of {n} stored keys of {v} would be removed, more than half: "
                                  "a source may have answered empty; a person's full rebuild can remove them")
        if t["rows"] == 0:
            skipped.append(t["table"])
            continue
        f = out / t["file"]
        if not f.is_file():
            faults.append(f"{t['table']}: {f} is missing")
            continue
        tab = pq.read_table(f)
        missing = [k for k in t["key"] if k not in tab.column_names]
        if tab.num_rows != t["rows"]:
            faults.append(f"{t['table']}: {tab.num_rows} rows in the file, {t['rows']} in the manifest")
        if missing:
            faults.append(f"{t['table']}: no key column {missing}")
        else:
            keys = tab.select(t["key"])
            nulls = any(keys[c].null_count for c in t["key"])
            distinct = len(set(zip(*(keys[c].to_pylist() for c in t["key"]))))
            if nulls or distinct != tab.num_rows:
                faults.append(f"{t['table']}: a key {t['key']} is null or repeated")
        if "built_at" not in tab.column_names or \
                set(pc.unique(tab["built_at"]).to_pylist()) != {dt.datetime.fromisoformat(stamp)}:
            faults.append(f"{t['table']}: a row's built_at is not this run's {stamp}")
        if not t["append"] and ("removed" not in tab.column_names or tab["removed"].null_count):
            faults.append(f"{t['table']}: removed is missing or null")
        sha, md5 = digests(f)
        plan.append({"table": f"{SCHEMA}.{t['table']}", "database": DATABASE, "key": t["key"], "rows": t["rows"],
                     "dir": str(out), "files": [{"name": f.name, "size_bytes": f.stat().st_size, "sha256": sha, "content_md5": md5}]})
    if faults:
        print("\n".join(f"refused: {x}" for x in faults), file=sys.stderr)
        print("nothing is planned: load nothing", file=sys.stderr)
        return 1
    json.dump({"day": day, "built_at": stamp, "loads": plan, "nothing_to_add": skipped,
               "steps_failed": man.get("steps_failed", [])}, sys.stdout, indent=1)
    print()
    for p in plan:
        print(f"{p['table']:36} {p['rows']:>8} rows to add  key {', '.join(p['key'])}", file=sys.stderr)
    if skipped:
        print(f"nothing to add: {', '.join(skipped)}", file=sys.stderr)
    if man.get("steps_failed"):
        print(f"not in this run (failed or late; the next run tries again): {', '.join(man['steps_failed'])}",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
