"""The daily input rows: this season's readings (the steps' tables in data-local/tables, the mountain model's run) and
today against normal for every series the pages read, with the read-back normals (data-local/work/daily/readback).
The model (model/*.malloy) builds the pages from these; Credible rebuilds them on the package's schedule. Writes
<out>/<table>.parquet and <out>/manifest.json (run.py passes OUT/built; append.py then writes the rows to add).

  build.py OUT

Tables, each with the stored input table's columns:
- series_now: today against normal (pipeline/shared/seasons.py's latest_day and vs_normal, as the full refresh's
  derive) at every station the daily refresh reads, every ERA5-Land cell an area reads and every mountain-model
  area ('mtn:<area>'), with last season's value that day where a page shows it. Its scope (series_now_scope.parquet)
  is every series the run computed: a stored one with no reading in the last two weeks is removed.
- station_daily_recent, cell_daily_recent, ua_swe_area_daily_recent, ims_area, mtn_daily: this season's daily rows (each series'
  own hemisphere's season for the cells and the model).
- nh_snow_week, nh_snow_month: as rutgers.py rebuilds them, whole.
- snow_run: the run's day, the model's last ERA5 day, ERA5-Land's last day and the IFS gap fill's last day.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

PKG = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PKG / "pipeline"))
from shared import seasons as S  # noqa: E402

T = PKG / "data-local" / "tables"
DAILY = PKG / "data-local" / "work" / "daily"
READ = DAILY / "readback"
TODAY = pd.Timestamp(os.environ["SNOWLINE_TODAY"])
CUR = {h: int(S.season_of([TODAY], h)[0]) for h in ("N", "S")}
DOS = {h: int(S.dos_of([TODAY], h)[0]) for h in ("N", "S")}
START = {h: S.date_of(CUR[h], 0, h) for h in ("N", "S")}
QCOLS = ["p10", "p25", "p50", "p75", "p90", "min", "max", "n_seasons"]
NOW_COLS = ["station_id", "as_of", "dos", "measure", "swe_mm", "depth_cm", "median", "pct_of_median", "percentile",
            "n_seasons", "last_season_value"]
NOW_SCHEMA = pa.schema([("station_id", pa.string()), ("as_of", pa.date32()), ("dos", pa.int64()), ("measure", pa.string()),
                        ("swe_mm", pa.float64()), ("depth_cm", pa.float64()), ("median", pa.float64()),
                        ("pct_of_median", pa.float64()), ("percentile", pa.float64()), ("n_seasons", pa.int64()),
                        ("last_season_value", pa.float64())])
# the input tables the daily job appends to, and each one's key: one row per key (the stored key adds built_at)
KEYS = {
    "series_now": ["station_id"], "station_daily_recent": ["station_id", "date"], "cell_daily_recent": ["era5_cell", "date"],
    "ua_swe_area_daily_recent": ["area_id", "point", "date"], "ims_area": ["area_id", "date"], "mtn_daily": ["area_id", "date"],
    "nh_snow_week": ["region", "season", "week_of_season"], "nh_snow_month": ["region", "year", "month"], "snow_run": ["day"],
}


def rb(name):
    return pd.read_parquet(READ / f"{name}.parquet")


def normals(df):
    """{(series, measure, dos): {p10.., n_seasons}} from a read-back normals frame."""
    df = df.copy()
    recs = df[QCOLS].astype("float64").to_dict("records")
    return {(s, m, int(d)): q for s, m, d, q in zip(df.iloc[:, 0], df["measure"], df["dos"], recs)}


def today_of(key, g, measure, hemi, norm):
    """Today's reading of one series this season (g: date and the measure columns) against its normal (norm, by key,
    measure and dos), as now_row gives it: None when there is no reading in the last two weeks."""
    seasons, mats = S.to_matrices(g, hemi, measures=("swe_mm", "depth_cm"))
    col = "swe_mm" if measure == "swe" else "depth_cm"
    cur = CUR[hemi]
    if col not in mats or cur not in seasons:
        return None
    ci = int(np.searchsorted(seasons, cur))
    d = S.latest_day(mats[col][ci], DOS[hemi])
    if d is None:
        return None
    val = float(mats[col][ci, d])
    q = norm.get((key, measure, d))
    med, pct, perc = S.vs_normal(val, q, measure)
    out = {"as_of": S.date_of(cur, d, hemi).date(), "dos": d, "measure": measure, "median": med, "pct_of_median": pct,
           "percentile": perc, "n_seasons": int(q["n_seasons"]) if q else 0}
    for m in ("swe_mm", "depth_cm"):
        out[m] = float(mats[m][ci, d]) if m in mats and np.isfinite(mats[m][ci, d]) else None
    return out


def daily_rows(folder: str, since: pd.Timestamp, where: str = "", **ids) -> pa.Table:
    """A steps' daily table (a file or a folder of files) from `since` on, its columns and types as stored; ids names
    a list per column to keep only (column=list)."""
    loc = T / folder
    loc = f"{loc}/*.parquet" if loc.is_dir() else f"{loc}.parquet"
    con = duckdb.connect()
    for col, vals in ids.items():
        con.register(f"keep_{col}", pd.DataFrame({col: sorted(set(vals))}))
        where += f" AND {col} IN (SELECT {col} FROM keep_{col})"
    return con.execute(f"SELECT * FROM read_parquet('{loc}', union_by_name=true) WHERE date >= DATE '{since.date()}' {where}").to_arrow_table()


def frame(t: pa.Table, cols) -> pd.DataFrame:
    df = t.select(cols).to_pandas()
    df["date"] = pd.to_datetime(df["date"])
    return df


def build(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    card = rb("daily_area_card")
    hemi_of = dict(zip(card["area_id"], np.where(card["hemisphere"] == "south", "S", "N")))
    drv = rb("daily_area_driver")
    st = rb("daily_stations")
    area_norm = normals(rb("daily_area_normals"))
    st_norm = normals(rb("daily_station_normals"))
    st_norm.update(normals(rb("daily_series_normals")))
    rel_norm = normals(rb("daily_series_normals"))
    # last season's value that day: a station's from its curve, an area's driver series' from the area's curve
    ls = rb("daily_station_last_season")
    st_last = {(s, int(d)): (None if pd.isna(v) else float(v)) for s, d, v in zip(ls["station_id"], ls["dos"], ls["value"])}
    la = rb("daily_last_season")
    la = la[[CUR[hemi_of.get(a, "N")] - 1 == s for a, s in zip(la["area_id"], la["season"])]]
    area_last = {(a, int(d)): (None if pd.isna(v) else float(v)) for a, d, v in zip(la["area_id"], la["dos"], la["value"])}
    tables, now = {}, []

    # stations: every station the daily refresh reads, its main measure
    sd = daily_rows("station_daily", START["N"], station_id=st["station_id"])
    tables["station_daily_recent"] = sd
    g_st = {s: g for s, g in frame(sd, ["station_id", "date", "swe_mm", "depth_cm"]).groupby("station_id", sort=False)}
    for sid, m in zip(st["station_id"], st["measure"]):
        if m in ("swe", "depth") and sid in g_st:
            n = today_of(sid, g_st[sid][["date", "swe_mm", "depth_cm"]], m, "N", st_norm)
            if n:
                now.append({"station_id": sid, **n, "last_season_value": st_last.get((sid, n["dos"]))})
    scope = list(st["station_id"])

    # ERA5-Land cells: the checked cells (against the area's normals, last season from its curve) and the cells read
    # only against their own normal (no last season: no page shows it)
    cells = drv[drv["snow_source"].isin(["era5_checked", "relative_only"])]
    cd = daily_rows("cell_daily", min(START.values()), f"AND season = CASE WHEN split_part(era5_cell, '_', 1)::INT < 0 THEN {CUR['S']} ELSE {CUR['N']} END",
                    era5_cell=cells["station_id"].str[5:])
    tables["cell_daily_recent"] = cd
    g_cell = {c: g for c, g in frame(cd, ["era5_cell", "date", "depth_cm"]).groupby("era5_cell", sort=False)}
    done = set()
    for d in cells.sort_values("snow_source").itertuples():  # era5_checked first: an area's normals where it has them
        cid, hm = d.station_id[5:], hemi_of.get(d.area_id, "N")
        if d.station_id in done or cid not in g_cell:
            continue
        done.add(d.station_id)
        checked = d.snow_source == "era5_checked"
        n = today_of(d.area_id if checked else d.station_id, g_cell[cid][["date", "depth_cm"]], "depth", hm,
                     area_norm if checked else rel_norm)
        if n:
            now.append({"station_id": d.station_id, **n, "last_season_value": area_last.get((d.area_id, n["dos"])) if checked else None})
    scope += list(cells["station_id"].unique())

    # the mountain model at each model area's height
    mdl = pd.read_parquet(DAILY / "model_daily.parquet")
    mdl["date"] = pd.to_datetime(mdl["date"])
    mdl = mdl[mdl["date"] >= np.where(mdl["south"], START["S"], START["N"])]
    tables["mtn_daily"] = pa.table({"area_id": pa.array(mdl["area_id"], pa.string()), "date": pa.array(mdl["date"].dt.date, pa.date32()),
                                    "season": pa.array(mdl["season"], pa.int16()), "dos": pa.array(mdl["dos"], pa.int16()),
                                    "depth_cm": pa.array(mdl["depth_cm"], pa.float32()), "swe_mm": pa.array(mdl["swe_mm"], pa.float32())})
    g_mdl = {a: g for a, g in mdl.groupby("area_id", sort=False)}
    model = drv[drv["snow_source"] == "mountain_model"]
    for a in model["area_id"]:
        if a in g_mdl:
            n = today_of(a, g_mdl[a][["date", "depth_cm"]], "depth", hemi_of.get(a, "N"), area_norm)
            if n:
                now.append({"station_id": f"mtn:{a}", **n, "swe_mm": None, "last_season_value": area_last.get((a, n["dos"]))})
    scope += [f"mtn:{a}" for a in model["area_id"]]

    sn = pd.DataFrame(now, columns=NOW_COLS)
    tables["series_now"] = pa.Table.from_pandas(sn, schema=NOW_SCHEMA, preserve_index=False)
    pd.DataFrame({"station_id": sorted(set(scope))}).to_parquet(out / "series_now_scope.parquet", index=False)

    # this season's UA cell and satellite snow cover, as the steps wrote them
    tables["ua_swe_area_daily_recent"] = daily_rows("ua_swe_area_daily", START["N"])
    tables["ims_area"] = daily_rows("ims_area", START["N"])
    # nh_snow_week, nh_snow_month: rutgers.py rebuilds them whole each run (ranks move as a season lands)
    for k in ("nh_snow_week", "nh_snow_month"):
        tables[k] = pd.read_parquet(T / f"{k}.parquet")
    ms = json.loads((DAILY / "model_status.json").read_text())
    e5 = json.loads((DAILY / "era5_through.json").read_text())["era5_land_through"]
    tables["snow_run"] = pa.table({"day": pa.array([TODAY.date()], pa.date32()),
                                   "era5_end": pa.array([pd.Timestamp(ms["era5_end"]).date()], pa.date32()),
                                   "era5_land_through": pa.array([pd.Timestamp(e5).date()], pa.date32()),
                                   "gap_end": pa.array([pd.Timestamp(ms["gap_end"]) if ms["gap_end"] else None], pa.timestamp("us"))})

    # the store keeps one version per key and run, so a table whose key is missing or repeated is refused before any is written
    for name, t in tables.items():
        k = KEYS[name]
        df = t.select([c for c in k if c in t.column_names]).to_pandas() if isinstance(t, pa.Table) else t
        missing = [c for c in k if c not in df.columns]
        if missing:
            raise SystemExit(f"{name}: no key column {missing}")
        null, dup = int(df[k].isna().any(axis=1).sum()), int(df.duplicated(k).sum())
        if null or dup:
            raise SystemExit(f"{name}: {null} rows with a null key and {dup} rows sharing a key {k}; nothing written")
    manifest = []
    for name, t in tables.items():
        f = out / f"{name}.parquet"
        t = t if isinstance(t, pa.Table) else pa.Table.from_pandas(t, preserve_index=False)
        pq.write_table(t, f)
        manifest.append({"table": name, "key": KEYS[name], "file": f.name, "rows": t.num_rows})
    (out / "manifest.json").write_text(json.dumps({"day": str(TODAY.date()), "tables": manifest}, indent=1))
    return manifest


if __name__ == "__main__":
    m = build(Path(sys.argv[1]))
    for t in m:
        print(f"{t['table']:18} {t['rows']:>8} rows  key {', '.join(t['key'])}")
