"""The daily refresh's equality gate: its tables against the full refresh's, for this winter's rows, key by key and
column by column.

  pipeline/.venv/bin/python -I tooling/daily_check.py FULL_TABLES DAILY_OUT

FULL_TABLES is a full refresh's table folder for the same day (tooling/refresh.sh --no-write stages it in
data-local/work/refresh/tables); DAILY_OUT is the daily job's output (pipeline/daily/run.py OUT), whose built/
folder holds the day's whole tables and a manifest naming the tables and keys. This winter's rows: area_curve rows of each area's current season (its own hemisphere's),
station_curve and hero_daily rows of the current northern season, each up to the manifest's day (rows dated later
depend on when each run fetched), and every row of the other daily tables. Text, integers, booleans and dates must be equal; numbers stored as floating point may differ by at
most 1e-9 of their size (the same arithmetic gives the same bits; this only absorbs a type change). A null matches
only a null. Prints each table's verdict and, for a failing one, the rows only on one side and the mismatches per
column with examples; the manifest's keys must be the keys tooling/tables.txt loads the tables by; and the
daily-refresh workflow's copy of the pipeline must match pipeline/ (tooling/skill_assets.py). Exit status 1 when any
of these fails.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "pipeline"), str(Path(__file__).resolve().parent)]
import skill_assets  # noqa: E402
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


def scope(name: str, df: pd.DataFrame, full_dir: Path, day: pd.Timestamp) -> pd.DataFrame:
    cur = {h: int(S.season_of([day], h)[0]) for h in ("N", "S")}
    dos = {h: int(S.dos_of([day], h)[0]) for h in ("N", "S")}
    if name == "area_curve":
        h = pd.read_parquet(full_dir / "area_card.parquet", columns=["area_id", "hemisphere"]).set_index("area_id")["hemisphere"]
        south = df["area_id"].map(h) == "south"
        return df[(df["season"] == np.where(south, cur["S"], cur["N"])) & (df["dos"] <= np.where(south, dos["S"], dos["N"]))]
    if name == "station_curve":
        return df[(df["season"] == cur["N"]) & (df["dos"] <= dos["N"])]
    if name == "hero_daily":
        return df[((df["year"] - (df["dos"] >= S.md_dos(1, 1)).astype(int)) == cur["N"]) & (df["dos"] <= dos["N"])]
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
    drift = skill_assets.faults()
    if drift:
        print("FAIL skill copy: the daily-refresh workflow's copy of the pipeline differs from pipeline/ "
              f"(python3 -I tooling/skill_assets.py copies it): {drift[:5]}")
        failed += 1
    listed = {ln.split()[0]: ln.split()[1].split(",") for ln in (Path(__file__).parent / "tables.txt").read_text().splitlines()
              if ln.strip() and not ln.startswith("#") and len(ln.split()) > 1}
    if listed != {t["table"]: t["key"] for t in man["tables"]}:
        print(f"FAIL keys: the manifest's tables and keys differ from tooling/tables.txt's keyed tables: {listed}")
        failed += 1
    for t in man["tables"]:
        name, key = t["table"], t["key"]
        full = scope(name, pd.read_parquet(full_dir / f"{name}.parquet"), full_dir, day)
        daily = scope(name, pd.read_parquet(out / t["file"]), full_dir, day)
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
