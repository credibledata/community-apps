# Snowline: snow and skiing around the world

A community data app on Credible. Every ski area's terrain, today's snow against its own normal, the odds of a
skiable base and of a powder day by week, and sixty winters of snow cover.

Pages: Today (the globe), Where to go (the week planner, `#/plan`), a page per ski area (`#/area/<id>`), This
season, Sixty winters, The mountains, Records, About. Every number comes from a named query in `index.malloy`; each
query reads a page-shaped table, a source in `model/` that Credible materializes from the input tables.

## What publishes

`publisher.json`, `index.malloy`, `model/` (the page tables as Malloy sources, each `#(materialize)`, rebuilt by
Credible every day at 09:30 UTC: `materialization.schedule` in `publisher.json`), `tables.malloy` (the input tables
in the `community` database: the daily inputs in the schema `snow_and_skiing`, the rest prefixed
`snow_and_skiing__`), `public/` (the built app), and the daily-refresh workflow: `workflows/daily-refresh/` and its skill set `skill_sets/refresh/`, and `pipeline/` without the ski builder,
which the workflow's job runs. Everything else is local tooling and stays out (`.credignore`).

## Load the tables (before a merge)

Merging publishes the package, and the model reads the `community` database, so the input tables load first, by a
person. The nine daily inputs (`tooling/tables.txt` lists each with its key) load keyed, each row stamped with
`built_at` (the full refresh's day) and `removed` false, so the daily refresh can append versions to them; the rest
load whole:

1. `tooling/refresh.sh` (or a recent run of it) so `data-local/tables` holds the inputs, the gate's included.
2. `tooling/load_tables.sh plan`: writes the files and lists each table, its rows and size; loads nothing.
3. `tooling/load_tables.sh first` the first time (it skips a table already loaded with the same rows), or
   `tooling/load_tables.sh refresh` after a later refresh (it refuses a whole table that would lose more than a
   tenth of its rows; a keyed table is replaced too, which drops the versions the daily refresh appended).
4. `tooling/load_tables.sh verify`: each table's rows on Credible against the files.

`CRED` is the CLI with table commands pointed at community / community-apps on production (default
`npx -y @credibledata/cred-cli@0.0.113`).

## Two ways the tables refresh

**A person's full refresh, yearly or as needed.** `tooling/refresh.sh`, then `tooling/load_tables.sh` (above). It
builds every input from full history and replaces each one whole, so each daily input is back to one row per key. It
is the only path that changes the normals, the analogs, the gate and the inputs that are not daily, and the only one
that deletes stored rows.

**The `daily-refresh` workflow, on Credible's agent computer.** A run checks first and spends nothing if a check
fails: Python, uv, disk, a `daily_*` query on the computer's own Publisher, and egress to every source.
It then starts a job, `skill_sets/refresh/snow-refresh/assets/box/daily_job.sh`, with a 60-minute deadline (a cold run
takes about 9 minutes). The job installs Python 3.12 and the pinned libraries, runs `pipeline/daily/run.py` for the
day (this season's readings, today against normal per series, the run's day), compares each input with the newest
stored version of every key and writes only the rows to add: new or changed rows, and a row with `removed` true for a
series that stopped reporting, all stamped with the run's `built_at`. It checks every file and writes a load plan.
The run appends each file to `community` as `snow_and_skiing.<name>`, `snow_run` last, because its day is the model's
today. Every row has a key no stored row has (the table's key and `built_at`), so no stored row ever changes, and the
model reads the newest version of each key that is not removed; the 09:30 rebuild turns the day's inputs into pages
(the job's schedule is 08:00). A failed job
loads nothing, and a failed or refused load stops the loads after it. A rerun of a day adds only what changed since
the last run; a run for a day before the stored one is refused. What it cannot do:

- Change or delete a stored row. Each run adds rows; a person's refresh compacts.
- The normals, the analogs, the gate and every input that is not daily change only with a person's refresh.
- The first keyed load of each table (`tooling/load_tables.sh first`) and the schedule are a person's. A run never
  replaces or deletes a table.

The job runs the package's own `pipeline/`, which publishes for it (all but the ski builder), copied from the
package mount into its directory. After a change to the daily pipeline, rerun the gate before publishing.

## The daily refresh

`pipeline/daily/run.py OUT` builds today's rows of the daily inputs in a tree whose `data-local` starts empty: it
reads the published tables back through a Publisher (`SNOWLINE_PUBLISHER`, `SNOWLINE_ENVIRONMENT`), fetches this
season from the public sources with the full refresh's own fetchers, builds the day's inputs into `OUT/built` and
writes the rows to add, one Parquet per table that changed, and `manifest.json` into OUT. A failed step writes
nothing. `SNOWLINE_TODAY` pins the day. `tooling/daily_check.py FULL_TABLES OUT` is its equality gate: every daily
input's rows for this season against a full refresh for the same day (`tooling/refresh.sh --no-write`), key by key
and column by column. `tooling/append_check.py` checks the appends: `rows` that a run's files add only keys a store
does not hold, `view` that the model's reading of a store of versions equals a full refresh. The person's full
refresh stays the yearly path: it builds every input from full history, the normals and analogs included.

## Local work

- Data: the builders' Python pipelines (`pipeline/ski`, `pipeline/na`, `pipeline/global`) write Parquet into
  `data-local/tables/`, documented in `design/tables-*.md`; `pipeline/app/inputs.py` writes the few inputs no builder
  writes as they load. The join and page tables are the model's (`model/*.malloy`, one file per old SQL file):
  `node tooling/build_tables.mjs OUT [name ...]` builds them locally as Parquet, and `tooling/port_check.py BUILT REF`
  compares two folders of them key by key and column by column.
- Which input tables the model reads: `tooling/tables.txt`. `tooling/gen_tables.sh` writes `tables.malloy` and its
  local twin `tables.local.malloy` from it, and stops without writing either if a listed table is missing.
- Refresh: `tooling/refresh.sh` brings every source up to date, rebuilds the inputs (the mountain model's gate
  included) in a staging copy, builds the pages with the model to check them (into `data-local/work/pages`) and writes
  `data-local/tables`; it refuses to write if any area page still holds the ungated raw-cell path. `--no-write` stops
  before the write; `--no-mountain` leaves the gate out and never writes.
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
