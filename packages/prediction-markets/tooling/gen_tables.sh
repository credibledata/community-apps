#!/usr/bin/env bash
# Write tables.malloy (prod: Credible's community database, loaded by tooling/load_tables.sh) and tables.local.malloy
# (local Parquet) from tooling/tables.txt, one table per line. Locally each table is read from data-local/tables when the
# score step has written it, and from its stub in data-local/work/app/stub otherwise (PM_TABLES points at another
# copy of data-local/tables). A table in neither place is an error, and neither file is touched.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
prod="// The tables the model reads, in Credible's community database, each prefixed prediction_markets__ and loaded by
// tooling/load_tables.sh. Local tooling reads tables.local.malloy in its place. Written by tooling/gen_tables.sh."
local="// Local twin of tables.malloy: the same tables as Parquet, real (data-local/tables) where the score step has
// written them and stubs (data-local/work/app/stub, every number invented) otherwise. Never publishes or enters git.
// Written by tooling/gen_tables.sh."
T=${PM_TABLES:-data-local/tables}
STUB=data-local/work/app/stub
missing=""; stubs=""
while read -r t; do
  if [ -f "$T/$t.parquet" ]; then loc="${T}/$t.parquet"
  elif [ -d "$T/$t" ]; then loc="${T}/$t/*.parquet"
  elif [ -f "$STUB/$t.parquet" ]; then loc="$STUB/$t.parquet"; stubs="$stubs $t"
  else missing="$missing $t"; continue; fi
  prod="$prod
source: ${t}_t is community.table('prediction_markets__${t}')"
  local="$local
source: ${t}_t is duckdb.table('$loc')"
done < <(grep -v '^#' tooling/tables.txt | grep . | sort -u)
if [ -n "$missing" ]; then
  echo "gen_tables: missing in $T and $STUB:$missing; tables.malloy and tables.local.malloy left as they were" >&2
  exit 1
fi
printf '%s\n' "$prod" > tables.malloy
printf '%s\n' "$local" > tables.local.malloy
[ -n "$stubs" ] && echo "gen_tables: reading stubs for $(echo "$stubs" | wc -w | tr -d ' ') tables:$stubs" >&2 || true
