#!/usr/bin/env bash
# Load the model's input tables into Credible's managed database, by a person, into the `community` database of the
# community-apps environment: every table tables.malloy names. A table tooling/tables.txt lists with a key is one the
# daily refresh appends rows to: it loads keyed, as snow_and_skiing.<table>, each row stamped with built_at (00:00 UTC
# of the day the full refresh wrote data-local/tables/snow_run.parquet) and removed false, by its key plus built_at;
# the rest load whole, as snow_and_skiing__<table>. The files are data-local/tables as the last tooling/refresh.sh
# wrote it (a table kept as a folder of Parquet files is first joined into one file under data-local/work/load; a
# keyed table is written there as parts of about 128 MB, each loaded on its own, since a keyed load refuses a load as
# large as station_daily's).
# Merging the package publishes it, and the model reads these tables, so they load before the merge.
#
#   tooling/load_tables.sh plan      # write the files and print the order, rows and sizes; loads nothing
#   tooling/load_tables.sh first     # the first load: makes each table (a keyed one with its key); skips a table
#                                    # already READY with these rows
#   tooling/load_tables.sh refresh   # after a refresh: replaces each table's rows, keyed ones too (a replace deletes
#                                    # the rows the file lacks, so it also drops every version the daily refresh
#                                    # appended: one row per key is left, with every stored row deleted and the
#                                    # bound set to say so); refuses a whole table that would lose more
#                                    # than a tenth (a keyed one holds those versions, so its count is no floor)
#   tooling/load_tables.sh verify    # each table's rows on Credible against the files (a keyed table matches only
#                                    # until the daily refresh first appends to it)
#
# CRED is the CLI with table commands, already pointed at community / community-apps on production; the default is
# `npx -y @credibledata/cred-cli@0.0.113`. Every mode refuses while the gate's tables are missing or older than the
# plain area_driver the mountain model read (the gate did not run over this refresh). A table that fails stops the run: rerun the same command, which skips
# the tables already loaded. Undo: `cred rm table community <name> -y` for each table, by the name plan prints.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
MODE="${1:-plan}"
CRED="${CRED:-npx -y @credibledata/cred-cli@0.0.113}"
DB=community
OUT=data-local/work/load
case "$MODE" in plan|first|refresh|verify) ;; *) echo "usage: tooling/load_tables.sh plan|first|refresh|verify" >&2; exit 2 ;; esac

# the gate guard, as in tooling/refresh.sh's write step
for f in area_gate mountain_gate; do
  if [ ! -f "data-local/tables/$f.parquet" ] || [ "data-local/tables/$f.parquet" -ot data-local/tables/area_driver.parquet ]; then
    echo "STOP   $f is missing or older than area_driver: run tooling/refresh.sh (the gate) first" >&2; exit 1
  fi
done

# the keyed tables' built_at: the full refresh's day, so every daily run after it is newer
BUILT_AT="$(date -u -r data-local/tables/snow_run.parquet +%F) 00:00:00"

