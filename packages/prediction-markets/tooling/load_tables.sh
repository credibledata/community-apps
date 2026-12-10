#!/usr/bin/env bash
# Load the app's tables into Credible's managed database, by a person, into the `community` database of the
# community-apps environment: every table tables.malloy names, as prediction_markets__<table>, each loaded whole. The
# files are data-local/tables as the score step last wrote it. Merging the package publishes it, and every named
# query reads these tables, so they load before the merge.
#
#   tooling/load_tables.sh plan      # copy the files and print the order, rows and sizes; loads nothing
#   tooling/load_tables.sh first     # the first load: makes each table; skips a table already READY with these rows
#   tooling/load_tables.sh refresh   # after a rebuild: replaces each table's rows; refuses a table that would lose
#                                    # more than a tenth of its rows (ALLOW_SHRINK=1 to allow)
#   tooling/load_tables.sh verify    # each table's row count on Credible against the file's; row counts only, not
#                                    # contents, so a table with the same count but older rows passes
#
# CRED is the CLI with table commands (default `npx -y @credibledata/cred-cli@0.0.113`). Every mode first asks it
# `status --json` and prints the organization, environment and cell it reports, then stops unless they are community,
# community-apps and production: cred takes its target from a --cell flag, else the nearest .credible/config.json at
# or above this package, else the global settings, so it can point anywhere. Every mode also stops when the load list
# (the tables tables.malloy reads) differs from tooling/tables.txt, repeats a name or is empty, and on a table that is
# missing from data-local/tables (the local twin may be reading a stub), has no rows or holds a row with is_sample
# true. first and refresh wait PACE_SECONDS (default 20) before each load after the first, since creating many tables
# at once is heavy on the service. A table that fails stops the run: rerun the same command, which skips the tables
# already loaded. Undo: `cred rm table community <name> -y` for each table, by the name plan prints.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
MODE="${1:-plan}"
CRED="${CRED:-npx -y @credibledata/cred-cli@0.0.113}"
PACE_SECONDS="${PACE_SECONDS:-20}"
DB=community
PREFIX=prediction_markets__
OUT=data-local/work/load
case "$MODE" in plan|first|refresh|verify) ;; *) echo "usage: tooling/load_tables.sh plan|first|refresh|verify" >&2; exit 2 ;; esac

