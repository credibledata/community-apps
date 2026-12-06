#!/usr/bin/env bash
# Write tables.malloy (prod: the community database, prefixed snow_and_skiing__) and tables.local.malloy (local
# Parquet) from the list of tables the named queries read, kept in tooling/tables.txt, one name per line. A table
# that has not landed in data-local/tables yet is left out of both, so the model always compiles.
set -euo pipefail
cd "$(dirname "$0")/.."
{
  echo "// The tables the published package reads, in Credible's community database (prefixed snow_and_skiing__): exactly"
  echo "// the tables index.malloy reads. Local tooling reads tables.local.malloy in its place. Written by tooling/gen_tables.sh."
} > tables.malloy
{
  echo "// Local twin of tables.malloy: the same tables as Parquet in data-local/tables. Never publishes (.credignore)."
  echo "// Written by tooling/gen_tables.sh."
} > tables.local.malloy
for t in $(grep -v '^#' tooling/tables.txt | sort -u); do
  if [ -f "data-local/tables/$t.parquet" ]; then loc="data-local/tables/$t.parquet"
  elif [ -d "data-local/tables/$t" ]; then loc="data-local/tables/$t/*.parquet"
  else echo "waiting on $t" >&2; continue; fi
  echo "source: ${t}_t is community.table('snow_and_skiing__${t}')" >> tables.malloy
  echo "source: ${t}_t is duckdb.table('$loc')" >> tables.local.malloy
done
