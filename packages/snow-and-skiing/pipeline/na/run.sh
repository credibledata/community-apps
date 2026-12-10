#!/usr/bin/env bash
# Rebuild every na (US and Canada) station table from scratch or from the cached raw files.
#   pipeline/na/run.sh            full run (raw files that exist are reused; current-season data refetched)
#   pipeline/na/run.sh --no-grid  skip the UA SWE and NOHRSC ski-area sampling
# Needs data-local/tables/ski_areas.parquet from the ski builder for the station selection and the grid sampling.
set -euo pipefail
cd "$(dirname "$0")/../.."
PY="pipeline/.venv/bin/python -I"
LOG=data-local/work/na/logs
mkdir -p "$LOG"

until [ -f data-local/tables/ski_areas.parquet ]; do echo "waiting for ski_areas.parquet"; sleep 60; done

# 1. fetch (each step resumes; SNOTEL sites are refetched with --force to pick up this season)
$PY pipeline/na/fetch_snotel.py --force      > "$LOG/snotel.log" 2>&1 &
$PY pipeline/na/fetch_ghcnd.py meta
$PY pipeline/na/fetch_ghcnd.py snow          > "$LOG/ghcnd_snow.log" 2>&1
$PY pipeline/na/fetch_courses.py             > "$LOG/courses.log" 2>&1
$PY pipeline/na/fetch_bc.py                  > "$LOG/bc.log" 2>&1
$PY pipeline/na/fetch_normals.py             > "$LOG/normals.log" 2>&1
$PY pipeline/na/fetch_eccc.py                > "$LOG/eccc.log" 2>&1
[ -f data-local/raw/canswe/canswe_v8.nc ] || $PY pipeline/na/fetch_canswe.py
$PY pipeline/na/build_ghcnd.py select
$PY pipeline/na/fetch_ghcnd.py extra         > "$LOG/ghcnd_extra.log" 2>&1
wait

# 2. build daily tables, stations, courses, normals
$PY pipeline/na/build_ghcnd.py daily
$PY pipeline/na/build_sources.py
$PY pipeline/na/build_normals.py

# 3. derived tables
$PY pipeline/na/derive.py

# 4. gridded samples at US ski areas
if [ "${1:-}" != "--no-grid" ]; then
  $PY pipeline/na/fetch_ua_swe.py            > "$LOG/ua.log" 2>&1
  $PY pipeline/na/fetch_nohrsc.py            > "$LOG/nohrsc.log" 2>&1
fi

# 5. sanity checks
$PY pipeline/na/sanity.py
