#!/usr/bin/env bash
# The daily-refresh workflow's job, started with start_job on Credible's agent computer. It runs in the job's own
# directory (/workspace/jobs/<id>/work), never writes under the package mount, and keeps nothing between runs.
#
#   bash <skill>/assets/box/daily_job.sh [YYYY-MM-DD]     # default: today, UTC
#
# It runs the preflight, copies the package's pipeline/ from the mount into ./pkg, installs Python 3.12 and the pinned
# libraries with uv (cache and interpreter under ./.uv), runs pipeline/daily/run.py for the day into ./out (the rows
# each table must add: new or changed rows, and removed keys, all stamped with this run's built_at), and writes
# ./load_plan.json: what each load_database_table call takes, area_now last. SNOWLINE_PUBLISHER and
# SNOWLINE_ENVIRONMENT name the read-back Publisher (default: Credible's API at $CREDIBLE_DATA_URL, community-apps;
# this computer's own Publisher serves no published package to a job).
# A source whose fetch or build fails is held: the run goes on without it and its stored rows stay (the plan's
# held_sources, each with the last line of its log). More than a third of the sources failing stops the run (exit 5).
# Exit codes: 0 the rows and the plan are written; 2 refused (run inside the mount, not a day, or a day after today);
# 3 the preflight failed (nothing installed or fetched); 4 the install failed (nothing fetched); 5 the refresh failed
# (the log names the step, or the sources held; nothing written); 6 the files failed their check (no plan written); 7 refused, the stored
# tables are as new as this run (a day before the stored one; nothing fetched). On any exit but 0, load nothing.
set -euo pipefail
ASSETS="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$(cd "$ASSETS/../../../.." && pwd)"  # the package: <package>/skill_sets/refresh/snow-refresh/assets
WORK="$(pwd)"
case "$WORK" in /workspace/siblings/*) echo "refusing to run inside the package mount: cd to the job directory" >&2; exit 2;; esac
DAY="${1:-$(date -u +%F)}"
[[ "$DAY" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { echo "not a day: $DAY (YYYY-MM-DD)" >&2; exit 2; }
# a later day would stamp built_at in the future, and every run before that day would be refused (exit 7)
[[ ! "$DAY" > "$(date -u +%F)" ]] || { echo "refusing a day after today in UTC: $DAY" >&2; exit 2; }
export SNOWLINE_PUBLISHER="${SNOWLINE_PUBLISHER:-${CREDIBLE_DATA_URL:-}}" SNOWLINE_ENVIRONMENT="${SNOWLINE_ENVIRONMENT:-community-apps}"
PKG="$WORK/pkg"
say() { echo "$(date -u +%FT%TZ) $*"; }
T0=$(date +%s)

say "preflight"
python3 -I "$ASSETS/box/preflight.py" --work "$WORK" || { say "stopped at the preflight (exit 3): nothing ran"; exit 3; }

say "copy the pipeline from $SRC to $PKG"
rm -rf "$PKG" "$WORK/out" "$WORK/load_plan.json"
mkdir -p "$PKG"
# a local checkout's venv and caches stay behind; the mount has neither
tar -C "$SRC" --exclude=.venv --exclude=__pycache__ -cf - pipeline | tar -C "$PKG" -xf -
chmod -R u+w "$PKG"  # the mount is read-only and tar keeps its modes

say "install Python 3.12 and the pinned libraries"
export UV_CACHE_DIR="$WORK/.uv/cache" UV_PYTHON_INSTALL_DIR="$WORK/.uv/python"
PY="$PKG/pipeline/.venv/bin/python"
if ! { uv venv --quiet --python 3.12 "$PKG/pipeline/.venv" && uv pip install --quiet --python "$PY" -r "$PKG/pipeline/daily/requirements.txt"; }; then
  say "stopped at the install (exit 4): nothing fetched"; exit 4
fi

# The agent computer points SSL_CERT_FILE, REQUESTS_CA_BUNDLE and the other CA variables at its own bundle: the
# sandbox image's system roots and the sandbox proxy's CA. requests reads REQUESTS_CA_BUNDLE before its own certifi,
# so a source on a root newer than that image (BC's SwissSign root, in Mozilla's list since July 2025) failed though
# the pinned certifi has it. The run gets one bundle with both: the pinned certifi's roots, then every file the
# computer names. It only adds roots.
CA="$WORK/ca-bundle.pem"
"$PY" -I -c 'import certifi, sys; sys.stdout.write(open(certifi.where()).read())' > "$CA"
seen=""
for f in "${SSL_CERT_FILE:-}" "${REQUESTS_CA_BUNDLE:-}" "${CURL_CA_BUNDLE:-}" "${AWS_CA_BUNDLE:-}"; do
  if [ -n "$f" ] && [ -f "$f" ] && [[ " $seen " != *" $f "* ]]; then printf '\n' >> "$CA"; cat "$f" >> "$CA"; seen="$seen $f"; fi
done
say "certificates: the pinned certifi's roots plus${seen:- nothing else}"
export SSL_CERT_FILE="$CA" REQUESTS_CA_BUNDLE="$CA" CURL_CA_BUNDLE="$CA" AWS_CA_BUNDLE="$CA"

say "daily refresh for $DAY, reading back from $SNOWLINE_PUBLISHER ($SNOWLINE_ENVIRONMENT)"
# HOME in the job directory: DuckDB installs its httpfs extension under ~/.duckdb
mkdir -p "$WORK/home"
rc=0
(cd "$PKG" && HOME="$WORK/home" SNOWLINE_TODAY="$DAY" "$PY" -I -W ignore pipeline/daily/run.py "$WORK/out") || rc=$?
if [ "$rc" = 7 ]; then say "refused (exit 7): the stored tables are as new as this run; nothing fetched, load nothing"; exit 7; fi
if [ "$rc" != 0 ]; then
  tail -n 40 "$PKG/data-local/work/daily/logs/"*.log 2>/dev/null | tail -n 60 || true
  say "stopped at the refresh (exit 5): nothing written, load nothing"; exit 5
fi
cp "$PKG/data-local/work/daily/timings.tsv" "$WORK/timings.tsv"

say "check the files and write the load plan"
if ! "$PY" -I "$ASSETS/box/load_plan.py" "$WORK/out" "$DAY" > "$WORK/load_plan.json.partial"; then
  rm -f "$WORK/load_plan.json.partial"; say "stopped at the file check (exit 6): load nothing"; exit 6
fi
mv "$WORK/load_plan.json.partial" "$WORK/load_plan.json"
HELD=$("$PY" -I -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["held_sources"]))' "$WORK/load_plan.json")
say "done in $(( $(date +%s) - T0 ))s, $HELD sources held: $WORK/load_plan.json lists the appends, area_now last"
