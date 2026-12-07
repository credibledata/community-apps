# Snowline: snow and skiing around the world

A community data app on Credible. Every ski area's terrain, today's snow against its own normal, the odds of a
skiable base and of a powder day by week, and sixty winters of snow cover.

Pages: Today (the globe), Where to go (the week planner, `#/plan`), a page per ski area (`#/area/<id>`), This
season, Sixty winters, The mountains, Records, About. Every number comes from a named query in `index.malloy`; each
query reads a page-shaped table.

## What publishes

`publisher.json`, `index.malloy`, `tables.malloy` (the tables in the `community` database: the daily tables in the
schema `snow_and_skiing`, the rest prefixed `snow_and_skiing__`), `public/` (the built app), and the daily-refresh
workflow: `workflows/daily-refresh/` and its skill set `skill_sets/refresh/`, which carries its own copy of the daily
pipeline. Everything else is local tooling and stays out (`.credignore`).

## Load the tables (before a merge)

Merging publishes the package, and every named query reads the `community` database, so the 40 tables load first,
by a person. The twelve daily tables (`tooling/tables.txt` lists each with its key) load keyed, so the daily refresh
can merge rows into them; the rest load whole:

1. `tooling/refresh.sh` (or a recent run of it) so `data-local/tables` holds the gated tables.
2. `tooling/load_tables.sh plan`: writes the files and lists each table, its rows and size; loads nothing.
3. `tooling/load_tables.sh first` the first time (it skips a table already loaded with the same rows), or
   `tooling/load_tables.sh refresh` after a later refresh (it refuses a table that would lose more than a tenth of
   its rows).
4. `tooling/load_tables.sh verify`: each table's rows on Credible against the files.

`CRED` is the CLI with table commands pointed at community / community-apps on production (default
`npx -y @credibledata/cred-cli@0.0.113`).

## Two ways the tables refresh

**A person's full refresh, yearly or as needed.** `tooling/refresh.sh`, then `tooling/load_tables.sh` (above). It
builds every table from full history and replaces each one whole. It is the only path that changes the normals, the
analogs and the tables that are not daily, and the only one that removes rows.

**The `daily-refresh` workflow, on Credible's agent computer.** A run checks first and spends nothing if a check
fails: Python, uv, the DuckDB CLI, disk, a `daily_*` query on the computer's own Publisher, and egress to every source.
It then starts a job, `skill_sets/refresh/snow-refresh/assets/box/daily_job.sh`, with a 60-minute deadline (a cold run
takes about 9 minutes). The job installs Python 3.12 and the pinned libraries, runs `pipeline/daily/run.py` for the
day, checks every file's key and writes a load plan. The run merges each daily table into `community` as
`snow_and_skiing.<name>` by its key, `area_now` last, because the app dates itself from it. A failed job loads
nothing, and a failed merge stops the loads after it. What it cannot do:

- A merge never deletes. An area or station that leaves the set keeps its last rows until a person's refresh.
- The normals, the analogs and every table that is not daily change only with a person's refresh.
- The first keyed load of each table (`tooling/load_tables.sh first`) and the schedule are a person's. A run never
  replaces or deletes a table.

The skill set carries a copy of exactly the pipeline files the job runs. `python3 -I tooling/skill_assets.py` copies
them, and `tooling/daily_check.py` fails while the copy differs from `pipeline/`, so after a change to the daily
pipeline copy it and rerun the gate before publishing.

## The daily refresh

`pipeline/daily/run.py OUT` rebuilds this winter's rows of the daily tables in a tree whose `data-local` starts empty:
it reads the published tables back through a Publisher (`SNOWLINE_PUBLISHER`, `SNOWLINE_ENVIRONMENT`), fetches this
season from the public sources with the full refresh's own fetchers, and writes one Parquet per table and
`manifest.json` (table, key, file, rows) into OUT. A failed step writes nothing. `SNOWLINE_TODAY` pins the day.
`tooling/daily_check.py FULL_TABLES OUT` is its equality gate: every daily table's rows for this winter against a
full refresh for the same day (`tooling/refresh.sh --no-write`), key by key and column by column. The person's full
refresh stays the yearly path: it builds every table from full history, the normals and analogs included.

## Local work

- Data: the builders' Python pipelines (`pipeline/ski`, `pipeline/na`, `pipeline/global`) write Parquet into
  `data-local/tables/`, documented in `design/tables-*.md`. The app's join and page tables come from
  `pipeline/app/build.sh` (DuckDB SQL; each file names the tables it needs and is skipped until they land).
- Which tables the queries read: `tooling/tables.txt`. `tooling/gen_tables.sh` writes `tables.malloy` and its local
  twin `tables.local.malloy` from it, and stops without writing either if a listed table is missing.
- Refresh: `tooling/refresh.sh` brings every source up to date, rebuilds the tables (the mountain model's gate
  included) in a staging copy and writes `data-local/tables`; it refuses to write if any area table still holds the
  ungated raw-cell path. `--no-write` stops before the write; `--no-mountain` leaves the gate out and never writes.
- App: Preact, d3 and Vite in `app/`, built into `public/` (`npm run build`).
- Serve: `tooling/serve.sh` stages the published file set with local tables and runs Publisher 0.18.9 (Node 24 or
  newer) on http://localhost:4320/environments/community-apps/packages/snow-and-skiing/index.html.
  `tooling/restage.sh` rebuilds and restages for the running Publisher.
- Checks: `node tooling/run_queries.mjs` runs every named query and times it; `node tooling/app_checks.mjs` walks
  every page at phone and desktop width, light and dark, and reports console errors, overlapping labels, empty
  charts, slow queries and units from the other system (`--units=us,metric` walks both; US is the default), with
  screenshots in `tooling/out/shots`.
- Maps: `tooling/build_maps.mjs` writes the 1:50m world and the US and Canada state lines; `tooling/build_fine_land.mjs`
  writes one 1:10m outline per country for the planner map, from Natural Earth's admin-1 file.