# table, file, rows, bytes, key (- for a whole table), in load order (by name: the pages build from them later)
mkdir -p "$OUT" data-local/work/duckdb-tmp
# the shared machine's caps: station_daily_history alone is about 94M rows
LIM="SET memory_limit='3GB'; SET threads=3; SET temp_directory='data-local/work/duckdb-tmp';"
PLAN=""
for t in $(node tooling/published.mjs --tables); do
  f="$OUT/$t.parquet"
  key=$(awk -v t="$t" '$1 == t {print $2}' tooling/tables.txt)
  if [ -n "$key" ]; then
    src="'data-local/tables/$t.parquet'"; [ -d "data-local/tables/$t" ] && src="read_parquet('data-local/tables/$t/*.parquet', union_by_name=true)"
    rm -rf "${OUT:?}/${t:?}"
    duckdb -c "$LIM COPY (SELECT *, TIMESTAMP '$BUILT_AT' AS built_at, false AS removed FROM $src) TO '$OUT/$t' (FORMAT parquet, FILE_SIZE_BYTES '128MB')" >/dev/null
    f="$OUT/$t/*.parquet"
  elif [ -d "data-local/tables/$t" ]; then
    duckdb -c "$LIM COPY (SELECT * FROM read_parquet('data-local/tables/$t/*.parquet', union_by_name=true)) TO '$f' (FORMAT parquet)" >/dev/null
  elif [ -f "data-local/tables/$t.parquet" ]; then
    rm -f "$f"; cp -c "data-local/tables/$t.parquet" "$f"   # an APFS clone: no extra disk
  else
    echo "STOP   $t is named in tables.malloy but missing in data-local/tables" >&2; exit 1
  fi
  rows=$(duckdb -noheader -list -c "SELECT count(*) FROM '$f'")
  # the model reads one version per key, so a keyed table loads with every key present and once
  if [ -n "$key" ] && [ "$(duckdb -noheader -list -c "$LIM SELECT count(*) - count(DISTINCT ($key)) + count(*) FILTER (WHERE ${key//,/ IS NULL OR } IS NULL) FROM '$f'")" != 0 ]; then
    echo "STOP   $t has rows with a repeated or null key ($key): rerun tooling/refresh.sh" >&2; exit 1
  fi
  lk=-; [ -n "$key" ] && lk="$key,built_at"
  PLAN="$PLAN$t $f $rows $(cat $f | wc -c | tr -d ' ') $lk
"
done

live_rows() { # rows of a table on Credible, or nothing when it does not exist
  $CRED get table "$DB" "$1" </dev/null 2>/dev/null | python3 -I -c 'import json,sys; r=sys.stdin.read(); i=r.find("{"); d=json.loads(r[i:]) if i>=0 else {}; print(d.get("rowCount") if d.get("status")=="READY" else ("" if not d else "NOT_READY"))' || true
}

n=0; total=0; diff=0
while read -r t f rows bytes key; do
  [ -n "$t" ] || continue
  n=$((n + 1)); total=$((total + bytes))
  if [ "$key" = "-" ]; then name="snow_and_skiing__$t"; else name="snow_and_skiing.$t"; fi
  case "$MODE" in
    plan) printf '%2d  %-46s %10s rows %8.1f MB  %s\n' "$n" "$name" "$rows" "$(echo "$bytes / 1000000" | bc -l)" "$([ "$key" = "-" ] && echo whole || echo "key $key")" ;;
    first)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "skip   $name: READY with $rows rows"; continue; fi
      # a keyed table whose first load failed is loaded again: the load finds it by its key
      if [ -n "$have" ] && { [ "$key" = "-" ] || [ "$have" != NOT_READY ]; }; then echo "STOP   $name already exists (Credible: $have, file: $rows rows). Remove it (cred rm table $DB $name -y) and rerun." >&2; exit 1; fi
      echo "load   $name ($rows rows)"
      if [ "$key" = "-" ]; then $CRED add table "$DB" "$f" --name "$name" </dev/null
      else for p in $f; do $CRED add load "$DB" "$name" "$p" --key "$key" </dev/null; done; fi ;;
    refresh)
      have=$(live_rows "$name")
      if [ -z "$have" ] || [ "$have" = "NOT_READY" ]; then echo "STOP   $name is not READY on Credible; load it with 'first'." >&2; exit 1; fi
      if [ "$key" = "-" ] && [ "$rows" -lt $((have * 9 / 10)) ] && [ "${ALLOW_SHRINK:-0}" != "1" ]; then echo "STOP   $name would fall from $have to $rows rows (ALLOW_SHRINK=1 to allow)." >&2; exit 1; fi
      echo "replace $name ($have -> $rows rows)"
      if [ "$key" = "-" ]; then $CRED add table "$DB" "$f" --name "$name" --replace </dev/null
      # a keyed replace deletes every stored row: each carries an older built_at than the file's, so none matches its
      # key. The CLI refuses a replace that deletes more than a fifth of the table unless told the bound.
      # the first part replaces, the rest merge (their keys are new)
      else first=1; for p in $f; do
        if [ "$first" = 1 ]; then $CRED add load "$DB" "$name" "$p" --mode replace --max-deleted-rows "$have" </dev/null; first=0
        else $CRED add load "$DB" "$name" "$p" </dev/null; fi
      done; fi ;;
    verify)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "ok     $name $rows"; else echo "DIFF   $name: Credible ${have:-missing}, file $rows"; diff=1; fi ;;
  esac
done <<< "$PLAN"
[ "$MODE" = plan ] && printf '    %d tables, %.1f MB\n' "$n" "$(echo "$total / 1000000" | bc -l)"
exit $diff
