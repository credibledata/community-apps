"""The daily refresh's appends: each daily table as built for the day (OUT/built, build.py) against the newest version
stored of each of its keys (read back into data-local/work/daily/stored by run.py), written as only the rows that
must be added. A stored row is never changed: every row written carries this run's built_at, which is newer than
every stored one, so its key (the table's key plus built_at) is one no stored row has.

  append.py OUT

Rows written per table: a built row whose key has no stored version, or whose stored newest version is removed, or
differs from it in any column (removed false); and, for each stored key in the table's daily part that the build no
longer has, a row with that key, every other column null and removed true. An unchanged row is not written, so a
rerun with nothing new appends nothing. The daily part of a table is what the job builds: area_curve's rows of each
area's current season (its own hemisphere's), station_curve's and hero_daily's of the current northern season, and
every row of the other tables. Numbers count as equal within 1e-9 of their size, as in tooling/daily_check.py.

Writes OUT/<table>.parquet for each table with rows to add (the built table's columns, then built_at and removed) and
OUT/manifest.json: the day, built_at, the newest stored built_at, and per table its load key, file, rows and how many
rows were new, changed, removed and unchanged. SNOWLINE_BUILT_AT is this run's stamp (run.py sets it).

A row a held source feeds (sources.py, SNOWLINE_HELD) is left out on both sides, so its stored version stays: no
change, and no removal for a key the build lacks only because its source was down. A table the build names as held
writes nothing. Each table's count of stored keys kept this way is `held`.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PKG = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PKG / "pipeline"))
from shared import seasons as S  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sources as SRC  # noqa: E402

DAILY = PKG / "data-local" / "work" / "daily"
STORED = DAILY / "stored"
READ = DAILY / "readback"
REL_TOL = 1e-9
STAMP = pa.timestamp("us")


def stored_built_at() -> pd.Timestamp | None:
    """The newest built_at among the stored versions run.py read back."""
    stamps = [pd.read_parquet(f, columns=["built_at"])["built_at"].max() for f in STORED.glob("*.parquet")]
    stamps = [pd.Timestamp(s) for s in stamps if pd.notna(s)]
    return max(stamps) if stamps else None


def daily_part(name: str, df: pd.DataFrame, day: pd.Timestamp) -> pd.DataFrame:
    """The rows of a table the daily job builds (module docstring)."""
    cur = {h: int(S.season_of([day], h)[0]) for h in ("N", "S")}
    if name == "area_curve":
        card = pd.read_parquet(READ / "daily_area_card.parquet", columns=["area_id", "hemisphere"])
        south = df["area_id"].map(dict(zip(card["area_id"], card["hemisphere"]))) == "south"
        return df[df["season"].astype("int64") == np.where(south, cur["S"], cur["N"])]
    if name == "station_curve":
        return df[df["season"].astype("int64") == cur["N"]]
    if name == "hero_daily":
        return df[(df["year"].astype("int64") - (df["dos"].astype("int64") >= S.md_dos(1, 1))) == cur["N"]]
    return df


def keys(df: pd.DataFrame, key: list[str]) -> pd.Series:
    """One text per row naming its key; whole numbers as integers whatever their stored type."""
    parts = [pd.array(df[k], dtype="Int64").astype(str) if pd.api.types.is_numeric_dtype(df[k]) else df[k].astype(str) for k in key]
    return pd.Series(["|".join(t) for t in zip(*parts)], index=df.index, dtype=object)


def comparable(s: pd.Series) -> pd.Series:
    """Dates and timestamps as ISO text, so a date read back as a date and one built as datetime64 compare."""
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.dt.strftime("%Y-%m-%d").where(s.notna(), None)
    if s.dtype == object:
        return s.map(lambda v: v.isoformat()[:10] if hasattr(v, "isoformat") else v)
    return s


def differs(a: pd.Series, b: pd.Series) -> np.ndarray:
    """Per row: True when a and b hold different values (a null equals only a null)."""
    num = lambda s: pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)  # noqa: E731
    if num(a) or num(b):
        x = pd.to_numeric(a, errors="coerce").astype(float).to_numpy()
        y = pd.to_numeric(b, errors="coerce").astype(float).to_numpy()
        xn, yn = np.isnan(x), np.isnan(y)
        with np.errstate(invalid="ignore"):
            return (xn != yn) | (~xn & ~yn & (np.abs(x - y) > REL_TOL * np.maximum(1, np.abs(x))))
    x, y = comparable(a), comparable(b)
    xn, yn = x.isna().to_numpy(), y.isna().to_numpy()
    return (xn != yn) | (~xn & ~yn & (x.astype(str).to_numpy() != y.astype(str).to_numpy()))


def table_rows(name: str, key: list[str], built: pa.Table, stored: pd.DataFrame, day: pd.Timestamp, stamp: pd.Timestamp,
               hold=lambda df: np.zeros(len(df), dtype=bool)):
    """The rows to add to one table, as an Arrow table, and the counts (new, changed, removed, unchanged, held).
    hold(df) marks the rows a held source feeds; they are left out of both sides."""
    b = built.to_pandas()
    lost = [c for c in stored.columns if c not in b.columns and c not in ("built_at", "removed")]
    if lost:  # a load would write NULL there for every row it adds
        raise SystemExit(f"{name}: stored column(s) {lost} are not built; a changed table needs a person's full refresh")
    hb = hold(b)
    if hb.any():
        built = built.filter(pa.array(~hb))
        b = b[~hb].reset_index(drop=True)
    live = stored[~stored["removed"].fillna(False).astype(bool)]
    hl = hold(live)
    live = live[~hl]
    live = live.set_index(keys(live, key)) if len(live) else live
    bk = keys(b, key)
    has = bk.isin(live.index).to_numpy()
    changed = np.zeros(len(b), dtype=bool)
    if has.any():
        s = live.loc[bk[has].to_numpy()]
        for c in b.columns:
            if c in key:
                continue
            if c not in s.columns:
                raise SystemExit(f"{name}: column {c} is built but not stored; a new column needs a person's full refresh")
            changed[np.flatnonzero(has)] |= differs(b[c][has].reset_index(drop=True), s[c].reset_index(drop=True))
    write = ~has | changed
    gone = daily_part(name, live.reset_index(drop=True), day) if len(live) else live
    gone = gone[~keys(gone, key).isin(set(bk))] if len(gone) else gone
    rows = built.take(pa.array(np.flatnonzero(write), pa.int64()))
    tomb = pa.table({f.name: (pa.array(gone[f.name].tolist()).cast(f.type) if f.name in key else pa.nulls(len(gone), f.type))
                     for f in built.schema})
    out = pa.concat_tables([rows.replace_schema_metadata(None), tomb.replace_schema_metadata(None)])
    out = out.append_column("built_at", pa.array([stamp.to_pydatetime()] * out.num_rows, STAMP))
    out = out.append_column("removed", pa.array([False] * rows.num_rows + [True] * len(gone), pa.bool_()))
    return out, {"new": int((~has).sum()), "changed": int(changed.sum()), "removed": int(len(gone)),
                 "unchanged": int((has & ~changed).sum()), "held": int(hl.sum())}


def main(out: Path) -> list[dict]:
    man = json.loads((out / "built" / "manifest.json").read_text())
    day = pd.Timestamp(man["day"])
    stamp = pd.Timestamp(os.environ["SNOWLINE_BUILT_AT"])
    newest = stored_built_at()
    if newest is not None and stamp <= newest:
        raise SystemExit(f"this run's built_at {stamp} is not newer than the stored {newest}: nothing written")
    held = SRC.held()
    driver = pd.read_parquet(READ / "daily_area_driver.parquet", columns=["area_id", "snow_source", "station_source"])
    tables = []
    for t in man["tables"]:
        name, key = t["table"], t["key"]
        stored = pd.read_parquet(STORED / f"{name}.parquet")
        if t.get("held"):
            n = int((~stored["removed"].fillna(False).astype(bool)).sum())
            tables.append({"table": name, "key": key + ["built_at"], "file": None, "rows": 0, "new": 0, "changed": 0,
                           "removed": 0, "unchanged": 0, "held": n})
            continue
        built = pq.read_table(out / "built" / t["file"])
        rows, n = table_rows(name, key, built, stored, day, stamp, lambda df, name=name: SRC.held_rows(name, df, held, driver))
        f = None
        if rows.num_rows:
            f = f"{name}.parquet"
            pq.write_table(rows, out / f)
        tables.append({"table": name, "key": key + ["built_at"], "file": f, "rows": rows.num_rows, **n})
    (out / "manifest.json").write_text(json.dumps({"day": man["day"], "built_at": str(stamp), "stored_built_at":
                                                   None if newest is None else str(newest), "tables": tables}, indent=1))
    return tables


if __name__ == "__main__":
    for t in main(Path(sys.argv[1])):
        print(f"{t['table']:16} {t['rows']:>8} rows to add: {t['new']} new, {t['changed']} changed, {t['removed']} removed, "
              f"{t['unchanged']} unchanged, {t['held']} held")
