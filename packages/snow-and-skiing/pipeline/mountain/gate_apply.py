"""The gate: which snow each model area shows, and the candidate app tables. Re-runnable on its own.

The rule lives in gate_rule.json (version 3, Girish 2026-12-06; version 2 of 2026-12-04 kept in the file):
  A source passes in a gate region when its |median peak bias| is at most max_abs_median_peak_bias_cm and its p_base
  error at most max_p_base_error. In a region with min_held_out_stations or more held-out check stations, the region
  takes the passing source with the lower held-out p_base error, unless its rank (the Spearman of today against
  normal) is more than rank_tolerance below the other passing source's, in which case it takes the other. The
  region's verdict applies to an area only where min_nearby_stations or more of the region's held-out stations lie
  within max_station_distance_km of it. Otherwise (no verdict, or too few check stations near the area), an area with
  a tier 4 station with a 1991-2020 normal (below the base, or under 100 m above it) uses that station, marked
  "measured below the lifts"; else the area is relative only (its percentile against its own normal from the raw
  cell, no depths and no base odds). An area whose model never melts out cannot take the model.
Paths (area_gate.snow_path): mountain_model, era5_checked, station_below_lifts, relative_only.

Inputs: station_scores.parquet (tune.py), area_class.parquet and mtn_*.parquet (build.py), the base tables
(SNOWLINE_TABLES, default data-local/tables) and the app's work file station_main.parquet (SNOWLINE_WORK_APP,
default data-local/work/app). The app's own pipeline/app/snow_pages.sql is run on a copy-on-write clone of the base
tables with the gated drivers, so the raw-cell and below-the-lifts paths come out exactly as the app builds them;
the mountain-model and relative-only rows are laid over the top.
Writes data-local/work/mountain/: area_gate.parquet, gate_regions.parquet, candidate/area_*.parquet,
before_after.parquet, score_report.md. Never writes the base tables.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gate as G  # noqa: E402
import snowmodel as SM  # noqa: E402
import targets as TG  # noqa: E402

W = SM.WORK
RULE = HERE / "gate_rule.json"
WORK_APP = Path(os.environ.get("SNOWLINE_WORK_APP", SM.PKG / "data-local" / "work" / "app"))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def region_choices(tab: pd.DataFrame, rule: dict) -> pd.DataFrame:
    reg = tab[tab["group"] == "gate_region"].copy()
    out = []
    for _, r in reg.iterrows():
        checked = r["n"] >= rule["min_held_out_stations"]
        ok = {}
        for t in ("model", "raw"):
            bias, perr = r[f"peak_bias_{t}"], r[f"p_base_{t}"]
            ok[t] = bool(np.isfinite(bias) and np.isfinite(perr) and abs(bias) <= rule["max_abs_median_peak_bias_cm"]
                         and perr <= rule["max_p_base_error"])
        choice = None
        if checked:
            cands = sorted([t for t in ("model", "raw") if ok[t]], key=lambda t: r[f"p_base_{t}"])
            if cands:
                choice = cands[0]
                tol = rule.get("rank_tolerance")
                # the lower base-odds error wins unless it ranks today against normal clearly worse than the other
                if tol is not None and len(cands) == 2 and r[f"rho_{cands[0]}"] < r[f"rho_{cands[1]}"] - tol:
                    choice = cands[1]
        out.append({"gate_region": r["key"], "n": int(r["n"]), "n_depth": int(r["n_depth"]), "checked": checked,
                    "model_ok": ok["model"], "raw_ok": ok["raw"], "choice": choice,
                    "p_base_model": r["p_base_model"], "p_base_raw": r["p_base_raw"],
                    "peak_bias_model": r["peak_bias_model"], "peak_bias_raw": r["peak_bias_raw"],
                    "rank_model": r["rho_model"], "rank_raw": r["rho_raw"]})
    return pd.DataFrame(out)


def nearby_counts(M: pd.DataFrame, scores: pd.DataFrame, T: Path, radius_km: float) -> pd.Series:
    """For each area, how many of its own gate region's held-out check stations lie within radius_km."""
    import duckdb

    st = duckdb.sql(f"SELECT station_id, lat, lon FROM read_parquet('{T}/stations/*.parquet', union_by_name=true)").df()
    s = scores[["station_id", "gate_region"]].merge(st, on="station_id", how="left").dropna(subset=["lat", "lon"])
    out = pd.Series(0, index=M.index, dtype=int)
    for reg, grp in s.groupby("gate_region"):
        idx = M.index[M["gate_region"] == reg]
        if not len(idx):
            continue
        la1, lo1 = np.radians(M.loc[idx, "lat"].to_numpy())[:, None], np.radians(M.loc[idx, "lon"].to_numpy())[:, None]
        la2, lo2 = np.radians(grp["lat"].to_numpy())[None, :], np.radians(grp["lon"].to_numpy())[None, :]
        h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
        d = 2 * 6371.0 * np.arcsin(np.sqrt(h))
        out.loc[idx] = (d <= radius_km).sum(axis=1)
    return out


