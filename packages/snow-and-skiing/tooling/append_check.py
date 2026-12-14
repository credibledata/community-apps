"""Checks of the daily refresh's appends to a store that keeps versions (each daily table a folder of Parquet files,
every row carrying built_at and removed).

  pipeline/.venv/bin/python -I tooling/append_check.py rows STORE OUT
  pipeline/.venv/bin/python -I tooling/append_check.py view FULL_TABLES DAY
  pipeline/.venv/bin/python -I tooling/append_check.py held OUT DRIVER

rows: append-only. For each file of rows to add in OUT (pipeline/daily/run.py OUT, its manifest.json): the columns
and their types are the stored table's, in any order (STORE/<table>/*.parquet), every row's key (the manifest's: the table's key
and built_at) is present, never null, never repeated and held by no stored row, and its built_at is newer than every
stored one. Prints each table's rows added and how many keys were already stored.

view: the model's reading. Run in a package tree whose data-local/tables is the store (its tables.local.malloy written
by tooling/gen_tables.sh): each daily table as the pages read it (<name>_t, through tooling/view_sql.mjs, so the
newest version of each key that is not removed) against FULL_TABLES, a full refresh for DAY. Rows outside the daily
part (area_curve's other seasons, the curves' past seasons) must be equal; inside it, the rows up to DAY, as
tooling/daily_check.py compares them (rows dated later depend on when each run fetched).

held: a held source changes nothing. For each source the manifest of OUT names as held (pipeline/daily/sources.py), no
file of rows to add holds a row, changed or removed, for a station, an area or a credit that source feeds (DRIVER: the
run's read-back daily_area_driver.parquet), and no table it feeds whole has a file. Prints what each held source kept.

Exit status 1 when any check fails.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
sys.path[:0] = [str(PKG / "pipeline"), str(PKG / "pipeline" / "daily"), str(HERE)]
import daily_check as D  # noqa: E402
import sources as SRC  # noqa: E402
from shared import seasons as S  # noqa: E402


def rows(store: Path, out: Path) -> int:
    man = json.loads((out / "manifest.json").read_text())
    con = duckdb.connect()
    faults = 0
    print(f"append-only check for {man['day']}, built_at {man['built_at']}: {out} against {store}")
    for t in man["tables"]:
        name, key = t["table"], t["key"]
        if not t["file"]:
            print(f"ok   {name}: nothing to add")
            continue
        f, s = out / t["file"], f"{store / name}/*.parquet"
        lines = []
        have = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{s}', union_by_name=true)").fetchall()
        new = con.execute(f"DESCRIBE SELECT * FROM '{f}'").fetchall()
        # a keyed load writes columns by name (Publisher's storage_table_load.ts), so their order may differ
        have, new = {c[0]: c[1] for c in have}, {c[0]: c[1] for c in new}
        if have != new:
            lines.append(f"columns differ from the stored table: stored only {sorted(set(have.items()) - set(new.items()))}, "
                         f"file only {sorted(set(new.items()) - set(have.items()))}")
        k = ", ".join(key)
        null, dup = con.execute(f"SELECT count(*) FILTER (WHERE {' OR '.join(f'{c} IS NULL' for c in key)}), "
                                f"count(*) - count(DISTINCT ({k})) FROM '{f}'").fetchone()
        stored = con.execute(f"SELECT count(*) FROM '{f}' a SEMI JOIN read_parquet('{s}', union_by_name=true) b USING ({k})").fetchone()[0]
        newer = con.execute(f"SELECT (SELECT min(built_at) FROM '{f}') > (SELECT max(built_at) FROM read_parquet('{s}', union_by_name=true))").fetchone()[0]
        n, gone = con.execute(f"SELECT count(*), count(*) FILTER (WHERE removed) FROM '{f}'").fetchone()
        if null or dup:
            lines.append(f"{null} rows with a null key and {dup} sharing a key")
        if stored:
            lines.append(f"{stored} rows have a key a stored row has")
        if not newer:
            lines.append("built_at is not newer than every stored row's")
        if n != t["rows"]:
            lines.append(f"{n} rows in the file, {t['rows']} in the manifest")
        print(f"{'FAIL' if lines else 'ok  '} {name}: {n} rows to add ({gone} removed keys), keys already stored: {stored}")
        for ln in lines:
            print("  " + ln)
        faults += bool(lines)
    print(f"{len(man['tables']) - faults} of {len(man['tables'])} tables append only")
    return 1 if faults else 0


def in_part(name: str, df: pd.DataFrame, full_dir: Path, day: pd.Timestamp) -> np.ndarray:
    """Rows in the part of a table the daily job builds: as pipeline/daily/append.py's daily_part."""
    cur = {h: int(S.season_of([day], h)[0]) for h in ("N", "S")}
    if name == "area_curve":
        h = pd.read_parquet(full_dir / "area_card.parquet", columns=["area_id", "hemisphere"]).set_index("area_id")["hemisphere"]
        return (df["season"] == np.where(df["area_id"].map(h) == "south", cur["S"], cur["N"])).to_numpy()
    if name == "station_curve":
        return (df["season"] == cur["N"]).to_numpy()
    if name == "hero_daily":
        return ((df["year"] - (df["dos"] >= S.md_dos(1, 1)).astype(int)) == cur["N"]).to_numpy()
    return np.ones(len(df), dtype=bool)


