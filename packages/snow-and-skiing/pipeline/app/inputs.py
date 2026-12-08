"""The Malloy model's input tables that no builder writes as they load: run after the builders and the mountain
model's gate (tooling/refresh.sh), into SNOWLINE_TABLES (default data-local/tables).

  python -I pipeline/app/inputs.py

- series_now: today against normal at every station (station_now), ERA5-Land cell (cell_now) and mountain-model area
  (mtn_now), one row per series, without the analogs lists.
- station_daily_history, station_daily_recent: every station reading, split at 1 August of the northern season
  before the run's: the history loads whole (a keyed load refuses that many rows); the recent part, this season and
  last, loads keyed, and the daily refresh appends to it.
- ua_swe_area_daily_history, ua_swe_area_daily_recent: the UA cell's days, split the same way (a build reading every
  stored version of 11M days runs out of memory).
- series_analogs: those lists, one row per series and analog season, with its place in the list (pos).
- area_gate, mtn_climatology, mtn_season, mtn_weekly_odds: the gate's choice per model area and the model's tables,
  from data-local/work/mountain (SNOWLINE_WORK_MOUNTAIN); mountain_gate: the gate's scores by region. With
  SNOWLINE_UNGATED=1 (tooling/refresh.sh --no-mountain) area_gate is empty: every model area shows its raw cell.
- mtn_daily, cell_daily_recent: the mountain model's and the ERA5-Land cells' daily depth from 1 February of the
  year of the split, the start of last southern season (the curves read this season and last, nothing older).
- snow_run: the run's day (SNOWLINE_TODAY, else today), the model's last ERA5 day, ERA5-Land's last day and the IFS
  gap fill's last day. The model's "today" is the newest run's day.
- credits_list: pipeline/app/credits.txt.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

import duckdb

PKG = Path(__file__).resolve().parents[2]
T = Path(os.environ.get("SNOWLINE_TABLES", PKG / "data-local" / "tables"))
W = Path(os.environ.get("SNOWLINE_WORK_MOUNTAIN", PKG / "data-local" / "work" / "mountain"))
NOW_COLS = "station_id, as_of, dos, measure, swe_mm, depth_cm, median, pct_of_median, percentile, n_seasons, last_season_value"


def main():
    con = duckdb.connect()
    con.execute(f"SET threads=3; SET memory_limit='3GB'; SET temp_directory='{PKG}/data-local/work/duckdb-tmp'")
    for f in ("area_gate", "mtn_climatology", "mtn_season", "mtn_weekly_odds"):
        shutil.copyfile(W / f"{f}.parquet", T / f"{f}.parquet")
    if os.environ.get("SNOWLINE_UNGATED") == "1":
        con.execute(f"COPY (SELECT * FROM '{W}/area_gate.parquet' WHERE false) TO '{T}/area_gate.parquet' (FORMAT parquet)")
    shutil.copyfile(W / "gate_regions.parquet", T / "mountain_gate.parquet")
    nows = f"read_parquet(['{T}/station_now/*.parquet', '{T}/cell_now.parquet', '{W}/mtn_now.parquet'], union_by_name=true)"
    con.execute(f"COPY (SELECT {NOW_COLS} FROM {nows} ORDER BY station_id) TO '{T}/series_now.parquet' (FORMAT parquet)")
    con.execute(f"""COPY (SELECT station_id, pos, a.season, a.rmse, a.peak, a.peak_date, a.melt_out
        FROM (SELECT station_id, unnest(analogs) AS a, generate_subscripts(analogs, 1) AS pos FROM {nows}) ORDER BY station_id, pos)
        TO '{T}/series_analogs.parquet' (FORMAT parquet)""")
    status = json.loads((W / "met_status.json").read_text())
    day = os.environ.get("SNOWLINE_TODAY") or dt.date.today().isoformat()
    d = dt.date.fromisoformat(day)
    split = dt.date(d.year - (1 if d.month < 8 else 0) - 1, 8, 1)  # the start of last northern season
    since = dt.date(split.year, 2, 1)  # the start of last southern season
    con.execute(f"""COPY (SELECT * FROM read_parquet('{W}/area_daily/*.parquet') WHERE date >= DATE '{since}'
        ORDER BY area_id, date) TO '{T}/mtn_daily.parquet' (FORMAT parquet)""")
    con.execute(f"""COPY (SELECT * FROM '{T}/cell_daily/2020s.parquet' WHERE date >= DATE '{since}')
        TO '{T}/cell_daily_recent.parquet' (FORMAT parquet)""")
    sd = f"read_parquet('{T}/station_daily/*.parquet', union_by_name=true)"
    con.execute(f"COPY (SELECT * FROM {sd} WHERE date < DATE '{split}') TO '{T}/station_daily_history.parquet' (FORMAT parquet)")
    con.execute(f"COPY (SELECT * FROM {sd} WHERE date >= DATE '{split}') TO '{T}/station_daily_recent.parquet' (FORMAT parquet)")
    ua = f"'{T}/ua_swe_area_daily.parquet'"
    con.execute(f"COPY (SELECT * FROM {ua} WHERE date < DATE '{split}') TO '{T}/ua_swe_area_daily_history.parquet' (FORMAT parquet)")
    con.execute(f"COPY (SELECT * FROM {ua} WHERE date >= DATE '{split}') TO '{T}/ua_swe_area_daily_recent.parquet' (FORMAT parquet)")
    con.execute(f"""COPY (SELECT DATE '{day}' AS day, DATE '{status['era5_end']}' AS era5_end,
        (SELECT max(data_through) FROM '{T}/cells.parquet') AS era5_land_through,
        (SELECT max(gap_end) FROM '{T}/mountain_gate.parquet') AS gap_end) TO '{T}/snow_run.parquet' (FORMAT parquet)""")
    con.execute(f"""COPY (SELECT * FROM read_csv('{PKG}/pipeline/app/credits.txt', header=true, all_varchar=true, quote='"'))
        TO '{T}/credits_list.parquet' (FORMAT parquet)""")
    for f in ("series_now", "series_analogs", "mtn_daily", "cell_daily_recent", "station_daily_history", "station_daily_recent",
              "ua_swe_area_daily_history", "ua_swe_area_daily_recent", "snow_run", "credits_list"):
        print(f, con.execute(f"SELECT count(*) FROM '{T}/{f}.parquet'").fetchone()[0], "rows", flush=True)


if __name__ == "__main__":
    main()
