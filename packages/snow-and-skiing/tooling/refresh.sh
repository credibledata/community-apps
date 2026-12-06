#!/usr/bin/env bash
# Bring every source up to date, rebuild the derived and app tables, then write data-local/tables and restage.
#
#   tooling/refresh.sh                  everything, then write data-local/tables and restage the running Publisher
#   tooling/refresh.sh --no-write       everything into the staging copy; stop before data-local/tables and the restage
#   tooling/refresh.sh --with-mountain  also lay the gated mountain-model tables (area_*, mountain_gate) over the
#                                       app's in the staging copy, then rebuild the app tables that read them (us.sql)
#
# How: the live tables are cloned (APFS copy-on-write, no extra disk) into data-local/work/refresh/tables, and every
# builder writes there (SNOWLINE_TABLES, SNOWLINE_WORK_APP); data-local/tables changes only in the last step, file by
# file (rsync renames each file into place), and only when every step passed. Fetches are incremental: cached
# history is reused and only recent days are fetched again. Fetch steps run side by side (different hosts, mostly
# network waits); the compute steps run one at a time. Logs and timings: data-local/work/refresh/logs, timings.tsv.
#
# Not refreshed here (they change yearly or never): the ski areas (OpenSkiMap, pipeline/ski/run.sh), CanSWE, NOAA
# normals, the snow-course archive, the NSAA figures, the mountain model's tuning (pipeline/mountain/tune.py).
set -uo pipefail
cd "$(dirname "$0")/.."
PKG="$(pwd)"
export PATH="/opt/homebrew/bin:$PATH"
WRITE=1
MOUNTAIN=0
for a in "$@"; do
  case "$a" in
    --no-write) WRITE=0 ;;
    --with-mountain) MOUNTAIN=1 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done
PY="pipeline/.venv/bin/python -I -W ignore"
STAGE="$PKG/data-local/work/refresh"
LOG="$STAGE/logs"
export SNOWLINE_TABLES="$STAGE/tables"
export SNOWLINE_WORK_APP="$STAGE/app"
FAILED=""
T_START=$(date +%s)

rm -rf "$STAGE/tables" "$STAGE/app" "$LOG"
mkdir -p "$LOG"
cp -c -R data-local/tables "$STAGE/tables"
cp -c -R data-local/work/app "$STAGE/app"
printf "step\tseconds\tstatus\n" > "$STAGE/timings.tsv"

# step NAME CMD...: run, log to logs/NAME.log, record the time and the outcome in timings.tsv (read back at the end,
# since background steps cannot set a variable here)
step() {
  local name=$1; shift
  local t0=$(date +%s)
  if "$@" > "$LOG/$name.log" 2>&1; then st=ok; else st=FAILED; fi
  local dt=$(( $(date +%s) - t0 ))
  printf "%s\t%s\t%s\n" "$name" "$dt" "$st" >> "$STAGE/timings.tsv"
  echo "$(date +%H:%M:%S) $name: $st in ${dt}s"
}
# group NAME CMD...: the same, in the background (fetches)
group() { step "$@" & }

SINCE=$($PY -c "import datetime as d; t=d.date.today(); print((t - d.timedelta(days=21)).isoformat())")
export SNOWLINE_SINCE="$SINCE"   # incremental window for the fetchers that support it (SNOTEL, SNOWGRID)

# The mountain pipeline finds its areas as area_driver rows with snow_source 'era5' (no station, no UA cell), and its
# gap fill reads them during the fetch. After a --with-mountain write, data-local/tables holds the gated driver,
# which has no 'era5' rows, so rebuild the plain driver in the staging copy first (seconds); app_tables rebuilds it again
echo "== 0. plain area drivers for the mountain pipeline"
step drivers        bash pipeline/app/build.sh snow_join

echo "== 1. fetch (side by side)"
# North America
group snotel        $PY pipeline/na/fetch_snotel.py --since "$SINCE"
group ghcnd         bash -c "$PY pipeline/na/fetch_ghcnd.py snow && $PY pipeline/na/fetch_ghcnd.py extra"
group bc            $PY pipeline/na/fetch_bc.py
group eccc          $PY pipeline/na/fetch_eccc.py
group ua_nohrsc     bash -c "$PY pipeline/na/fetch_ua_swe.py && $PY pipeline/na/fetch_nohrsc.py"
# Europe and Japan (each host paces itself; JMA one request a second, GeoSphere's SNOWGRID one every 16 s)
group st_ch         $PY pipeline/global/stations.py meteoswiss slf dwd
group st_fr         $PY pipeline/global/stations.py meteofrance
group st_at         $PY pipeline/global/stations.py geosphere snowgrid
group st_jp         $PY pipeline/global/stations.py jma
# grids
group ims           $PY pipeline/global/ims.py
group rutgers       $PY pipeline/global/rutgers.py
# Open-Meteo bucket, one stream after another (at most 4 requests at a time to the host)
group openmeteo     bash -c "$PY pipeline/global/era5_fetch.py --workers 4 && $PY pipeline/mountain/fetch.py && $PY pipeline/mountain/gapfill.py fetch"
wait

echo "== 2. derive (one at a time)"
step na_daily       bash -c "$PY pipeline/na/build_ghcnd.py daily && $PY pipeline/na/build_sources.py"
step na_derive      $PY pipeline/na/derive.py
step global_derive  $PY pipeline/global/stations_derive.py
step era5_derive    $PY pipeline/global/era5_derive.py
step regions        $PY pipeline/global/regions.py
step app_tables     bash pipeline/app/build.sh
step mountain       $PY pipeline/mountain/build.py
if [ "$MOUNTAIN" = 1 ]; then
  # lay the gated area_* tables (and the gate's scores by region) over the clone, then rebuild what reads them:
  # pipeline/app/us.sql (us_area_facts, us_region_season) is the only app table built from area_driver, area_now,
  # area_season or area_climatology
  step mountain_overlay bash -c "cp data-local/work/mountain/candidate/area_*.parquet '$SNOWLINE_TABLES/' && cp data-local/work/mountain/gate_regions.parquet '$SNOWLINE_TABLES/mountain_gate.parquet' && bash pipeline/app/build.sh us"
fi
step checks         bash -c "$PY pipeline/global/checks.py && $PY pipeline/na/sanity.py"

TOTAL=$(( $(date +%s) - T_START ))
FAILED=$(awk -F'\t' '$3 == "FAILED" {printf " %s", $1}' "$STAGE/timings.tsv")
printf "total\t%s\t%s\n" "$TOTAL" "${FAILED:-ok}" >> "$STAGE/timings.tsv"
echo "== staged in ${TOTAL}s: $SNOWLINE_TABLES"
[ -f data-local/work/mountain/met_status.json ] && cat data-local/work/mountain/met_status.json
if [ -n "$FAILED" ]; then
  echo "FAILED steps:$FAILED (logs in $LOG); data-local/tables left as it was" >&2
  exit 1
fi
if [ "$WRITE" = 0 ]; then
  echo "--no-write: stopping before data-local/tables and the restage"
  exit 0
fi

echo "== 3. write data-local/tables and restage"
rsync -a "$SNOWLINE_TABLES/" data-local/tables/
rsync -a "$SNOWLINE_WORK_APP/" data-local/work/app/
unset SNOWLINE_TABLES SNOWLINE_WORK_APP
bash tooling/restage.sh
echo "== done in $(( $(date +%s) - T_START ))s"