def view(full_dir: Path, day: pd.Timestamp) -> int:
    keyed = {ln.split()[0]: ln.split()[1].split(",") for ln in (HERE / "tables.txt").read_text().splitlines()
             if ln.strip() and not ln.startswith("#") and len(ln.split()) > 1}
    os.chdir(PKG)
    con = duckdb.connect()
    faults = 0
    print(f"the model's reading of the store in {PKG / 'data-local' / 'tables'} against {full_dir} for {day.date()}")
    for name, key in sorted(keyed.items()):
        sql = subprocess.run(["node", str(HERE / "view_sql.mjs"), name], check=True, capture_output=True, text=True, cwd=PKG).stdout
        v = con.execute(sql).df()  # the twin's paths are relative to the package folder (the working directory)
        full = pd.read_parquet(full_dir / f"{name}.parquet")
        vin, fin = in_part(name, v, full_dir, day), in_part(name, full, full_dir, day)
        out_lines = D.check(name, key, full[~fin].reset_index(drop=True), v[~vin].reset_index(drop=True))
        a = D.scope(name, full[fin], full_dir, day).reset_index(drop=True)
        b = D.scope(name, v[vin], full_dir, day).reset_index(drop=True)
        in_lines = D.check(name, key, a, b)
        dup = int(v.duplicated(key).sum())
        lines = ([f"  {dup} keys read more than once"] if dup else []) + \
            [f"  outside the daily part:{ln}" for ln in out_lines] + [f"  daily part:{ln}" for ln in in_lines]
        print(f"{'FAIL' if lines else 'PASS'} {name}: {len(v)} rows read ({int((~vin).sum())} outside the daily part, "
              f"{len(b)} compared in it)")
        if lines:
            print("\n".join(lines))
        faults += bool(lines)
    print(f"{len(keyed) - faults} of {len(keyed)} tables read as the full refresh")
    return 1 if faults else 0


def held(out: Path, driver_file: Path) -> int:
    man = json.loads((out / "manifest.json").read_text())
    hold = set(man.get("held", {}))
    driver = pd.read_parquet(driver_file, columns=["area_id", "snow_source", "station_source"])
    faults = 0
    print(f"held-source check for {man['day']}, built_at {man['built_at']}: held {sorted(hold) or 'none'}")
    whole = SRC.held_tables(hold)
    for t in man["tables"]:
        name = t["table"]
        if name in whole:
            ok = not t["file"] and t["rows"] == 0
            print(f"{'ok  ' if ok else 'FAIL'} {name}: held whole, {t.get('held', 0)} stored keys kept"
                  + ("" if ok else f", but {t['rows']} rows written"))
            faults += not ok
            continue
        if not t["file"]:
            print(f"ok   {name}: nothing to add, {t.get('held', 0)} held keys kept")
            continue
        df = pd.read_parquet(out / t["file"])
        bad = int(SRC.held_rows(name, df, hold, driver).sum())
        print(f"{'ok  ' if not bad else 'FAIL'} {name}: {t['rows']} rows to add, {bad} of them for a held source, "
              f"{t.get('held', 0)} held keys kept")
        faults += bad > 0
    return 1 if faults else 0


if __name__ == "__main__":
    if sys.argv[1] == "held":
        sys.exit(held(Path(sys.argv[2]), Path(sys.argv[3])))
    if sys.argv[1] == "rows":
        sys.exit(rows(Path(sys.argv[2]), Path(sys.argv[3])))
    if sys.argv[1] == "view":
        sys.exit(view(Path(sys.argv[2]), pd.Timestamp(sys.argv[3])))
    sys.exit(__doc__)
