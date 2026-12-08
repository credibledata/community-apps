#!/usr/bin/env bash
# Write tables.malloy (prod: the community database) and tables.local.malloy (local Parquet) from the list of input
# tables the model reads, kept in tooling/tables.txt, one name per line. A table listed with a key is one the daily
# refresh appends to: prod reads it as snow_and_skiing.<name>; the rest as snow_and_skiing__<name>. Every listed table
# must exist in data-local/tables (SNOWLINE_TABLES points at another copy): a missing one is an error, and neither
# file is touched (the model reads every table, so a dropped one would break it).
#
# A keyed table holds versions: every row carries built_at (when the run that wrote it was built) and removed (true
# on a row that says its key left the table), and is stored by its key plus built_at. Three sources read it:
# <name>_versions (every row), <name>_newest (each key's newest version, removed ones included) and <name>_t (the
# newest versions that are not removed, with the table's own columns only), so the model reads <name>_t.
# Locally a keyed table is either a Parquet file or folder as tooling/refresh.sh writes it, which has no version
# columns and one row per key (the twin gives every row built_at at 00:00 UTC of the day the file was written, as
# tooling/load_tables.sh stamps it, and removed false, and reads the file itself as <name>_t), or a folder of Parquet
# files that carry them (a test store of appended versions). A folder whose files differ in columns is read by name.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
prod="// The input tables the model reads, in Credible's community database; model/ builds the page tables from them.
// The daily refresh appends versions to the keyed tables in the schema snow_and_skiing; each row carries built_at
// and removed, and the model reads the newest version of each key that is not removed (<name>_t). The rest are
// prefixed snow_and_skiing__. Local tooling reads tables.local.malloy in its place. Written by tooling/gen_tables.sh."
local="// Local twin of tables.malloy: the same tables as Parquet in data-local/tables. Never publishes (.credignore).
// Written by tooling/gen_tables.sh."
missing=""
# versions SOURCE_NAME KEY COLUMNS: the newest-version sources of a keyed table over <name>_versions
versions() {
  local t=$1 key=$2 cols=$3 on="" by="" k
  for k in ${key//,/ }; do on="$on\`$k\` = newest.\`$k\` and "; by="$by, \`$k\`"; done
  # each filter sits in a query stage, not in an extend: Publisher checks a where: a source inherits as a row filter
  printf '%s\n' "source: ${t}_latest is ${t}_versions -> { group_by: ${by#, }; aggregate: built_at is max(built_at) }
source: ${t}_newest is ${t}_versions extend {
  join_one: newest is ${t}_latest on ${on}built_at = newest.built_at
} -> { where: newest.built_at is not null; select: * }
source: ${t}_t is ${t}_versions extend {
  join_one: newest is ${t}_latest on ${on}built_at = newest.built_at
} -> { where: newest.built_at is not null and not removed; select: $cols }"
}
T=${SNOWLINE_TABLES:-data-local/tables}
while read -r t key; do
  if [ -f "$T/$t.parquet" ]; then loc="data-local/tables/$t.parquet"
  elif [ -d "$T/$t" ]; then loc="data-local/tables/$t/*.parquet"
  else missing="$missing $t"; continue; fi
  tloc="$T/${loc#data-local/tables/}"
  # a folder whose files differ in columns is read by name, as the load joins it
  read="duckdb.table('$loc')"
  if [ -d "$T/$t" ] && [ "$(for f in "$T/$t"/*.parquet; do duckdb -noheader -list -c "SELECT string_agg(column_name || ' ' || column_type, ',') FROM (DESCRIBE SELECT * FROM '$f')"; done | sort -u | wc -l)" -gt 1 ]; then
    read="duckdb.sql(\"\"\"SELECT * FROM read_parquet('$loc', union_by_name=true)\"\"\")"
  fi
  if [ -z "$key" ]; then
    prod="$prod
source: ${t}_t is community.table('snow_and_skiing__${t}')"
    local="$local
source: ${t}_t is $read"
    continue
  fi
  names=$(duckdb -noheader -list -c "SELECT column_name FROM (DESCRIBE SELECT * FROM read_parquet('$tloc', union_by_name=true))")
  cols=$(echo "$names" | grep -vx -e built_at -e removed | sed 's/.*/`&`/' | paste -sd, - | sed 's/,/, /g')
  prod="$prod
source: ${t}_versions is community.table('snow_and_skiing.${t}')
$(versions "$t" "$key" "$cols")"
  if echo "$names" | grep -qx built_at; then
    local="$local
source: ${t}_versions is $read
$(versions "$t" "$key" "$cols")"
  else
    # one row per key and no versions: the file is the newest version of every key
    by=""; for k in ${key//,/ }; do by="$by, \`$k\`"; done
    ref="$T/snow_run.parquet"; [ -f "$ref" ] || ref="$tloc"
    day=$(date -u -r "$ref" +%F)
    local="$local
source: ${t}_versions is $read extend { dimension: built_at is @$day 00:00:00, removed is false }
source: ${t}_latest is ${t}_versions -> { group_by: ${by#, }; aggregate: built_at is max(built_at) }
source: ${t}_newest is ${t}_versions
source: ${t}_t is $read"
  fi
done < <(grep -v '^#' tooling/tables.txt | sort -u)
if [ -n "$missing" ]; then
  echo "gen_tables: missing in $T:$missing; tables.malloy and tables.local.malloy left as they were" >&2
  exit 1
fi
printf '%s\n' "$prod" > tables.malloy
printf '%s\n' "$local" > tables.local.malloy
