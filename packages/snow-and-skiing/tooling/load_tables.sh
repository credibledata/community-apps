#!/usr/bin/env bash
# Load the app's tables into Credible's managed database, by a person: every table tables.malloy names loads
# keyless, as snow_and_skiing__<table>, into the `community` database of the community-apps environment. The files
# are data-local/tables as the last tooling/refresh.sh wrote it (a table kept as a folder of Parquet files is first
# joined into one file under data-local/work/load). Merging the package publishes it, and every named query reads
# these tables, so they load before the merge.
#
#   tooling/load_tables.sh plan      # write the files and print the order, rows and sizes; loads nothing
#   tooling/load_tables.sh first     # the first load: makes each table; skips a table already READY with these rows
#   tooling/load_tables.sh refresh   # after a refresh: replaces each table; refuses one that would lose rows
#   tooling/load_tables.sh verify    # each table's rows on Credible against the files
#
# CRED is the CLI with table commands, already pointed at community / community-apps on production; the default is
# `npx -y @credibledata/cred-cli@0.0.113`. Every mode refuses while an area_* table holds snow_source 'era5' (the
# mountain model's gate did not run over it). A table that fails stops the run: rerun the same command, which skips
# the tables already loaded. Undo: `cred rm table community snow_and_skiing__<table> -y` for each table.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
MODE="${1:-plan}"
CRED="${CRED:-npx -y @credibledata/cred-cli@0.0.113}"
DB=community
PREFIX=snow_and_skiing__
OUT=data-local/work/load
case "$MODE" in plan|first|refresh|verify) ;; *) echo "usage: tooling/load_tables.sh plan|first|refresh|verify" >&2; exit 2 ;; esac

# the gate guard, as in tooling/refresh.sh's write step
for f in data-local/tables/area_*.parquet; do
  has=$(duckdb -noheader -list -c "SELECT count(*) FROM (DESCRIBE SELECT * FROM '$f') WHERE column_name = 'snow_source'")
  if [ "$has" = 1 ] && [ "$(duckdb -noheader -list -c "SELECT count(*) FROM '$f' WHERE snow_source = 'era5'")" != 0 ]; then
    echo "STOP   $(basename "$f") holds snow_source 'era5': run tooling/refresh.sh (the gate) first" >&2; exit 1
  fi
done

# table, file, rows, bytes, in load order (by name: no page reads its date from one table)
mkdir -p "$OUT"
PLAN=""
for t in $(node tooling/published.mjs --tables); do
  f="$OUT/$t.parquet"
  if [ -d "data-local/tables/$t" ]; then
    duckdb -c "COPY (SELECT * FROM read_parquet('data-local/tables/$t/*.parquet', union_by_name=true)) TO '$f' (FORMAT parquet)" >/dev/null
  elif [ -f "data-local/tables/$t.parquet" ]; then
    rm -f "$f"; cp -c "data-local/tables/$t.parquet" "$f"   # an APFS clone: no extra disk
  else
    echo "STOP   $t is named in tables.malloy but missing in data-local/tables" >&2; exit 1
  fi
  rows=$(duckdb -noheader -list -c "SELECT count(*) FROM '$f'")
  PLAN="$PLAN$t $f $rows $(stat -f %z "$f")
"
done

live_rows() { # rows of a table on Credible, or nothing when it does not exist
  $CRED get table "$DB" "$1" </dev/null 2>/dev/null | python3 -I -c 'import json,sys; r=sys.stdin.read(); i=r.find("{"); d=json.loads(r[i:]) if i>=0 else {}; print(d.get("rowCount") if d.get("status")=="READY" else ("" if not d else "NOT_READY"))' || true
}

n=0; total=0; diff=0
while read -r t f rows bytes; do
  [ -n "$t" ] || continue
  n=$((n + 1)); total=$((total + bytes)); name="$PREFIX$t"
  case "$MODE" in
    plan) printf '%2d  %-46s %10s rows %8.1f MB\n' "$n" "$name" "$rows" "$(echo "$bytes / 1000000" | bc -l)" ;;
    first)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "skip   $name: READY with $rows rows"; continue; fi
      if [ -n "$have" ]; then echo "STOP   $name already exists (Credible: $have, file: $rows rows). Remove it (cred rm table $DB $name -y) and rerun." >&2; exit 1; fi
      echo "load   $name ($rows rows)"; $CRED add table "$DB" "$f" --name "$name" </dev/null ;;
    refresh)
      have=$(live_rows "$name")
      if [ -z "$have" ] || [ "$have" = "NOT_READY" ]; then echo "STOP   $name is not READY on Credible; load it with 'first'." >&2; exit 1; fi
      if [ "$rows" -lt $((have * 9 / 10)) ] && [ "${ALLOW_SHRINK:-0}" != "1" ]; then echo "STOP   $name would fall from $have to $rows rows (ALLOW_SHRINK=1 to allow)." >&2; exit 1; fi
      echo "replace $name ($have -> $rows rows)"; $CRED add table "$DB" "$f" --name "$name" --replace </dev/null ;;
    verify)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "ok     $name $rows"; else echo "DIFF   $name: Credible ${have:-missing}, file $rows"; diff=1; fi ;;
  esac
done <<< "$PLAN"
[ "$MODE" = plan ] && printf '    %d tables, %.1f MB\n' "$n" "$(echo "$total / 1000000" | bc -l)"
exit $diff
