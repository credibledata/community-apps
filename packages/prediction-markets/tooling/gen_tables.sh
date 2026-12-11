#!/usr/bin/env bash
# Write tables.malloy (prod: Credible's community database, loaded by tooling/load_tables.sh) and tables.local.malloy
# (local Parquet) from tooling/tables.txt, one table per line. Locally each table is read from data-local/tables when the
# score step has written it, and from its stub in data-local/work/app/stub otherwise (PM_TABLES points at another
# copy of data-local/tables). A table in neither place is an error, and neither file is touched.
#
# A table listed with a key is one the daily refresh writes to, in the schema prediction_markets. A versioned one
# (no "append") is read through <name>_newest, its newest version of each key, and <name>_t, those not removed; a local
# file without built_at reads as one version stamped at 00:00 UTC of the day the file was written. An "append" one
# (pm_scored) is read whole as <name>_t.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
prod="// The tables the model reads, in Credible's community database, loaded by tooling/load_tables.sh. The daily refresh
// writes to the tables in the schema prediction_markets: a versioned one gets new versions of its rows, each with
// built_at and removed, and the pages read the newest version of each key that is not removed (<name>_t); pm_scored
// only gets new rows. The rest are prefixed prediction_markets__ and change only when a person reloads them. Local
// tooling reads tables.local.malloy in its place. Written by tooling/gen_tables.sh."
local="// Local twin of tables.malloy: the same tables as Parquet, real (data-local/tables) where the score step has
// written them and stubs (data-local/work/app/stub, every number invented) otherwise. Never publishes or enters git.
// Written by tooling/gen_tables.sh."
T=${PM_TABLES:-data-local/tables}
STUB=data-local/work/app/stub
missing=""; stubs=""
# versions NAME KEY COLUMNS: the newest-version sources of a versioned table over <name>_versions
versions() {
  local t=$1 key=$2 cols=$3 on="" by="" k
  for k in ${key//,/ }; do on="$on\`$k\` = newest.\`$k\` and "; by="$by, \`$k\`"; done
  printf '%s\n' "source: ${t}_newest is ${t}_versions extend {
  join_one: newest is ${t}_versions -> { group_by: ${by#, }; aggregate: built_at is max(built_at) }
    on ${on}built_at = newest.built_at
  where: newest.built_at is not null
}
source: ${t}_t is ${t}_newest -> { where: not removed; select: $cols }"
}
while read -r t key mode; do
  if [ -f "$T/$t.parquet" ]; then loc="${T}/$t.parquet"
  elif [ -d "$T/$t" ]; then loc="${T}/$t/*.parquet"
  elif [ -f "$STUB/$t.parquet" ]; then loc="$STUB/$t.parquet"; stubs="$stubs $t"
  else missing="$missing $t"; continue; fi
  if [ -z "$key" ]; then
    prod="$prod
source: ${t}_t is community.table('prediction_markets__${t}')"
    local="$local
source: ${t}_t is duckdb.table('$loc')"
    continue
  fi
  if [ "$mode" = append ]; then
    prod="$prod
source: ${t}_t is community.table('prediction_markets.${t}')"
    local="$local
source: ${t}_t is duckdb.table('$loc')"
    continue
  fi
  names=$(duckdb -noheader -list -c "SELECT column_name FROM (DESCRIBE SELECT * FROM read_parquet('$loc', union_by_name=true))")
  cols=$(echo "$names" | grep -vx -e built_at -e removed | sed 's/.*/`&`/' | paste -sd, - | sed 's/,/, /g')
  if echo "$names" | grep -qx built_at; then
    lv="source: ${t}_versions is duckdb.table('$loc')"
  else
    day=$(date -u -r "$(echo $loc | sed 's#/\*\.parquet$##')" +%F)
    lv="source: ${t}_versions is duckdb.table('$loc') extend { dimension: built_at is @$day 00:00:00, removed is false }"
  fi
  prod="$prod
source: ${t}_versions is community.table('prediction_markets.${t}')
$(versions "$t" "$key" "$cols")"
  local="$local
$lv
$(versions "$t" "$key" "$cols")"
done < <(grep -v '^#' tooling/tables.txt | grep . | sort -u)
if [ -n "$missing" ]; then
  echo "gen_tables: missing in $T and $STUB:$missing; tables.malloy and tables.local.malloy left as they were" >&2
  exit 1
fi
printf '%s\n' "$prod" > tables.malloy
printf '%s\n' "$local" > tables.local.malloy
[ -n "$stubs" ] && echo "gen_tables: reading stubs for $(echo "$stubs" | wc -w | tr -d ' ') tables:$stubs" >&2 || true
