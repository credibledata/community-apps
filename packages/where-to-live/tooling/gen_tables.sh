#!/usr/bin/env bash
# Write tables.malloy (prod: Credible's community database) and its local twin tables.local.malloy (Parquet in
# data-local/tables) from tooling/tables.txt, one table name per line. Every listed table must exist in
# data-local/tables; a missing one is an error and neither file is touched, since index.malloy reads every table.
set -euo pipefail
cd "$(dirname "$0")/.."
prod="// The tables the published package reads, in Credible's community database, as where_to_live__<name>.
// Local tooling reads tables.local.malloy in its place. Written by tooling/gen_tables.sh from tooling/tables.txt."
local="// Local twin of tables.malloy: the same tables as Parquet in data-local/tables. Never publishes (.credignore).
// Written by tooling/gen_tables.sh."
missing=""
while read -r t; do
  [ -n "$t" ] || continue
  case "$t" in \#*) continue ;; esac
  if [ ! -f "data-local/tables/$t.parquet" ]; then missing="$missing $t"; continue; fi
  prod="$prod
source: ${t}_t is community.table('where_to_live__${t}')"
  local="$local
source: ${t}_t is duckdb.table('data-local/tables/${t}.parquet')"
done < tooling/tables.txt
if [ -n "$missing" ]; then echo "missing in data-local/tables:$missing" >&2; exit 1; fi
printf '%s\n' "$prod" > tables.malloy
printf '%s\n' "$local" > tables.local.malloy
echo "wrote tables.malloy and tables.local.malloy ($(grep -c '^source:' tables.malloy) tables)"