def tier4(con, T: Path) -> pd.DataFrame:
    return con.execute(f"""
        SELECT p.area_id, arg_min(p.station_id, p.rank) AS t4_station_id
        FROM '{T}/area_station.parquet' p JOIN '{WORK_APP}/station_main.parquet' s USING (station_id)
        WHERE p.tier = 4 AND s.n_norm >= 10 GROUP BY 1""").df()


def decide_v2(M: pd.DataFrame, choices: pd.DataFrame, t4: pd.DataFrame, rule: dict) -> pd.DataFrame:
    """M carries check_stations (the region's held-out stations near the area) when the rule sets a radius."""
    ch = choices.set_index("gate_region")
    a = M.merge(t4, on="area_id", how="left")
    need = rule.get("min_nearby_stations")
    paths, basis, notes = [], [], []
    for _, r in a.iterrows():
        reg = r["gate_region"]
        # a region's verdict reaches only the areas with enough of its check stations nearby
        near = need is None or r.get("check_stations", 0) >= need
        checked = reg in ch.index and bool(ch.at[reg, "checked"]) and near
        choice = ch.at[reg, "choice"] if checked else None
        if choice == "model" and r["perennial"]:
            choice = "raw" if ch.at[reg, "raw_ok"] else None
        if choice == "model":
            paths.append("mountain_model"); basis.append("region"); notes.append(None)
        elif choice == "raw":
            paths.append("era5_checked"); basis.append("region"); notes.append(None)
        elif rule.get("tier4_station_fallback", True) and isinstance(r["t4_station_id"], str):
            paths.append("station_below_lifts"); basis.append("region_failed" if checked else "unchecked")
            notes.append("measured below the lifts")
        else:
            paths.append("relative_only"); basis.append("region_failed" if checked else "unchecked")
            notes.append(None if checked else "no station nearby to check it")
    a["snow_path"], a["gate_basis"], a["checked_note"] = paths, basis, notes
    return a


def decide_v1(M, tab):
    a = G.decide(M, tab)
    a["t4_station_id"] = None
    per = a["perennial"].to_numpy()
    a.loc[per, ["snow_path", "gate_basis"]] = ["relative_only", "perennial"]
    return a


PAGES_DRIVER_SQL = """
COPY (
  SELECT d.* REPLACE (
      CASE WHEN g.snow_path = 'station_below_lifts' THEN 'station' ELSE d.snow_source END AS snow_source,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN s.station_id ELSE d.station_id END AS station_id,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN s.name ELSE d.station_name END AS station_name,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN s.source ELSE d.station_source END AS station_source,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN s.elev_m ELSE d.station_elev_m END AS station_elev_m,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN p.distance_km ELSE d.distance_km END AS distance_km,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN s.measure ELSE d.measure END AS measure,
      CASE WHEN g.snow_path = 'station_below_lifts' THEN true ELSE d.below_lifts END AS below_lifts)
  FROM '{B}/area_driver.parquet' d LEFT JOIN '{W}/area_gate.parquet' g USING (area_id)
  LEFT JOIN '{WA}/station_main.parquet' s ON s.station_id = g.t4_station_id
  LEFT JOIN '{B}/area_station.parquet' p ON p.area_id = d.area_id AND p.station_id = g.t4_station_id
) TO '{P}/area_driver.parquet' (FORMAT parquet)
"""

