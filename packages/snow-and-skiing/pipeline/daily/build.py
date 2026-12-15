"""The daily tables, from this season's readings (the steps' tables in data-local/tables) and the read-back tables
(data-local/work/daily/readback). Each table is built as the full refresh builds it (pipeline/app/*.sql, the gate's
overlay in pipeline/mountain/gate_apply.py), for this season's rows only; every history-derived number comes from
the read-back normals and last season's values. Writes <out>/<table>.parquet and <out>/manifest.json (run.py passes
OUT/built; append.py then writes the rows to add). A held source (sources.py, SNOWLINE_HELD) is read as having no
rows, even if its failed step left a file; a table only it feeds, or that blends every area, is not built and is
named in the manifest as held, so its stored rows stay.

  build.py OUT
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

PKG = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PKG / "pipeline"))
from shared import seasons as S  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sources as SRC  # noqa: E402

T = PKG / "data-local" / "tables"
DAILY = PKG / "data-local" / "work" / "daily"
READ = DAILY / "readback"
TODAY = pd.Timestamp(os.environ["SNOWLINE_TODAY"])
CUR = {h: int(S.season_of([TODAY], h)[0]) for h in ("N", "S")}
DOS = {h: int(S.dos_of([TODAY], h)[0]) for h in ("N", "S")}
HELD = SRC.held()
QCOLS = ["p10", "p25", "p50", "p75", "p90", "min", "max", "n_seasons"]
# the tables the daily job builds, and each one's key: one row per key (the stored key adds built_at)
KEYS = {
    "area_now": ["area_id"], "area_curve": ["area_id", "season", "dos"], "station_curve": ["station_id", "season", "dos"],
    "station_card": ["station_id"], "elev_now": ["station_id"], "hero_daily": ["station_id", "year", "dos"],
    "ims_now": ["area_id"], "year_clock": ["hemisphere", "doy"], "us_area_facts": ["area_id"],
    "nh_snow_week": ["region", "season", "week_of_season"], "nh_snow_month": ["region", "year", "month"], "credits": ["key"],
}


def rb(name):
    return pd.read_parquet(READ / f"{name}.parquet")


def normals(df):
    """{(series, measure, dos): {p10.., n_seasons}} from a read-back normals frame."""
    df = df.copy()
    recs = df[QCOLS].astype("float64").to_dict("records")
    return {(s, m, int(d)): q for s, m, d, q in zip(df.iloc[:, 0], df["measure"], df["dos"], recs)}


def none(v):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else v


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
    out = {"as_of": S.date_of(cur, d, hemi).date(), "dos": d, "measure": measure, "value": val,
           "median": med, "pct_of_median": pct, "percentile": perc, "n_seasons": int(q["n_seasons"]) if q else 0}
    for m in ("swe_mm", "depth_cm"):
        out[m] = float(mats[m][ci, d]) if m in mats and np.isfinite(mats[m][ci, d]) else None
    return out


def station_rows():
    """This season's station readings, one frame per station the daily job reads."""
    st = rb("daily_stations")
    con = duckdb.connect()
    df = con.execute(f"""SELECT station_id, date, swe_mm, depth_cm FROM read_parquet('{T}/station_daily/*.parquet', union_by_name=true)
                         WHERE date >= DATE '{S.date_of(CUR['N'], 0, 'N').date()}' ORDER BY station_id, date""").df()
    df = df[df["station_id"].isin(set(st["station_id"])) & ~SRC.station_group(df["station_id"]).isin(HELD)]
    df["date"] = pd.to_datetime(df["date"])
    return st, df


def station_nows(st, daily):
    norm = normals(rb("daily_station_normals"))
    norm.update(normals(rb("daily_series_normals")))
    meas = dict(zip(st["station_id"], st["measure"]))
    out = {}
    for sid, g in daily.groupby("station_id", sort=False):
        m = meas.get(sid)
        if m in ("swe", "depth"):
            r = today_of(sid, g, m, "N", norm)
            if r:
                out[sid] = r
    return out


def last_season():
    ls = rb("daily_last_season")
    hemi = rb("daily_area_card").set_index("area_id")["hemisphere"].map(lambda h: "S" if h == "south" else "N")
    ls = ls[[CUR[hemi.get(a, "N")] - 1 == s for a, s in zip(ls["area_id"], ls["season"])]]
    return {(a, int(d)): none(v) for a, d, v in zip(ls["area_id"], ls["dos"], ls["value"])}


