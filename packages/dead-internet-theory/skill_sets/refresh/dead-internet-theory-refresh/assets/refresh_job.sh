#!/usr/bin/env bash
# An app's refresh job. The build runs it once for the first load, and the app's `refresh` workflow runs it on its
# schedule with start_job on Credible's agent computer. Copied by the app-refresh skill into the app's own package at
# skill_sets/refresh/<package>-refresh/assets/, beside load_plan.py.
#
#   cd <an empty directory outside the package> && bash <package>/skill_sets/refresh/<package>-refresh/assets/refresh_job.sh
#
# It copies the package's pipeline/ into ./pkg, runs pipeline/refresh.sh ./out with BUILT_AT set to this run's start
# (UTC, the stamp every row of the run carries), checks what it wrote and writes ./load_plan.json: what each
# load_database_table call takes, in order, the run's own row in live.refresh_runs last. It never writes under the
# package mount and keeps nothing between runs.
# Exit codes: 0 the files and the plan are written; 2 refused (run inside the package, or the package has no
# pipeline/refresh.sh); 5 the refresh failed (the lines above say where; nothing to load); 6 the files failed their
# check (no plan written). On any exit but 0, load nothing.
set -euo pipefail
ASSETS="$(cd "$(dirname "$0")" && pwd -P)"
SRC="$(cd "$ASSETS/../../../.." && pwd -P)"  # the package: <package>/skill_sets/refresh/<package>-refresh/assets
WORK="$(pwd -P)"
case "$WORK/" in "$SRC"/*|/workspace/siblings/*) echo "refusing to run inside the package: cd to an empty directory outside it" >&2; exit 2;; esac
[ -f "$SRC/publisher.json" ] && [ -f "$SRC/pipeline/refresh.sh" ] || { echo "no publisher.json or pipeline/refresh.sh in $SRC" >&2; exit 2; }
say() { echo "$(date -u +%FT%TZ) $*"; }
T0=$(date +%s)
export BUILT_AT="${BUILT_AT:-$(date -u +%FT%T)}"
PKG="$WORK/pkg"

say "copy the pipeline from $SRC to $PKG"
rm -rf "$PKG" "$WORK/out" "$WORK/load_plan.json" "$WORK/load_plan.json.partial"
mkdir -p "$PKG" "$WORK/out" "$WORK/home"
tar -C "$SRC" --exclude=.venv --exclude=__pycache__ -cf - pipeline | tar -C "$PKG" -xf -
chmod -R u+w "$PKG"  # the mount is read-only and tar keeps its modes

say "refresh, built_at $BUILT_AT"
# HOME and uv's cache in the job directory: DuckDB and uv both write under them.
if ! (cd "$PKG" && HOME="$WORK/home" UV_CACHE_DIR="$WORK/.uv/cache" UV_PYTHON_INSTALL_DIR="$WORK/.uv/python" bash pipeline/refresh.sh "$WORK/out"); then
  say "stopped at the refresh (exit 5): load nothing"; exit 5
fi

say "check the files and write the load plan"
if ! python3 -I "$ASSETS/load_plan.py" "$WORK/out" "$SRC/publisher.json" > "$WORK/load_plan.json.partial"; then
  rm -f "$WORK/load_plan.json.partial"; say "stopped at the file check (exit 6): load nothing"; exit 6
fi
mv "$WORK/load_plan.json.partial" "$WORK/load_plan.json"
say "done in $(( $(date +%s) - T0 ))s: $WORK/load_plan.json lists the loads, live.refresh_runs last"
