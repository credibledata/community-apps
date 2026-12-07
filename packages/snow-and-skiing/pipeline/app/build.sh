#!/usr/bin/env bash
# The app's join and page tables, built with DuckDB from the builders' tables in data-local/tables. Each SQL file
# names the tables it reads in its first line (-- needs: a b c); a file whose inputs have not landed is skipped.
#   pipeline/app/build.sh            # every file whose inputs exist
#   pipeline/app/build.sh area       # only pipeline/app/area.sql
set -euo pipefail
cd "$(dirname "$0")/../.."
T=${SNOWLINE_TABLES:-data-local/tables}   # tooling/refresh.sh points this at a staging copy
WA=${SNOWLINE_WORK_APP:-data-local/work/app}
mkdir -p data-local/work/duckdb-tmp
# SNOWLINE_TODAY pins the build day, as the Python builders read it
PIN="s#current_date#DATE '${SNOWLINE_TODAY:-}'#g"
[ -n "${SNOWLINE_TODAY:-}" ] || PIN="s#^##"
files=("$@")
[ ${#files[@]} -eq 0 ] && files=(area atlas climate snow_join snow_pages season records trends global ims us credits daily)
for f in "${files[@]}"; do
  sql="pipeline/app/$f.sql"
  [ -f "$sql" ] || continue
  needs=$(head -1 "$sql" | sed -n 's/^-- needs: //p')
  missing=""
  for n in $needs; do [ -e "$T/$n.parquet" ] || [ -d "$T/$n" ] || missing="$missing $n"; done
  if [ -n "$missing" ]; then echo "skip $f (waiting on:$missing)"; continue; fi
  t0=$(date +%s)
  mkdir -p "$WA"
  { echo "SET memory_limit='3GB'; SET threads=3; SET temp_directory='data-local/work/duckdb-tmp'; SET preserve_insertion_order=false;"; sed -e "s#'data-local/tables/#'$T/#g" -e "s#'data-local/work/app/#'$WA/#g" -e "$PIN" "$sql"; } | duckdb -bail
  echo "built $f in $(( $(date +%s) - t0 ))s"
done
