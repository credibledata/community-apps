#!/usr/bin/env bash
# Rebuild every table of the global builder. Needs data-local/tables/ski_areas.parquet (ski builder).
# Steps are resumable: cached downloads are reused, ERA5 and IMS fetch only what they do not have.
# Logs go to data-local/work/global/logs/.
set -euo pipefail
cd "$(dirname "$0")/../.."
PY="pipeline/.venv/bin/python -I -u"
G=pipeline/global
LOGS=data-local/work/global/logs
mkdir -p "$LOGS"

run() { echo "== $*"; "$@"; }

# 1. Northern Hemisphere snow cover (Rutgers)
run $PY $G/rutgers.py 2>&1 | tee "$LOGS/rutgers.log"

# 2. Stations (fetch in parallel: different hosts; JMA paces itself at one request a second)
$PY $G/stations.py meteoswiss slf dwd > "$LOGS/stations_ch.log" 2>&1 &
p1=$!
$PY $G/stations.py meteofrance > "$LOGS/stations_fr.log" 2>&1 &
p2=$!
$PY $G/stations.py geosphere snowgrid > "$LOGS/stations_at.log" 2>&1 &
p3=$!
$PY $G/stations.py jma > "$LOGS/stations_jp.log" 2>&1 &
p4=$!

# 3. Grids at ski areas (need ski_areas.parquet)
test -f data-local/tables/ski_areas.parquet || { echo "missing ski_areas.parquet: run the ski builder first"; exit 1; }
$PY $G/ims.py > "$LOGS/ims.log" 2>&1 &
p5=$!
run $PY $G/era5_fetch.py --workers 4 2>&1 | tee "$LOGS/era5_fetch.log" | grep -E "FAILED|files to read"

for p in $p1 $p2 $p3 $p4 $p5; do wait "$p"; done
grep -h -E "wrote|stations,|FAILED|Traceback" "$LOGS"/stations_*.log "$LOGS/ims.log" || true

# 4. Derived tables
run $PY $G/stations_derive.py 2>&1 | grep -v Warning | grep -E "wrote|batches|Error" || true
run $PY $G/era5_derive.py 2>&1 | grep -v -i warning | tee "$LOGS/era5_derive.log" | grep -E "wrote|through|Error" || true
run $PY $G/regions.py 2>&1 | grep -E "wrote|Error" || true
run $PY $G/checks.py
