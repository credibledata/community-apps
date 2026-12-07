#!/usr/bin/env bash
# Write tables.malloy (prod: the community database) and tables.local.malloy (local Parquet) from the list of tables
# the named queries read, kept in tooling/tables.txt, one name per line. A table listed with a key is one the daily
# refresh merges into: prod reads it as snow_and_skiing.<name>; the rest as snow_and_skiing__<name>. Every listed table
# must exist in data-local/tables: a missing one is an error, and neither file is touched (index.malloy reads every
# table, so a dropped one would break the whole model).
set -euo pipefail
cd "$(dirname "$0")/.."
prod="// The tables the published package reads, in Credible's community database: exactly the tables index.malloy reads.
// The daily refresh merges rows into the keyed tables in the schema snow_and_skiing; the rest are prefixed
// snow_and_skiing__. Local tooling reads tables.local.malloy in its place. Written by tooling/gen_tables.sh."
local="// Local twin of tables.malloy: the same tables as Parquet in data-local/tables. Never publishes (.credignore).
// Written by tooling/gen_tables.sh."
missing=""
while read -r t key; do
  if [ -f "data-local/tables/$t.parquet" ]; then loc="data-local/tables/$t.parquet"
  elif [ -d "data-local/tables/$t" ]; then loc="data-local/tables/$t/*.parquet"
  else missing="$missing $t"; continue; fi
  name="snow_and_skiing__${t}"; [ -n "$key" ] && name="snow_and_skiing.${t}"
  prod="$prod
source: ${t}_t is community.table('${name}')"
  local="$local
source: ${t}_t is duckdb.table('$loc')"
done < <(grep -v '^#' tooling/tables.txt | sort -u)
if [ -n "$missing" ]; then
  echo "gen_tables: missing in data-local/tables:$missing; tables.malloy and tables.local.malloy left as they were" >&2
  exit 1
fi
printf '%s\n' "$prod" > tables.malloy
printf '%s\n' "$local" > tables.local.malloy
