# Snowline: snow and skiing around the world

A community data app on Credible. Every ski area's terrain, today's snow against its own normal, the odds of a
skiable base and of a powder day by week, and sixty winters of snow cover.

Pages: Today (the globe), Where to go (the week planner, `#/plan`), a page per ski area (`#/area/<id>`), This
season, Sixty winters, The mountains, Records, About. Every number comes from a named query in `index.malloy`; each
query reads a page-shaped table.

## What publishes

`publisher.json`, `index.malloy`, `tables.malloy` (the tables in the `community` database, prefixed
`snow_and_skiing__`) and `public/` (the built app). Everything else is local tooling and stays out (`.credignore`).

## Local work

- Data: the builders' Python pipelines (`pipeline/ski`, `pipeline/na`, `pipeline/global`) write Parquet into
  `data-local/tables/`, documented in `design/tables-*.md`. The app's join and page tables come from
  `pipeline/app/build.sh` (DuckDB SQL; each file names the tables it needs and is skipped until they land).
- Which tables the queries read: `tooling/tables.txt`. `tooling/gen_tables.sh` writes `tables.malloy` and its local
  twin `tables.local.malloy` from it, leaving out any table not built yet.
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
