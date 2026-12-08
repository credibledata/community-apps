"""The daily refresh's equality gate: its input tables against the full refresh's, for this season's rows, key by key
and column by column.

  pipeline/.venv/bin/python -I tooling/daily_check.py FULL_TABLES DAILY_OUT

FULL_TABLES is a full refresh's table folder for the same day (tooling/refresh.sh --no-write stages it in
data-local/work/refresh/tables); DAILY_OUT is the daily job's output (pipeline/daily/run.py OUT), whose built/
folder holds the day's inputs and a manifest naming the tables and keys. This season's rows: the daily readings of the
series the daily job read, from its first day to the manifest's day (rows dated later depend on when each run
fetched), series_now's rows of the series it computed, and every row of the other daily tables. Text, integers, booleans and dates must be equal; numbers stored as floating point may differ by at
most 1e-9 of their size (the same arithmetic gives the same bits; this only absorbs a type change). A null matches
only a null. Prints each table's verdict and, for a failing one, the rows only on one side and the mismatches per
column with examples; and the manifest's keys must be the keys tooling/tables.txt loads the tables by. Exit status 1
when any of these fails.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "pipeline"), str(Path(__file__).resolve().parent)]
from shared import seasons as S  # noqa: E402

REL_TOL = 1e-9
EXAMPLES = 3


def norm_key(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s):
        return pd.array(s, dtype="Int64").astype(str)
    return s.astype(str)


def comparable(s: pd.Series) -> pd.Series:
    """Dates and timestamps as ISO text, so a date read back from Parquet as datetime64 or as date compares."""
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.dt.strftime("%Y-%m-%d").where(s.notna(), None)
    if s.dtype == object:
        return s.map(lambda v: v.isoformat()[:10] if hasattr(v, "isoformat") else v)
    return s


SERIES = {"station_daily_recent": "station_id", "cell_daily_recent": "era5_cell", "ua_swe_area_daily_recent": "area_id",
          "ims_area": "area_id", "mtn_daily": "area_id", "series_now": "station_id"}


def read(path: Path) -> pd.DataFrame:
    """A table as one file, or a folder of files joined by column name."""
    import duckdb

    loc = f"{path}/*.parquet" if path.is_dir() else f"{path}.parquet"
    return duckdb.connect().execute(f"SELECT * FROM read_parquet('{loc}', union_by_name=true)").df()


def scope(name: str, df: pd.DataFrame, daily: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    """The rows the daily job builds: its series, and for a daily table its days up to DAY."""
    if name in SERIES:
        df = df[df[SERIES[name]].isin(set(daily[SERIES[name]]))]
    if "date" in df.columns and name in SERIES:
        d = pd.to_datetime(df["date"])
        df = df[(d >= pd.to_datetime(daily["date"]).min()) & (d <= day)]
    return df


def check(name, key, full, daily):
    lines = []
    fk = full.assign(_k=pd.Series(list(zip(*[norm_key(full[k]) for k in key])), index=full.index).map("|".join))
    dk = daily.assign(_k=pd.Series(list(zip(*[norm_key(daily[k]) for k in key])), index=daily.index).map("|".join))
    m = fk.merge(dk, on="_k", how="outer", suffixes=("__f", "__d"), indicator=True)
    only_f = m[m["_merge"] == "left_only"]["_k"].tolist()
    only_d = m[m["_merge"] == "right_only"]["_k"].tolist()
    if only_f:
        lines.append(f"  rows only in the full refresh: {len(only_f)} (e.g. {only_f[:EXAMPLES]})")
    if only_d:
        lines.append(f"  rows only in the daily job: {len(only_d)} (e.g. {only_d[:EXAMPLES]})")
    both = m[m["_merge"] == "both"]
    cols = [c for c in full.columns if c not in key]
    missing = [c for c in cols if c not in daily.columns] + [c for c in daily.columns if c not in full.columns and c not in key]
    if missing:
        lines.append(f"  columns on one side only: {missing}")
    for c in cols:
        if c not in daily.columns:
            continue
        a, b = both[f"{c}__f"], both[f"{c}__d"]
        if pd.api.types.is_float_dtype(a) or pd.api.types.is_float_dtype(b):
            x, y = pd.to_numeric(a, errors="coerce").astype(float), pd.to_numeric(b, errors="coerce").astype(float)
            bad = (x.isna() != y.isna()) | (x.notna() & y.notna() & (np.abs(x - y) > REL_TOL * np.maximum(1, np.abs(x))))
        else:
            x, y = comparable(a), comparable(b)
            xn, yn = x.isna(), y.isna()
            bad = (xn != yn) | (~xn & ~yn & (x.astype(str) != y.astype(str)))
        n = int(bad.sum())
        if n:
            ex = [f"{k}: full {fv!r}, daily {dv!r}" for k, fv, dv in zip(both["_k"][bad][:EXAMPLES], a[bad][:EXAMPLES], b[bad][:EXAMPLES])]
            lines.append(f"  {c}: {n} of {len(both)} differ; " + "; ".join(ex))
    return lines


def main(full_dir: Path, out: Path):
    out = out / "built"
    man = json.loads((out / "manifest.json").read_text())
    day = pd.Timestamp(man["day"])
    failed = 0
    print(f"daily gate for {day.date()}: {out} against {full_dir}")
    listed = {ln.split()[0]: ln.split()[1].split(",") for ln in (Path(__file__).parent / "tables.txt").read_text().splitlines()
              if ln.strip() and not ln.startswith("#") and len(ln.split()) > 1}
    if listed != {t["table"]: t["key"] for t in man["tables"]}:
        print(f"FAIL keys: the manifest's tables and keys differ from tooling/tables.txt's keyed tables: {listed}")
        failed += 1
    for t in man["tables"]:
        name, key = t["table"], t["key"]
        built = pd.read_parquet(out / t["file"])
        full = scope(name, read(full_dir / name), built, day)
        daily = scope(name, built, built, day)
        lines = check(name, key, full.reset_index(drop=True), daily)
        if lines:
            failed += 1
            print(f"FAIL {name}: full {len(full)} rows, daily {len(daily)} rows")
            print("\n".join(lines))
        else:
            print(f"PASS {name}: {len(daily)} rows")
    print(f"{len(man['tables']) - failed} of {len(man['tables'])} tables match")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