OVERLAY_SQL = """
CREATE TEMP TABLE g AS SELECT * FROM '{W}/area_gate.parquet';
CREATE TEMP TABLE over AS SELECT area_id, snow_path FROM g WHERE snow_path IN ('mountain_model', 'relative_only');
COPY (
  SELECT d.* REPLACE (
      CASE WHEN g.snow_path IN ('mountain_model', 'relative_only', 'era5_checked') THEN g.snow_path ELSE d.snow_source END AS snow_source,
      CASE WHEN g.snow_path = 'mountain_model' THEN 'mtn:' || d.area_id ELSE d.station_id END AS station_id,
      CASE WHEN g.snow_path = 'mountain_model' THEN 'Mountain snow model' ELSE d.station_name END AS station_name,
      CASE WHEN g.snow_path = 'mountain_model' THEN 'mountain_model' ELSE d.station_source END AS station_source,
      CASE WHEN g.snow_path = 'mountain_model' THEN round(g.model_height_m) ELSE d.station_elev_m END AS station_elev_m),
    CASE WHEN g.snow_path = 'mountain_model' THEN g.model_height_m END AS model_height_m,
    g.cell_elev_m, g.climate_class, g.gate_region, g.gate_basis, g.checked_note, g.check_stations
  FROM '{P}/area_driver.parquet' d LEFT JOIN g USING (area_id)
) TO '{C}/area_driver.parquet' (FORMAT parquet);
CREATE TEMP TABLE drv AS SELECT * FROM '{C}/area_driver.parquet';

-- area_now: each area's own as_of and a provisional flag (true where the day shown came from the ECMWF IFS gap fill)
COPY (
  SELECT o.* REPLACE (dr.snow_source AS snow_source), NULL::DOUBLE AS model_height_m, dr.checked_note, false AS provisional
  FROM '{P}/area_now.parquet' o JOIN drv dr USING (area_id) WHERE o.area_id NOT IN (SELECT area_id FROM over)
  UNION ALL BY NAME
  SELECT d.area_id, d.snow_source, d.below_lifts, d.station_id, d.station_name, d.station_source, d.station_elev_m, d.distance_km,
    'depth' AS measure, 'cm' AS unit, n.as_of, n.dos::INT AS dos, n.depth_cm AS value, NULL::DOUBLE AS swe_mm, n.depth_cm,
    n.median, n.pct_of_median, n.percentile, n.n_seasons, n.last_season_value, d.model_height_m, d.checked_note,
    n.as_of > DATE '{ERA5_END}' AS provisional
  FROM drv d JOIN '{W}/mtn_now.parquet' n ON n.station_id = 'mtn:' || d.area_id
  WHERE d.snow_source = 'mountain_model'
  UNION ALL BY NAME
  SELECT o.area_id, 'relative_only' AS snow_source, o.below_lifts, o.station_id, o.station_name, o.station_source, o.station_elev_m,
    o.distance_km, o.measure, o.unit, o.as_of, o.dos, NULL::DOUBLE AS value, NULL::DOUBLE AS swe_mm, NULL::DOUBLE AS depth_cm,
    NULL::DOUBLE AS median, o.pct_of_median, o.percentile, o.n_seasons, NULL::DOUBLE AS last_season_value,
    NULL::DOUBLE AS model_height_m, d.checked_note, false AS provisional
  FROM '{P}/area_now.parquet' o JOIN drv d USING (area_id) WHERE d.snow_source = 'relative_only'
) TO '{C}/area_now.parquet' (FORMAT parquet);

COPY (
  SELECT * FROM '{P}/area_climatology.parquet' WHERE area_id NOT IN (SELECT area_id FROM over)
  UNION ALL BY NAME
  SELECT d.area_id, 'depth' AS measure, c.dos::INT AS dos, c.p10, c.p25, c.p50, c.p75, c.p90, c.n_seasons, c.min, c.min_season, c.max, c.max_season
  FROM drv d JOIN '{W}/mtn_climatology.parquet' c ON c.station_id = 'mtn:' || d.area_id AND c.measure = 'depth'
  WHERE d.snow_source = 'mountain_model'
  ORDER BY 1, 3
) TO '{C}/area_climatology.parquet' (FORMAT parquet, ROW_GROUP_SIZE 50000);

-- area_curve gains a provisional flag for gap-filled days
COPY (
  SELECT *, false AS provisional FROM '{P}/area_curve.parquet' WHERE area_id NOT IN (SELECT area_id FROM over)
  UNION ALL BY NAME
  SELECT x.area_id, x.season::INT AS season, x.dos::INT AS dos, x.depth_cm::DOUBLE AS value, x.date > DATE '{ERA5_END}' AS provisional
  FROM read_parquet('{W}/area_daily/*.parquet') x JOIN drv d USING (area_id)
  WHERE d.snow_source = 'mountain_model' AND x.season >= year(current_date) - (month(current_date) < 8)::INT - 1
  -- one row per dos: a leap year's 29 Feb shares 28 Feb's dos and stays only when 28 Feb has no value (seasons.one_per_dos)
  QUALIFY row_number() OVER (PARTITION BY x.area_id, x.season, x.dos ORDER BY x.depth_cm IS NULL, month(x.date) = 2 AND day(x.date) = 29) = 1
  ORDER BY 1, 2, 3
) TO '{C}/area_curve.parquet' (FORMAT parquet);

COPY (
  SELECT * FROM '{P}/area_season.parquet' WHERE area_id NOT IN (SELECT area_id FROM over)
  UNION ALL BY NAME
  SELECT d.area_id, s.season::INT AS season, s.complete, s.snow_on_dos::INT AS on_dos, s.melt_out_dos::INT AS off_dos,
    s.peak_depth_cm AS peak, s.peak_depth_date::DATE AS peak_date, NULL::DOUBLE AS total_snowfall_cm, NULL::INT AS powder_days,
    s.days_depth_ge_30 AS base_days
  FROM drv d JOIN '{W}/mtn_season.parquet' s ON s.station_id = 'mtn:' || d.area_id
  WHERE d.snow_source = 'mountain_model' AND s.complete
  ORDER BY 1, 2
) TO '{C}/area_season.parquet' (FORMAT parquet);

COPY (
  SELECT * FROM '{P}/area_analogs.parquet' WHERE area_id NOT IN (SELECT area_id FROM over)
  UNION ALL BY NAME
  SELECT d.area_id, row_number() OVER (PARTITION BY d.area_id ORDER BY a.rmse) AS rank, a.season, a.rmse, a.peak, a.peak_date, a.melt_out
  FROM drv d JOIN (SELECT station_id, unnest(analogs, recursive := true) FROM '{W}/mtn_now.parquet') a ON a.station_id = 'mtn:' || d.area_id
  WHERE d.snow_source = 'mountain_model'
  UNION ALL BY NAME
  SELECT o.area_id, o.rank, o.season, NULL AS rmse, NULL AS peak, NULL AS peak_date, NULL AS melt_out
  FROM '{P}/area_analogs.parquet' o JOIN drv d USING (area_id) WHERE d.snow_source = 'relative_only'
) TO '{C}/area_analogs.parquet' (FORMAT parquet);

COPY (
  SELECT o.* REPLACE (
      CASE WHEN d.snow_source = 'mountain_model' THEN m.p_base_ge_75cm WHEN d.snow_source = 'relative_only' THEN NULL ELSE o.p_base END AS p_base,
      CASE WHEN d.snow_source = 'mountain_model' THEN m.n_seasons_base WHEN d.snow_source = 'relative_only' THEN NULL ELSE o.n_seasons END AS n_seasons,
      CASE WHEN d.snow_source = 'mountain_model' THEN m.base_measure WHEN d.snow_source = 'relative_only' THEN NULL ELSE o.base_measure END AS base_measure)
  FROM '{P}/area_weekly_odds.parquet' o LEFT JOIN drv d USING (area_id)
  LEFT JOIN '{W}/mtn_weekly_odds.parquet' m ON m.station_id = 'mtn:' || o.area_id AND m.week_of_season = o.week_of_season
  ORDER BY 1, 2
) TO '{C}/area_weekly_odds.parquet' (FORMAT parquet);
"""


