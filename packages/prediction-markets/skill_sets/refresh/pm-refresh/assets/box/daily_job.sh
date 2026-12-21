#!/usr/bin/env bash
# The daily-refresh workflow's job, started with start_job on Credible's agent computer. It runs in the job's own
# directory (/workspace/jobs/<id>/work), never writes under the package mount, and keeps nothing between runs.
#
#   bash <skill>/assets/box/daily_job.sh [YYYY-MM-DD]     # default: today, UTC
#
# It runs the preflight, copies the package's pipeline/ and tooling/tables.txt from the mount into ./pkg, installs
# Python 3.12 and the pinned libraries with uv (cache and interpreter under ./.uv), runs pipeline/daily/run.py for the
# day into ./out (the rows each table must add, all stamped with this run's built_at), and writes ./load_plan.json:
# what each load_database_table call takes, pm_meta last. PM_PUBLISHER and PM_ENVIRONMENT name the read-back
# Publisher (default: Credible's API at $CREDIBLE_DATA_URL, community-apps; this computer's own Publisher serves no
# published package to a job).
# Exit codes: 0 the rows and the plan are written; 2 refused (run inside the mount, not a day, or a day after today);
# 3 the preflight failed (nothing installed or fetched); 4 the install failed (nothing fetched); 5 the refresh failed
# (the log names the step; nothing written); 6 the files failed their check (no plan written); 7 refused, the stored
# tables are as new as this run (nothing fetched). On any exit but 0, load nothing.
set -euo pipefail
ASSETS="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$(cd "$ASSETS/../../../.." && pwd)"  # the package: <package>/skill_sets/refresh/pm-refresh/assets
WORK="$(pwd)"
case "$WORK" in /workspace/siblings/*) echo "refusing to run inside the package mount: cd to the job directory" >&2; exit 2;; esac
DAY="${1:-$(date -u +%F)}"
[[ "$DAY" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { echo "not a day: $DAY (YYYY-MM-DD)" >&2; exit 2; }
# a later day would stamp built_at in the future, and every run before that day would be refused (exit 7)
[[ ! "$DAY" > "$(date -u +%F)" ]] || { echo "refusing a day after today in UTC: $DAY" >&2; exit 2; }
export PM_PUBLISHER="${PM_PUBLISHER:-${CREDIBLE_DATA_URL:-}}" PM_ENVIRONMENT="${PM_ENVIRONMENT:-community-apps}"
# Sized for the agent computer: 8 GiB shared with its own Publisher and with this job's files (the install, DuckDB's
# spill), which on that computer count against its memory. The steps run side by side, and with the full build's
# sizes (2-3 GB a connection, three venues at once) they asked for more than the computer has. pipeline/daily/duck.py
# applies the first two to every connection; settled.py fetches two venues at a time (Kalshi beside Polymarket, then
# Manifold), so at most four connections are live. The bound comes from those fewer processes and 2 threads each: a
# connection over 1 GB spills under ./pkg, and on that computer every writable path is the same in-pod volume as
# /workspace, so a spill moves memory rather than saving it. One venue at a time would not fit settled's 45 minutes.
export PM_DUCKDB_MEMORY_LIMIT="${PM_DUCKDB_MEMORY_LIMIT:-1GB}" PM_DUCKDB_THREADS="${PM_DUCKDB_THREADS:-2}" \
  PM_SETTLED_WORKERS="${PM_SETTLED_WORKERS:-2}"
PKG="$WORK/pkg"
say() { echo "$(date -u +%FT%TZ) $*"; }
T0=$(date +%s)

say "preflight"
python3 -I "$ASSETS/box/preflight.py" --work "$WORK" || { say "stopped at the preflight (exit 3): nothing ran"; exit 3; }

say "copy the pipeline from $SRC to $PKG"
rm -rf "$PKG" "$WORK/out" "$WORK/load_plan.json"
mkdir -p "$PKG/tooling"
# a local checkout's venv, caches and data stay behind; the mount has none of them
tar -C "$SRC" --exclude=.venv --exclude=__pycache__ -cf - pipeline | tar -C "$PKG" -xf -
cp "$SRC/tooling/tables.txt" "$PKG/tooling/tables.txt"
chmod -R u+w "$PKG"  # the mount is read-only and tar keeps its modes

say "install Python 3.12 and the pinned libraries"
export UV_CACHE_DIR="$WORK/.uv/cache" UV_PYTHON_INSTALL_DIR="$WORK/.uv/python"
PY="$PKG/pipeline/.venv/bin/python"
if ! { uv venv --quiet --python 3.12 "$PKG/pipeline/.venv" && uv pip install --quiet --python "$PY" -r "$PKG/pipeline/daily/requirements.txt"; }; then
  say "stopped at the install (exit 4): nothing fetched"; exit 4
fi

say "daily refresh for $DAY, reading back from $PM_PUBLISHER ($PM_ENVIRONMENT)"
mkdir -p "$WORK/home"
rc=0
(cd "$PKG" && HOME="$WORK/home" PM_TODAY="$DAY" "$PY" -I -W ignore pipeline/daily/run.py "$WORK/out") || rc=$?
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
say "done in $(( $(date +%s) - T0 ))s: $WORK/load_plan.json lists the appends, pm_meta last"
