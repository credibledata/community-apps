#!/usr/bin/env bash
# Load the app's tables into Credible's managed database, by a person: the `community` database of the
# community-apps environment on production, each table in tooling/tables.txt as where_to_live__<name>, whole.
# Merging the package publishes it and every query reads these tables, so they load before the merge.
#
#   tooling/load_tables.sh plan      # list each table, its rows and size; loads nothing
#   tooling/load_tables.sh first     # make each table; skips one already READY with the same rows
#   tooling/load_tables.sh refresh   # replace each table's rows; refuses one that would lose more than a tenth
#                                    # (ALLOW_SHRINK=1 to allow)
#   tooling/load_tables.sh verify    # each table's rows on Credible against the files
#
# CRED is the CLI with table commands, pointed at community / community-apps on production; the default is
# `npx -y @credibledata/cred-cli@0.0.113`. A table that fails stops the run: rerun the same command, which skips the
# tables already loaded. Undo: `cred rm table community where_to_live__<name> -y` for each table.
set -euo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-plan}"
CRED="${CRED:-npx -y @credibledata/cred-cli@0.0.113}"
DB=community
case "$MODE" in plan|first|refresh|verify) ;; *) echo "usage: tooling/load_tables.sh plan|first|refresh|verify" >&2; exit 2 ;; esac

live_rows() { # rows of a table on Credible, or nothing when it does not exist
  $CRED get table "$DB" "$1" </dev/null 2>/dev/null | python3 -I -c 'import json,sys; r=sys.stdin.read(); i=r.find("{"); d=json.loads(r[i:]) if i>=0 else {}; print(d.get("rowCount") if d.get("status")=="READY" else ("" if not d else "NOT_READY"))' || true
}

n=0; total=0; diff=0
while read -r t; do
  [ -n "$t" ] || continue; case "$t" in \#*) continue ;; esac
  f="data-local/tables/$t.parquet"
  [ -f "$f" ] || { echo "STOP   $t is listed in tooling/tables.txt but missing in data-local/tables" >&2; exit 1; }
  name="where_to_live__$t"
  rows=$(duckdb -noheader -list -c "SELECT count(*) FROM '$f'")
  bytes=$(wc -c < "$f" | tr -d ' ')
  n=$((n + 1)); total=$((total + bytes))
  case "$MODE" in
    plan) printf '%2d  %-40s %10s rows %8.1f MB\n' "$n" "$name" "$rows" "$(echo "$bytes / 1000000" | bc -l)" ;;
    first)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "skip   $name: READY with $rows rows"; continue; fi
      if [ -n "$have" ]; then echo "STOP   $name already exists (Credible: $have, file: $rows rows). Use refresh." >&2; exit 1; fi
      echo "load   $name ($rows rows)"
      $CRED add table "$DB" "$f" --name "$name" </dev/null ;;
    refresh)
      have=$(live_rows "$name")
      if [ -z "$have" ] || [ "$have" = "NOT_READY" ]; then echo "STOP   $name is not READY on Credible; load it with 'first'." >&2; exit 1; fi
      if [ "$rows" -lt $((have * 9 / 10)) ] && [ "${ALLOW_SHRINK:-0}" != "1" ]; then echo "STOP   $name would fall from $have to $rows rows (ALLOW_SHRINK=1 to allow)." >&2; exit 1; fi
      echo "replace $name ($have -> $rows rows)"
      $CRED add table "$DB" "$f" --name "$name" --replace </dev/null ;;
    verify)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "ok     $name $rows"; else echo "DIFF   $name: Credible ${have:-missing}, file $rows"; diff=1; fi ;;
  esac
done < tooling/tables.txt
[ "$MODE" = plan ] && printf '    %d tables, %.1f MB\n' "$n" "$(echo "$total / 1000000" | bc -l)"
exit $diff
