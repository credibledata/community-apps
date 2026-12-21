# Snowline: snow and skiing around the world

A community data app on Credible. Every ski area's terrain, today's snow against its own normal, the odds of a
skiable base and of a powder day by week, and sixty winters of snow cover.

Pages: Today (the globe), Where to go (the week planner, `#/plan`), a page per ski area (`#/area/<id>`), This
season, Sixty winters, The mountains, Records, About. Every number comes from a named query in `index.malloy`; each
query reads a page-shaped table.

## What publishes

`publisher.json`, `index.malloy`, `tables.malloy` (the tables in the `community` database: the daily tables in the
schema `snow_and_skiing`, the rest prefixed `snow_and_skiing__`), `public/` (the built app), and the daily-refresh
workflow: `workflows/daily-refresh/` and its skill set `skill_sets/refresh/`, and `pipeline/` without the ski builder,
which the workflow's job runs. Everything else is local tooling the app never reads. `cred publish` leaves it out
(`.credignore`); a merge into `main` publishes every committed file, so there it rides along unused.

## Load the tables (before a merge)

Merging publishes the package, and every named query reads the `community` database, so the 40 tables load first,
by a person. The twelve daily tables (`tooling/tables.txt` lists each with its key) load keyed, each row stamped with
`built_at` (the full refresh's day) and `removed` false, so the daily refresh can append versions to them; the rest
load whole:

1. `tooling/refresh.sh` (or a recent run of it) so `data-local/tables` holds the gated tables.
2. `tooling/load_tables.sh plan`: writes the files and lists each table, its rows and size; loads nothing.
3. `tooling/load_tables.sh first` the first time (it skips a table already loaded with the same rows), or
   `tooling/load_tables.sh refresh` after a later refresh (it refuses a whole table that would lose more than a
   tenth of its rows; a keyed table is replaced too, which drops the versions the daily refresh appended).
4. `tooling/load_tables.sh verify`: each table's rows on Credible against the files.

`CRED` is the CLI with table commands pointed at community / community-apps on production (default
`npx -y @credibledata/cred-cli@0.0.113`).

## Two ways the tables refresh

**A person's full refresh, yearly or as needed.** `tooling/refresh.sh`, then `tooling/load_tables.sh` (above). It
builds every table from full history and replaces each one whole, so each daily table is back to one row per key. It
is the only path that changes the normals, the analogs and the tables that are not daily, and the only one that
deletes stored rows.

**The `daily-refresh` workflow, on Credible's agent computer.** A run checks first and spends nothing if a check
fails: Python, uv, the DuckDB CLI, disk, a `daily_*` query on the computer's own Publisher, and egress to PyPI. A
source host that does not answer is only a warning: a source whose fetch or build fails, after one retry, is held, and
its stations and areas keep their stored rows while the rest load. More than a third of the sources failing at once
stops the run.
It then starts a job, `skill_sets/refresh/snow-refresh/assets/box/daily_job.sh`, with a 60-minute deadline (a cold run
takes about 9 minutes). The job installs Python 3.12 and the pinned libraries, runs `pipeline/daily/run.py` for the
day, compares each table with the newest stored version of every key and writes only the rows to add: new or changed
rows, and a row with `removed` true for a key that left the table, all stamped with the run's `built_at`. It checks
every file and writes a load plan. The run appends each file to `community` as `snow_and_skiing.<name>`, `area_now`
last, because the app dates itself from it. Every row has a key no stored row has (the table's key and `built_at`),
so no stored row ever changes, and the pages read the newest version of each key that is not removed. A failed job
loads nothing, and a failed or refused load stops the loads after it. A rerun of a day adds only what changed since
the last run; a run for a day before the stored one is refused. What it cannot do:

- Change or delete a stored row. Each run adds rows; a person's refresh compacts.
- The normals, the analogs and every table that is not daily change only with a person's refresh.
- The first keyed load of each table (`tooling/load_tables.sh first`) and the schedule are a person's. A run never
  replaces or deletes a table.

The job runs the package's own `pipeline/`, which publishes for it, copied from the
package mount into its directory. After a change to the daily pipeline, rerun the gate before publishing.

## The daily refresh

`pipeline/daily/run.py OUT` rebuilds this winter's rows of the daily tables in a tree whose `data-local` starts empty:
it reads the published tables back through a Publisher (`SNOWLINE_PUBLISHER`, `SNOWLINE_ENVIRONMENT`; by default
Credible's API at `$CREDIBLE_DATA_URL` with `$CREDIBLE_TOKEN`, environment `community-apps`), fetches this
season from the public sources with the full refresh's own fetchers, builds the day's tables into `OUT/built` and
writes the rows to add, one Parquet per table that changed, and `manifest.json` into OUT. A failed step writes
nothing. `SNOWLINE_TODAY` pins the day. `tooling/daily_check.py FULL_TABLES OUT` is its equality gate: every daily
table's rows for this winter against a full refresh for the same day (`tooling/refresh.sh --no-write`), key by key
and column by column. `tooling/append_check.py` checks the appends: `rows` that a run's files add only keys a store
does not hold, `view` that the pages' reading of a store of versions equals a full refresh.
`tooling/readback_check.py` checks the read-back against a stand-in Publisher: a query refused for memory is asked
again, and the curves are asked for 25 days of season at a time. `tooling/snotel_check.py` checks that a SNOTEL
answer that is not the report is asked for again. The person's full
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
