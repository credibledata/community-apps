# Pipeline

Scripts that fetch public data and shape it into the tables the model reads. Each area has its own folder and
writes Parquet files to `data-local/tables/`; raw downloads go to `data-local/raw/<source>/`. Neither folder enters
git. The tables are loaded into Credible's `community` database as `where_to_live__<table>`.

Run with the package's venv, from the package root: `pipeline/.venv/bin/python -I pipeline/<area>/<script>.py`.

## Rules every table follows

- **One county list.** `data-local/tables/counties.parquet` (from `pipeline/counties/build_counties.py`) is the
  master: the Census 2024 Gazetteer's 3,144 counties and equivalents in the 50 states and DC. Connecticut is its 9
  planning regions (09110 to 09190), Alaska has the 2019 split (02063 Chugach, 02066 Copper River). Puerto Rico is
  left out. Every county-grain table is keyed by `fips`, a 5-character string with leading zeros, and holds only
  fips from the master.
- **Coverage is checked, not assumed.** Every build script ends by printing how many master counties have a value
  for each main column, and exits non-zero when coverage is below what the source should give. A source that uses
  older county codes (Connecticut's 8 old counties 09001 to 09015, Alaska's 02261 Valdez-Cordova, NOAA's own state
  codes) is translated to the master's set in the script, and the script says how.
- **Missing stays missing.** No value is null, never zero or a guess. A column that is an estimate from neighbours or
  stations says so in its name or its doc.
- **Columns** are snake_case with the unit in the name where there is one: `july_high_f`, `median_rent_usd`,
  `days_over_90f`, `dist_airport_mi`, `share_remote_work` (0 to 1).
- **Each area documents its tables** in `pipeline/<area>/TABLES.md`: for each table, its grain and key, each column
  with its meaning, unit and source field, the source's name, publisher, URL, vintage, stated terms and the credit
  line to show, coverage numbers, and every choice the script made (crosswalks, apportioning, cutoffs).
- **Polite fetching.** A plain User-Agent `community-apps-where-to-live`, one request at a time per host, cached
  in `data-local/raw` so a rerun does not download again. No logins, no keys, no getting around a site that refuses
  scripts: report it instead.