def build(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    card_area = rb("daily_area_card")
    hemi_of = dict(zip(card_area["area_id"], np.where(card_area["hemisphere"] == "south", "S", "N")))
    drv = rb("daily_area_driver")
    st, sdaily = station_rows()
    snow = station_nows(st, sdaily)
    area_norm = normals(rb("daily_area_normals"))
    lastv = last_season()
    tables = {}

    # station_card: the cards as published, with today's reading where there is one
    card = rb("daily_station_card")
    nowcols = ["as_of", "swe_mm", "depth_cm", "pct_of_median", "percentile", "median", "now_measure"]
    for c in nowcols:
        card[c] = [snow[s].get("measure" if c == "now_measure" else c) if s in snow else None for s in card["station_id"]]
    tables["station_card"] = card

    # elev_now: every station by height reporting depth in the last week
    e = st[st["in_elev"].fillna(False)]
    rows = []
    for r in e.itertuples():
        n = snow.get(r.station_id)
        if n and n["depth_cm"] is not None and n["as_of"] >= (TODAY - pd.Timedelta(days=8)).date():
            rows.append({"station_id": r.station_id, "name": r.name, "source": r.source, "elev_m": r.elev_m, "lat": r.lat,
                         "lon": r.lon, "ski_region": r.ski_region, "as_of": n["as_of"], "depth_cm": n["depth_cm"],
                         "swe_mm": n["swe_mm"], "pct_of_median": n["pct_of_median"], "percentile": n["percentile"],
                         "median": n["median"], "n_seasons": n["n_seasons"], "measure": n["measure"]})
    tables["elev_now"] = pd.DataFrame(rows)

    # station_curve and hero_daily: this season's values at the stations a page opens
    sd = sdaily.merge(card[["station_id", "measure", "name", "is_hero", "hemisphere"]], on="station_id")
    sd["value"] = np.where(sd["measure"] == "swe", sd["swe_mm"], sd["depth_cm"])  # as season.sql: depth unless swe
    sd["season"] = S.season_of(sd["date"], "N")
    sd["dos"] = S.dos_of(sd["date"], "N").astype(int)
    c = S.one_per_dos(sd[sd["value"].notna()], ["station_id", "season", "dos"])
    tables["station_curve"] = pd.DataFrame({"station_id": c["station_id"], "season": c["season"].astype("int32"),
                                            "dos": c["dos"].astype("int32"), "value": c["value"].astype("float64")})
    h = sd[sd["is_hero"].fillna(False) & (sd["hemisphere"] == "north") & sd["depth_cm"].notna()]
    h = S.one_per_dos(h.assign(year=h["date"].dt.year), ["station_id", "year", "dos"], value="depth_cm")
    tables["hero_daily"] = pd.DataFrame({"station_id": h["station_id"], "name": h["name"], "year": h["date"].dt.year.astype("int64"),
                                         "dos": h["dos"].astype("int32"), "depth_cm": h["depth_cm"].astype("float64")})

    # area series this season: ERA5-Land cells, the UA cell, the mountain model
    con = duckdb.connect()
    if "era5" in HELD:
        cells = pd.DataFrame({"era5_cell": pd.Series(dtype=object), "date": pd.Series(dtype="datetime64[ns]"),
                              "season": pd.Series(dtype="int64"), "dos": pd.Series(dtype="int64"), "depth_cm": pd.Series(dtype="float64")})
    else:
        cells = con.execute(f"SELECT era5_cell, date, season, dos, depth_cm FROM read_parquet('{T}/cell_daily/*.parquet')").df()
    cells["date"] = pd.to_datetime(cells["date"])
    if "ua" in HELD:
        ua = pd.DataFrame({c: pd.Series(dtype=t) for c, t in (("area_id", object), ("point", object), ("date", "datetime64[ns]"),
                           ("season", "int64"), ("dos", "int64"), ("swe_mm", "float64"), ("depth_cm", "float64"))})
    else:
        ua = pd.read_parquet(T / "ua_swe_area_daily.parquet")
    ua["date"] = pd.to_datetime(ua["date"])
    if "mountain" in HELD:
        mdl = pd.DataFrame({"area_id": pd.Series(dtype=object), "date": pd.Series(dtype="datetime64[ns]"),
                            "depth_cm": pd.Series(dtype="float32")})
        era5_end = None  # read only for mountain-model areas, which are held with it
    else:
        mdl = pd.read_parquet(DAILY / "model_daily.parquet")
        era5_end = pd.Timestamp(json.loads((DAILY / "model_status.json").read_text())["era5_end"]).date()
    mdl["date"] = pd.to_datetime(mdl["date"])
    rel_norm = normals(rb("daily_series_normals"))

    now_rows, curve = [], []
    cell_g = {c: g for c, g in cells.groupby("era5_cell")}
    st_g = {s: g for s, g in sdaily.groupby("station_id")}
    mdl_g = {a: g for a, g in mdl.groupby("area_id")}
    for d in drv.itertuples():
        hm = hemi_of.get(d.area_id, "N")
        base = {"area_id": d.area_id, "snow_source": d.snow_source, "below_lifts": d.below_lifts, "station_id": d.station_id,
                "station_name": d.station_name, "station_source": d.station_source, "station_elev_m": d.station_elev_m,
                "distance_km": d.distance_km, "measure": d.measure, "unit": "mm" if d.measure == "swe" else "cm",
                "model_height_m": None, "checked_note": d.checked_note, "provisional": False}
        n = None
        if d.snow_source == "station":
            n = snow.get(d.station_id)
            if n and (n["measure"] != d.measure or n["as_of"] < (TODAY - pd.Timedelta(days=15)).date()):
                n = None
            if n:
                n = dict(n, last_season_value=lastv.get((d.area_id, n["dos"])))
            g = st_g.get(d.station_id, sdaily.iloc[:0])
            col = "swe_mm" if d.measure == "swe" else "depth_cm"
            g = g[g[col].notna()]
            curve.append(pd.DataFrame({"area_id": d.area_id, "date": g["date"], "season": S.season_of(g["date"], "N"), "dos": S.dos_of(g["date"], "N"),
                                       "value": g[col].astype("float64"), "provisional": False}))
        elif d.snow_source in ("era5_checked", "relative_only"):
            cid = d.station_id[5:]
            g = cell_g.get(cid)
            if g is not None:
                gs = g[g["season"] == CUR[hm]]
                checked = d.snow_source == "era5_checked"
                n = today_of(d.area_id if checked else d.station_id, gs[["date", "depth_cm"]], "depth", hm,
                             area_norm if checked else rel_norm)
                if d.snow_source == "era5_checked":
                    if n:
                        n = dict(n, last_season_value=lastv.get((d.area_id, n["dos"])))
                    gc = gs[gs["depth_cm"].notna()]
                    curve.append(pd.DataFrame({"area_id": d.area_id, "date": gc["date"], "season": gc["season"], "dos": gc["dos"],
                                               "value": gc["depth_cm"].astype("float64"), "provisional": False}))
                elif n:
                    n = dict(n, value=None, swe_mm=None, depth_cm=None, median=None, last_season_value=None)
        elif d.snow_source == "ua_swe":
            g = ua[(ua["area_id"] == d.area_id) & (ua["point"] == d.ua_point)].sort_values("date")
            if len(g):
                u = g.iloc[-1]
                v = none(float(u["swe_mm"])) if pd.notna(u["swe_mm"]) else None
                q = area_norm.get((d.area_id, "swe", int(u["dos"])))
                med, pct, perc = S.vs_normal(v, q, "swe")
                n = {"as_of": u["date"].date(), "dos": int(u["dos"]), "value": v, "swe_mm": v, "depth_cm": None, "median": med,
                     "pct_of_median": pct, "percentile": perc, "n_seasons": int(q["n_seasons"]) if q else None,
                     "last_season_value": lastv.get((d.area_id, int(u["dos"])))}
                base.update(station_id=None, station_name=None, station_source=None, station_elev_m=None, distance_km=None,
                            measure="swe", unit="mm", below_lifts=False)
            gc = g[g["season"] == CUR["N"]]
            curve.append(pd.DataFrame({"area_id": d.area_id, "date": gc["date"], "season": gc["season"].astype(int), "dos": gc["dos"].astype(int),
                                       "value": gc["swe_mm"].astype("float64"), "provisional": False}))
        elif d.snow_source == "mountain_model":
            g = mdl_g.get(d.area_id)
            if g is not None:
                g = g.assign(season=S.season_of(g["date"], hm), dos=S.dos_of(g["date"], hm).astype(int))
                gs = g[g["season"] == CUR[hm]]
                n = today_of(d.area_id, gs[["date", "depth_cm"]], "depth", hm, area_norm)
                if n:
                    n = dict(n, swe_mm=None, last_season_value=lastv.get((d.area_id, n["dos"])))
                base.update(model_height_m=d.model_height_m, measure="depth", unit="cm")
                curve.append(pd.DataFrame({"area_id": d.area_id, "date": gs["date"], "season": gs["season"], "dos": gs["dos"],
                                           "value": gs["depth_cm"].astype("float64"), "provisional": gs["date"].dt.date > era5_end}))
        if n:
            if d.snow_source == "mountain_model":
                base["provisional"] = n["as_of"] > era5_end
            now_rows.append({**base, "as_of": n["as_of"], "dos": n["dos"], "value": n["value"], "swe_mm": n["swe_mm"],
                             "depth_cm": n["depth_cm"], "median": n["median"], "pct_of_median": n["pct_of_median"],
                             "percentile": n["percentile"], "n_seasons": n["n_seasons"], "last_season_value": n["last_season_value"]})
    cols = ["area_id", "snow_source", "below_lifts", "station_id", "station_name", "station_source", "station_elev_m", "distance_km",
            "measure", "unit", "as_of", "dos", "value", "swe_mm", "depth_cm", "median", "pct_of_median", "percentile", "n_seasons",
            "last_season_value", "model_height_m", "checked_note", "provisional"]
    an = pd.DataFrame(now_rows)[cols]
    an["dos"] = an["dos"].astype("int32")
    an["n_seasons"] = pd.array(an["n_seasons"], dtype="Int64")
    tables["area_now"] = an
    ac = pd.concat([c for c in curve if len(c)], ignore_index=True)
    ac = ac[[CUR[hemi_of.get(a, "N")] == s for a, s in zip(ac["area_id"], ac["season"])]]
    ac = S.one_per_dos(ac, ["area_id", "season", "dos"]).drop(columns="date")
    tables["area_curve"] = ac.astype({"season": "int32", "dos": "int32", "provisional": "bool"}).sort_values(["area_id", "season", "dos"])

    # year_clock: the published normal shares, with this season's share from today's curves (pipeline/app/global.sql)
    yc = rb("daily_year_clock")
    y = drv.merge(card_area[["area_id", "hemisphere", "is_lost"]], on="area_id")
    y = y[~y["is_lost"].fillna(False).astype(bool) & (y["snow_source"] != "relative_only")]
    y = y.assign(start=np.where(y["hemisphere"] == "south", 31, 212), thr=np.where(y["measure"] == "swe", 100, 30),
                 cur=np.where(y["hemisphere"] == "south", TODAY.year - int(TODAY.month < 2), CUR["N"]))
    t = ac.merge(y[["area_id", "hemisphere", "start", "thr", "cur"]], on="area_id")
    t = t[(t["season"] == t["cur"]) & (t["dos"] < 365) & t["value"].notna()]
    t = t.assign(doy=((t["start"] + t["dos"]) % 365).astype(int), hit=(t["value"] >= t["thr"]).astype(float))
    agg = t.groupby(["hemisphere", "doy"]).agg(this_share_ge_30=("hit", "mean"), n=("hit", "size")).reset_index()
    agg = agg[agg["n"] >= 20].drop(columns="n")
    yc = yc.drop(columns="this_share_ge_30").merge(agg, on=["hemisphere", "doy"], how="left")
    tables["year_clock"] = yc[["hemisphere", "doy", "share_ge_30", "this_share_ge_30", "n_areas"]]

    # us_area_facts: the published facts, with today's percentile (pipeline/app/us.sql)
    uf = rb("daily_us_area_facts")
    a = an.set_index("area_id")
    live = ~uf["is_lost"].fillna(False).astype(bool) & uf["area_id"].isin(a.index)
    ns = uf["area_id"].map(a["n_seasons"]).astype("Float64").fillna(0)
    uf["percentile_now"] = np.where(live & (ns >= 10), uf["area_id"].map(a["percentile"]), None)
    uf["now_as_of"] = np.where(live, uf["area_id"].map(a["as_of"]), None)
    uf["percentile_now"] = uf["percentile_now"].astype("float64")
    tables["us_area_facts"] = uf

    # nh_snow_week, nh_snow_month: rutgers.py rebuilds them whole each run (ranks move as a season lands)
    held = SRC.held_tables(HELD)
    for k in ("nh_snow_week", "nh_snow_month"):
        if k not in held:
            tables[k] = pd.read_parquet(T / f"{k}.parquet")

    # ims_now: pipeline/app/ims.sql over this season's IMS rows
    if "ims_now" not in held:
        env = dict(os.environ, SNOWLINE_TABLES=str(T), SNOWLINE_WORK_APP=str(DAILY / "app"))
        subprocess.run(["bash", str(PKG / "pipeline" / "app" / "build.sh"), "ims"], check=True, env=env, cwd=PKG, stdout=subprocess.DEVNULL)
        tables["ims_now"] = pd.read_parquet(T / "ims_now.parquet")

    tables["credits"] = credits()
    for k in held:
        tables.pop(k, None)

    # the store keeps one version per key and run, so a table whose key is missing or repeated is refused before any is written
    for name, df in tables.items():
        k = KEYS[name]
        missing = [c for c in k if c not in df.columns]
        if missing:
            raise SystemExit(f"{name}: no key column {missing}")
        null, dup = int(df[k].isna().any(axis=1).sum()), int(df.duplicated(k).sum())
        if null or dup:
            raise SystemExit(f"{name}: {null} rows with a null key and {dup} rows sharing a key {k}; nothing written")
    manifest = []
    for name, df in tables.items():
        f = out / f"{name}.parquet"
        df.to_parquet(f, index=False)
        manifest.append({"table": name, "key": KEYS[name], "file": f.name, "rows": int(len(df))})
    manifest += [{"table": name, "key": KEYS[name], "file": None, "rows": 0, "held": True} for name in KEYS if name in held]
    (out / "manifest.json").write_text(json.dumps({"day": str(TODAY.date()), "tables": manifest}, indent=1))
    return manifest


def credits():
    """credits: the published rows, with the through date recomputed for every source the daily job fetched
    (pipeline/app/credits.sh's expressions over this run's tables). A held source keeps its published date."""
    cr = rb("daily_credits")
    cr["through"] = [None if pd.isna(v) else pd.Timestamp(v).date() for v in cr["through"]]
    csv = pd.read_csv(PKG / "pipeline" / "app" / "credits.txt", dtype=str, keep_default_na=False)
    extra = DAILY / "credits"
    extra.mkdir(exist_ok=True)
    if "era5" not in HELD:
        e5 = json.loads((DAILY / "era5_through.json").read_text())["era5_land_through"]
        pd.DataFrame({"data_through": [pd.Timestamp(e5).date()]}).to_parquet(extra / "cells.parquet")
    if "mountain" not in HELD:
        ms = json.loads((DAILY / "model_status.json").read_text())
        pd.DataFrame({"gap_end": [pd.Timestamp(ms["gap_end"]) if ms["gap_end"] else pd.NaT]}).to_parquet(extra / "mountain_gate.parquet")
    con = duckdb.connect()
    kept = SRC.held_credits(HELD)
    for r in csv.itertuples():
        if not r.through_table or r.key in kept:
            continue
        loc = extra / f"{r.through_table}.parquet"
        if not loc.exists():
            loc = T / f"{r.through_table}.parquet"
        if not loc.exists() or r.through_table in ("ski_areas", "cells", "mountain_gate") and loc.parent == T:
            continue
        v = con.execute(f"SELECT ({r.through_expr})::DATE FROM '{loc}'").fetchone()[0]
        cr.loc[cr["key"] == r.key, "through"] = v
    return cr


if __name__ == "__main__":
    m = build(Path(sys.argv[1]))
    for t in m:
        print(f"{t['table']:16} {t['rows']:>8} rows  key {', '.join(t['key'])}")