def ua_vs_normal(con, C: Path):
    """The UA areas' median, pct_of_median and percentile: the latest day against area_climatology, by the shared
    seasons.vs_normal (snow_pages.sql leaves them null)."""
    ua = con.execute(f"""SELECT n.area_id, n.value, c.p10, c.p25, c.p50, c.p75, c.p90, c.min, c.max, c.n_seasons
        FROM '{C}/area_now.parquet' n LEFT JOIN '{C}/area_climatology.parquet' c ON c.area_id = n.area_id AND c.measure = 'swe' AND c.dos = n.dos
        WHERE n.snow_source = 'ua_swe'""").df()
    vals = [SM.S.vs_normal(None if pd.isna(r["value"]) else float(r["value"]), None if pd.isna(r["p50"]) else r, "swe")
            for r in ua.to_dict("records")]
    ua["median"], ua["pct_of_median"], ua["percentile"] = [list(v) for v in zip(*vals)] if vals else ([], [], [])
    con.register("ua_now", ua[["area_id", "median", "pct_of_median", "percentile"]])
    con.execute(f"""COPY (SELECT n.* REPLACE (CASE WHEN u.area_id IS NULL THEN n.median ELSE u.median END::DOUBLE AS median,
            CASE WHEN u.area_id IS NULL THEN n.pct_of_median ELSE u.pct_of_median END::DOUBLE AS pct_of_median,
            CASE WHEN u.area_id IS NULL THEN n.percentile ELSE u.percentile END::DOUBLE AS percentile)
        FROM '{C}/area_now.parquet' n LEFT JOIN ua_now u USING (area_id)) TO '{C}/area_now.next.parquet' (FORMAT parquet)""")
    os.replace(C / "area_now.next.parquet", C / "area_now.parquet")


