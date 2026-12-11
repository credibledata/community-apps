"""Shape nflverse schedules into one row per regular-season game of the current season.

Reads:  <raw>/nv_games.parquet (nflverse-data `schedules` release, CC BY 4.0)
Writes: <out>/games.parquet, 272 rows: game_id, week, gameday, away/home team and score, location,
        result (home margin, blank until played), overtime, div_game, spread_line (home favoured by),
        built_at ($BUILT_AT, the run's start in UTC)
Run: python3 -I pipeline/shape_games.py /tmp/raw /tmp/shaped
"""
import os
import sys
import duckdb

raw, out = sys.argv[1], sys.argv[2]
built_at = os.environ.get("BUILT_AT") or duckdb.sql("select strftime(now() at time zone 'UTC', '%Y-%m-%dT%H:%M:%S')").fetchone()[0]
duckdb.sql(f"""
copy (
  select game_id, season, week, cast(gameday as date) as gameday, weekday, gametime,
         away_team, home_team, away_score, home_score, location, result, overtime,
         div_game = 1 as div_game, spread_line, stadium,
         timestamp '{built_at}' as built_at
  from '{raw}/nv_games.parquet' where season = 2026 and game_type = 'REG'
  order by gameday, game_id
) to '{out}/games.parquet'""")
print(duckdb.sql(f"select count(*), count(result) from '{out}/games.parquet'"))
