"""The load plan for one refresh run of an app: checks every file the run wrote and prints, in load order, what each
`load_database_table` call takes. The run's own row in `live.refresh_runs` is last: the app's model reads the newest
run named there, so a run that stopped before it is never shown.

    python3 -I load_plan.py OUT PUBLISHER_JSON > load_plan.json

OUT holds what `pipeline/refresh.sh OUT` wrote: one Parquet file per table and `manifest.json`:

    {"built_at": "2026-12-15T15:00:03", "data_through": "week 14",
     "tables": [{"table": "team_odds", "file": "team_odds.parquet", "key": ["team", "built_at"],
                 "min_rows": 32, "max_rows": 32}]}

Every table is written whole by every run. Each file must exist, hold between `min_rows` and `max_rows` rows, have
every key column present, never null and never repeated, with `built_at` the last key column and equal to the
manifest's on every row. `built_at` is the run's start in UTC and never in the future. A source that answered empty or
short fails here, so the app keeps the run it had. On any fault nothing is planned and the exit status is 1.

The plan names each table `live.<package>__<table>` in the `community` database (the package's hyphens as
underscores), with its key and each file's name, size, SHA-256 (hex) and MD5 (base64). Needs only the `duckdb`
command, which the agent computer has.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

DATABASE = "community"
SCHEMA = "live"
RUNS = "refresh_runs"  # one row per finished run of every app: package, built_at, data_through, tables, rows_added, note
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
MAX_NAME = 63
# A run writes each table whole, so a large one grows the database by its size every run.
MAX_ROWS_PER_RUN = 200_000


def digests(f: Path) -> tuple[str, str]:
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with open(f, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            sha.update(block)
            md5.update(block)
    return sha.hexdigest(), base64.b64encode(md5.digest()).decode()


def sql(query: str) -> list[dict]:
    done = subprocess.run(["duckdb", "-json", "-c", query], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr.strip() or "duckdb failed")
    return json.loads(done.stdout or "[]")


def lit(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def entry(table: str, key: list[str], rows: int, out: Path, f: Path) -> dict:
    sha, md5 = digests(f)
    return {"table": f"{SCHEMA}.{table}", "database": DATABASE, "key": key, "rows": rows, "dir": str(out),
            "files": [{"name": f.name, "size_bytes": f.stat().st_size, "sha256": sha, "content_md5": md5}]}


def plan(out: Path, publisher_json: Path, now: dt.datetime | None = None) -> tuple[dict | None, list[str]]:
    faults: list[str] = []
    try:
        package = json.loads(publisher_json.read_text())["name"]
        man = json.loads((out / "manifest.json").read_text())
    except (OSError, ValueError, KeyError) as e:
        return None, [f"no package name or manifest to read: {e}"]
    prefix = package.replace("-", "_")
    stamp = str(man.get("built_at") or "")
    try:
        at = dt.datetime.fromisoformat(stamp)
        if at.tzinfo is not None:
            raise ValueError("write it in UTC with no offset")
        if at > (now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)) + dt.timedelta(minutes=5):
            raise ValueError("it is in the future, and every run before then would be hidden behind it")
    except ValueError as e:
        return None, [f"built_at {stamp!r} is not this run's start in UTC: {e}"]
    tables = man.get("tables") or []
    if not tables:
        faults.append("the manifest names no table")
    loads, total = [], 0
    for t in tables:
        name, key, f = str(t.get("table", "")), list(t.get("key") or []), out / str(t.get("file", ""))
        if not NAME.match(name) or len(f"{prefix}__{name}") > MAX_NAME:
            faults.append(f"{name!r}: a table is lowercase letters, digits and underscores, and {prefix}__<table> at most {MAX_NAME}")
            continue
        if name == RUNS or not key or key[-1] != "built_at" or len(key) < 2 or not all(NAME.match(k) for k in key):
            faults.append(f"{name}: its key is the columns that name one row, then built_at, each a plain column name")
            continue
        lo, hi = t.get("min_rows"), t.get("max_rows")
        if not isinstance(lo, int) or not isinstance(hi, int) or lo < 1 or hi < lo:
            faults.append(f"{name}: min_rows and max_rows say how many rows a good run writes (at least 1)")
            continue
        if hi > MAX_ROWS_PER_RUN:
            faults.append(f"{name}: up to {hi} rows a run is too many to write whole every run (at most {MAX_ROWS_PER_RUN})")
            continue
        if not f.is_file():
            faults.append(f"{name}: {f} is missing")
            continue
        try:
            cols = {c["column_name"] for c in sql(f"describe select * from read_parquet({lit(str(f))})")}
            missing = [k for k in key if k not in cols]
            if missing:
                faults.append(f"{name}: no key column {missing}")
                continue
            ks = ", ".join(f'"{k}"' for k in key)
            nulls = " or ".join(f'"{k}" is null' for k in key)
            [r] = sql(f"select count(*) as n, count(*) filter (where {nulls}) as nulls, "
                      f"count(*) - count(distinct ({ks})) as repeats, "
                      f"count(*) filter (where cast(built_at as timestamp) is distinct from timestamp {lit(stamp)}) as off "
                      f"from read_parquet({lit(str(f))})")
        except (RuntimeError, ValueError) as e:
            faults.append(f"{name}: {f.name} could not be read: {e}")
            continue
        if not lo <= r["n"] <= hi:
            faults.append(f"{name}: {r['n']} rows, and a good run writes {lo} to {hi}: a source may have answered empty or short")
        if r["nulls"] or r["repeats"]:
            faults.append(f"{name}: its key {key} is null on {r['nulls']} rows and repeated on {r['repeats']}")
        if r["off"]:
            faults.append(f"{name}: built_at is not this run's {stamp} on {r['off']} rows")
        loads.append(entry(f"{prefix}__{name}", key, r["n"], out, f))
        total += r["n"]
    if faults:
        return None, faults
    # The run's own row, loaded last: the model shows a run only once this row is stored.
    runs = out / f"{RUNS}.parquet"
    runs.unlink(missing_ok=True)
    try:
        sql(f"copy (select {lit(package)}::varchar as package, timestamp {lit(stamp)} as built_at, "
            f"{lit(str(man.get('data_through') or ''))}::varchar as data_through, "
            f"{lit(', '.join(str(t['table']) for t in tables))}::varchar as tables, {total}::bigint as rows_added, "
            f"null::varchar as note) to {lit(str(runs))} (format parquet)")
    except RuntimeError as e:
        return None, [f"the run's own row could not be written: {e}"]
    loads.append(entry(RUNS, ["package", "built_at"], 1, out, runs))
    return {"package": package, "built_at": stamp, "data_through": man.get("data_through"), "loads": loads}, []


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    result, faults = plan(Path(argv[0]), Path(argv[1]))
    if faults:
        print("\n".join(f"refused: {x}" for x in faults), file=sys.stderr)
        print("nothing is planned: load nothing", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=1)
    print()
    for p in result["loads"]:
        print(f"{p['table']:48} {p['rows']:>8} rows  key {', '.join(p['key'])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