def run_sql(con, text):
    if os.environ.get("SNOWLINE_TODAY"):  # a pinned build day, as pipeline/app/build.sh does
        text = text.replace("current_date", f"DATE '{os.environ['SNOWLINE_TODAY']}'")
    for stmt in text.split(";\n"):
        if stmt.strip():
            con.execute(stmt)


def build_candidates(B: Path, era5_end: str):
    """Clone the base tables, run the app's snow_pages.sql there with the gated drivers, lay the model over."""
    import duckdb

    P = W / "pages" / "tables"
    C = W / "candidate"
    if P.parent.exists():
        shutil.rmtree(P.parent)
    P.parent.mkdir(parents=True)
    subprocess.run(["cp", "-c", "-R", str(B), str(P)], check=True)  # APFS clone: no extra disk
    C.mkdir(exist_ok=True)
    (W / "duckdb_tmp").mkdir(exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET threads=4; SET memory_limit='4GB'; SET temp_directory='{W}/duckdb_tmp'; SET preserve_insertion_order=false")
    run_sql(con, PAGES_DRIVER_SQL.format(B=B, W=W, WA=WORK_APP, P=P))
    sql = (SM.PKG / "pipeline" / "app" / "snow_pages.sql").read_text()
    sql = sql.replace("'data-local/tables/", f"'{P}/").replace("'data-local/work/app/", f"'{WORK_APP}/")
    run_sql(con, sql)
    con.close()
    con = duckdb.connect()  # snow_pages leaves temp tables (drv, ...) behind
    con.execute(f"SET threads=4; SET memory_limit='4GB'; SET temp_directory='{W}/duckdb_tmp'; SET preserve_insertion_order=false")
    run_sql(con, OVERLAY_SQL.format(W=W, P=P, C=C, ERA5_END=era5_end))
    ua_vs_normal(con, C)
    for f in sorted(C.glob("*.parquet")):
        log(f"candidate/{f.name}: {con.execute(f'SELECT count(*) FROM {chr(39)}{f}{chr(39)}').fetchone()[0]:,} rows")


BEFORE_AFTER = ["Niseko United", "Perisher", "Hakuba Happo One", "Kasprowy Wierch", "Szczyrk Mountain Resort", "Åre", "Thredbo Resort",
                "Valle Nevado", "The Remarkables Ski Area"]


def before_after(B: Path):
    import duckdb

    con = duckdb.connect()
    C = W / "candidate"
    rows = []
    for nm in BEFORE_AFTER:
        a = con.execute(f"""SELECT area_id, name, base_m, summit_m, hemisphere FROM '{B}/area_card.parquet'
                            WHERE (name = ? OR name ILIKE ?) AND NOT is_lost ORDER BY run_km DESC NULLS LAST LIMIT 1""",
                        [nm, nm.split(" - ")[0] + "%"]).fetchone()
        if not a:
            continue
        wk = 23 if a[4] == "south" else 27  # mid July in the south, early February in the north
        for tag, base in (("before", B), ("after", C)):
            r = con.execute(f"""
                SELECT d.snow_source, d.station_name, d.station_elev_m, n.as_of, n.value, n.median, n.percentile,
                  (SELECT median(peak) FROM '{base}/area_season.parquet' s WHERE s.area_id = d.area_id AND s.season BETWEEN 1991 AND 2020),
                  (SELECT median(base_days) FROM '{base}/area_season.parquet' s WHERE s.area_id = d.area_id AND s.season BETWEEN 1991 AND 2020),
                  (SELECT p_base FROM '{base}/area_weekly_odds.parquet' o WHERE o.area_id = d.area_id AND o.week_of_season = {wk})
                FROM '{base}/area_driver.parquet' d LEFT JOIN '{base}/area_now.parquet' n USING (area_id) WHERE d.area_id = ?""", [a[0]]).fetchone()
            if r:
                rows.append({"area": a[1], "when": tag, "base_m": a[2], "summit_m": a[3], "path": r[0], "series": r[1], "height_m": r[2],
                             "as_of": r[3], "today_cm": r[4], "normal_cm": r[5], "percentile": r[6], "median_peak": r[7],
                             "median_base_days": r[8], "p_base_week": r[9]})
    return pd.DataFrame(rows)


def md_table(df: pd.DataFrame) -> str:
    def cell(v):
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            return "-"
        if isinstance(v, (bool, np.bool_)):
            return "yes" if v else "no"
        if isinstance(v, float):
            return f"{v:.2f}" if abs(v) < 1 else f"{v:.0f}"
        return str(v)

    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(cell(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


def main():
    t0 = time.time()
    rule = json.loads(RULE.read_text())
    B = SM.TABLES
    js = json.loads((W / "params.json").read_text())
    status = json.loads((W / "met_status.json").read_text()) if (W / "met_status.json").exists() else {}
    era5_end = status.get("era5_end", js.get("met_end"))
    M = TG.areas()
    M = M[M["driver_source"] == "era5"].merge(pd.read_parquet(W / "area_class.parquet"), on="area_id")
    tab = G.table(pd.read_parquet(W / "station_scores.parquet"))
    tab.to_parquet(W / "scores_region.parquet", index=False)
    import duckdb

    con = duckdb.connect()
    scores = pd.read_parquet(W / "station_scores.parquet")
    if rule["version"] >= 2:
        choices = region_choices(tab, rule)
        if rule.get("max_station_distance_km"):
            M = M.reset_index(drop=True)
            M["check_stations"] = nearby_counts(M, scores, B, rule["max_station_distance_km"])
        else:
            M["check_stations"] = np.nan
        dec = decide_v2(M, choices, tier4(con, B), rule)
    else:
        choices = None
        dec = decide_v1(M, tab)
    dec["model_height_m"] = dec["target_m"]
    out = dec[["area_id", "name", "country", "ski_region", "gate_region", "climate_class", "perennial", "snow_path", "gate_basis",
               "checked_note", "t4_station_id", "model_height_m", "cell_elev_m", "base_m", "summit_m", "era5_cell", "check_stations"]]
    out.to_parquet(W / "area_gate.parquet", index=False)
    if choices is not None:
        # the rule and the headline scores ride along on every row, so the app's About page reads them from data
        allr = tab[tab["key"] == "all"].iloc[0]
        choices = choices.assign(
            rule_version=rule["version"], min_held_out_stations=rule["min_held_out_stations"],
            max_abs_median_peak_bias_cm=rule["max_abs_median_peak_bias_cm"], max_p_base_error=rule["max_p_base_error"],
            rank_tolerance=rule.get("rank_tolerance"), max_station_distance_km=rule.get("max_station_distance_km"),
            min_nearby_stations=rule.get("min_nearby_stations"), all_n=int(allr["n"]), all_p_base_model=allr["p_base_model"],
            all_p_base_raw=allr["p_base_raw"], **{k: float(v) for k, v in js["params"].items()},
            era5_end=pd.to_datetime(era5_end), gap_end=pd.to_datetime(status.get("gap_end")),
            areas_model=choices["gate_region"].map(out[out["snow_path"] == "mountain_model"]["gate_region"].value_counts()).fillna(0).astype(int),
            areas_checked_raw=choices["gate_region"].map(out[out["snow_path"] == "era5_checked"]["gate_region"].value_counts()).fillna(0).astype(int))
        choices.to_parquet(W / "gate_regions.parquet", index=False)
    build_candidates(B, era5_end)
    paths = ["mountain_model", "era5_checked", "station_below_lifts", "relative_only"]
    counts = pd.crosstab(out["gate_region"], out["snow_path"]).reindex(columns=paths, fill_value=0)
    counts.insert(0, "areas", counts.sum(axis=1))
    counts = counts.sort_values("areas", ascending=False).reset_index()
    ba = before_after(B)
    ba.to_parquet(W / "before_after.parquet", index=False)
    tot = out["snow_path"].value_counts().reindex(paths, fill_value=0)
    extra = [f"## The gate (rule version {rule['version']}, gate_rule.json)", ""]
    if choices is not None:
        c = choices.copy()
        for k in ("p_base_model", "p_base_raw"):
            c[k] = (100 * c[k]).round(1)
        extra += ["Per gate region: held-out stations, each source's p_base error (points) and median peak bias (cm), "
                  "whether it passes (|bias| <= 35 cm and p_base error <= 15 points), and the choice.", "",
                  md_table(c[["gate_region", "n", "n_depth", "p_base_model", "peak_bias_model", "model_ok", "p_base_raw",
                              "peak_bias_raw", "raw_ok", "checked", "choice"]]), ""]
    extra += [f"Model areas: {len(out)}; " + ", ".join(f"{k} {v}" for k, v in tot.items()) + ".", "",
              md_table(counts), "",
              "## Before and after (before = data-local/tables as the app reads it now; after = the candidate tables)", "",
              "Week: early February in the north (week 27), mid July in the south (own week 23).", "", md_table(ba)]
    md = G.markdown(tab, js["params"], js.get("folds", {}), None, "\n".join(extra))
    (W / "score_report.md").write_text(md)
    log(f"gate done in {time.time() - t0:.0f}s: " + json.dumps(tot.to_dict()))


if __name__ == "__main__":
    main()