# ---- the target, before anything else. `status --json` is one JSON document on stdout: organization, environment
# and deployment, the cell (production, staging, dev, ...), so production is deployment == "production". It exits 1
# when the session is signed out or expired, which stops here too.
STATUS=$($CRED status --json </dev/null 2>/dev/null) || { echo "STOP   '$CRED status --json' failed (signed out, or the CLI could not run): nothing copied or loaded" >&2; exit 1; }
TARGET=$(printf '%s' "$STATUS" | python3 -I -c 'import json,sys
try:
    d = json.loads(sys.stdin.read())
except ValueError:
    d = {}
print(d.get("organization") or "?", d.get("environment") or "?", d.get("deployment") or "?", d.get("deploymentFrom") or "?")')
read -r ORG ENV CELL FROM <<< "$TARGET"
echo "target: organization $ORG, environment $ENV, cell $CELL (from $FROM)"
if [ "$ORG" != community ] || [ "$ENV" != community-apps ] || [ "$CELL" != production ]; then
  echo "STOP   cred points at $ORG / $ENV on $CELL, not community / community-apps on production: nothing copied or loaded" >&2; exit 1
fi

# ---- the load list against tooling/tables.txt
LIST=$(node tooling/published.mjs --tables) || { echo "STOP   tooling/published.mjs could not read the load list from tables.malloy" >&2; exit 1; }
WANT=$(awk '!/^[[:space:]]*#/ && NF {print $1}' tooling/tables.txt)
for pair in "tables.malloy:$LIST" "tooling/tables.txt:$WANT"; do
  rep=$(printf '%s\n' "${pair#*:}" | awk 'NF' | sort | uniq -d)
  [ -z "$rep" ] || { echo "STOP   ${pair%%:*} names a table more than once: $(echo $rep)" >&2; exit 1; }
done
only_model=$(comm -23 <(printf '%s\n' "$LIST" | awk 'NF' | sort) <(printf '%s\n' "$WANT" | awk 'NF' | sort))
only_list=$(comm -13 <(printf '%s\n' "$LIST" | awk 'NF' | sort) <(printf '%s\n' "$WANT" | awk 'NF' | sort))
[ -z "$only_model" ] || { echo "STOP   tables.malloy reads tables tooling/tables.txt does not list: $(echo $only_model)" >&2; exit 1; }
[ -z "$only_list" ] || { echo "STOP   tooling/tables.txt lists tables tables.malloy does not read: $(echo $only_list)" >&2; exit 1; }
[ -n "$(printf '%s' "$LIST" | awk 'NF')" ] || { echo "STOP   the load list is empty" >&2; exit 1; }

# table, file, rows, bytes, in load order (by name: the app reads its "today" from pm_meta, which every other table
# predates, so no order between them matters)
mkdir -p "$OUT"
PLAN=""
for t in $LIST; do
  src="data-local/tables/$t.parquet"
  [ -f "$src" ] || { echo "STOP   $t is named in tables.malloy but missing in data-local/tables" >&2; exit 1; }
  f="$OUT/$t.parquet"
  rm -f "$f"; cp -c "$src" "$f" 2>/dev/null || cp "$src" "$f"   # an APFS clone where it can: no extra disk
  has=$(duckdb -noheader -list -c "SELECT count(*) FROM (DESCRIBE SELECT * FROM '$f') WHERE column_name = 'is_sample'")
  if [ "$has" = 1 ] && [ "$(duckdb -noheader -list -c "SELECT count(*) FROM '$f' WHERE is_sample")" != 0 ]; then
    echo "STOP   $t holds sample rows (is_sample true): rebuild it with the builder that writes it (pm_credits: pipeline/open/credits.py; the rest: pipeline/score/)" >&2; exit 1
  fi
  rows=$(duckdb -noheader -list -c "SELECT count(*) FROM '$f'")
  [ "$rows" != 0 ] || { echo "STOP   $t has no rows" >&2; exit 1; }
  PLAN="$PLAN$t $f $rows $(wc -c < "$f" | tr -d ' ')
"
done

live_rows() { # rows of a table on Credible, or nothing when it does not exist
  $CRED get table "$DB" "$1" </dev/null 2>/dev/null | python3 -I -c 'import json,sys; r=sys.stdin.read(); i=r.find("{"); d=json.loads(r[i:]) if i>=0 else {}; print(d.get("rowCount") if d.get("status")=="READY" else ("" if not d else "NOT_READY"))' || true
}
pace() { # a wait before each load after the first
  if [ "$loaded" -gt 0 ] && [ "$PACE_SECONDS" -gt 0 ]; then echo "wait   ${PACE_SECONDS}s"; sleep "$PACE_SECONDS"; fi
  loaded=$((loaded + 1))
}

[ "$MODE" = verify ] && echo "verify compares row counts only, not contents"
n=0; total=0; diff=0; ok=0; loaded=0
while read -r t f rows bytes; do
  [ -n "$t" ] || continue
  n=$((n + 1)); total=$((total + bytes))
  name="$PREFIX$t"
  case "$MODE" in
    plan) printf '%2d  %-46s %8s rows %8.3f MB\n' "$n" "$name" "$rows" "$(echo "$bytes / 1000000" | bc -l)" ;;
    first)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "skip   $name: READY with $rows rows"; continue; fi
      if [ -n "$have" ]; then echo "STOP   $name already exists (Credible: $have, file: $rows rows). Remove it (cred rm table $DB $name -y) and rerun." >&2; exit 1; fi
      pace
      echo "load   $name ($rows rows)"
      $CRED add table "$DB" "$f" --name "$name" </dev/null ;;
    refresh)
      have=$(live_rows "$name")
      if [ -z "$have" ] || [ "$have" = "NOT_READY" ]; then echo "STOP   $name is not READY on Credible; load it with 'first'." >&2; exit 1; fi
      if [ "$rows" -lt $((have * 9 / 10)) ] && [ "${ALLOW_SHRINK:-0}" != "1" ]; then echo "STOP   $name would fall from $have to $rows rows (ALLOW_SHRINK=1 to allow)." >&2; exit 1; fi
      pace
      echo "replace $name ($have -> $rows rows)"
      $CRED add table "$DB" "$f" --name "$name" --replace </dev/null ;;
    verify)
      have=$(live_rows "$name")
      if [ "$have" = "$rows" ]; then echo "ok     $name $rows"; ok=$((ok + 1)); else echo "DIFF   $name: Credible ${have:-missing}, file $rows"; diff=1; fi ;;
  esac
done <<< "$PLAN"
[ "$MODE" = plan ] && printf '    %d tables, %d rows, %.2f MB\n' "$n" "$(echo "$PLAN" | awk '{s += $3} END {print s}')" "$(echo "$total / 1000000" | bc -l)"
[ "$MODE" = verify ] && echo "    $ok of $n tables have the file's row count (row counts only, not contents)"
exit $diff
