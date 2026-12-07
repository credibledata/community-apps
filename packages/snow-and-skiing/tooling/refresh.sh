#!/usr/bin/env bash
# Bring every source up to date, rebuild the derived tables and the model's input tables, build the pages with the
# model (model/*.malloy, as Credible materializes them) to check them, then write data-local/tables and restage.
#
#   tooling/refresh.sh                everything, the mountain model's gate included, then write data-local/tables
#                                     and restage the running Publisher
#   tooling/refresh.sh --no-write     everything into the staging copy; stop before data-local/tables and the restage
#   tooling/refresh.sh --no-mountain  leave the gate out (the raw ERA5-Land cells on every model area): staging only,
#                                     it implies --no-write, since the app must never show those
#
# The model reads the gate as input tables (area_gate, mountain_gate and the model's mtn_* tables, which
# pipeline/app/inputs.py loads after the mountain step). The pages are built into data-local/work/refresh/pages for the
# checks and the gate's before-and-after report; the write refuses when any area_* page still holds snow_source 'era5'
# or when mountain_gate is older than area_driver (the plain driver the mountain step read).
#
# How: the live tables are cloned (APFS copy-on-write, no extra disk) into data-local/work/refresh/tables, and every
# builder writes there (SNOWLINE_TABLES, SNOWLINE_WORK_APP); data-local/tables changes only in the last step, file by
# file (rsync renames each file into place), and only when every step passed; the pages go to data-local/work/pages. Fetches are incremental: cached
# history is reused and only recent days are fetched again. Fetch steps run side by side (different hosts, mostly
# network waits); the compute steps run one at a time. Logs and timings: data-local/work/refresh/logs, timings.tsv.
#
# Not refreshed here (they change yearly or never): the ski areas (OpenSkiMap, pipeline/ski/run.sh), CanSWE, NOAA
# normals, the snow-course archive, the NSAA figures, the mountain model's tuning (pipeline/mountain/tune.py).
set -uo pipefail
# the daily refresh's dates (pipeline/daily/run.py) would make the fetchers take this season only
unset SNOWLINE_SEASON_FROM SNOWLINE_S_SEASON_FROM SNOWLINE_GRID_FROM SNOWLINE_SPINUP_FROM SNOWLINE_BUILT_AT
cd "$(dirname "$0")/.."
PKG="$(pwd)"
export PATH="/opt/homebrew/bin:$PATH"
WRITE=1
MOUNTAIN=1
for a in "$@"; do
  case "$a" in
    --no-write) WRITE=0 ;;
    --no-mountain) MOUNTAIN=0; WRITE=0; export SNOWLINE_UNGATED=1 ;;
    --with-mountain) MOUNTAIN=1 ;;   # the default now; kept so older notes still run
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done
PY="pipeline/.venv/bin/python -I -W ignore"
STAGE="$PKG/data-local/work/refresh"
LOG="$STAGE/logs"
export SNOWLINE_TABLES="$STAGE/tables"
export SNOWLINE_WORK_APP="$STAGE/app"
PAGES="$STAGE/pages"
FAILED=""
T_START=$(date +%s)

rm -rf "$STAGE/tables" "$STAGE/app" "$STAGE/pre" "$PAGES" "$LOG"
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

# pregate: the model's inputs from the derived tables, then the tables the mountain pipeline reads before the gate,
# built by the model: area_card, area_station and the plain area_driver into the staging tables, station_main into
# the work folder
pregate() {
  $PY pipeline/app/inputs.py \
    && node tooling/build_tables.mjs "$STAGE/pre" area_card area_station area_driver_plain station_main \
    && cp "$STAGE/pre/area_card.parquet" "$STAGE/pre/area_station.parquet" "$SNOWLINE_TABLES/" \
    && cp "$STAGE/pre/area_driver_plain.parquet" "$SNOWLINE_TABLES/area_driver.parquet" \
    && cp "$STAGE/pre/station_main.parquet" "$SNOWLINE_WORK_APP/"
}

SINCE=$($PY -c "import datetime as d; t=d.date.today(); print((t - d.timedelta(days=21)).isoformat())")
export SNOWLINE_SINCE="$SINCE"   # incremental window for the fetchers that support it (SNOTEL, SNOWGRID)

# The mountain pipeline finds its areas as area_driver rows with snow_source 'era5' (no station, no UA cell), and its
# gap fill reads them during the fetch: build the plain driver in the staging copy first; pregate builds it again
echo "== 0. plain area drivers for the mountain pipeline"
step drivers        pregate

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
step pregate        pregate
step mountain       $PY pipeline/mountain/build.py
# the gate's tables and the model's (area_gate, mountain_gate, mtn_*) and today's model rows as inputs; without the
# gate (--no-mountain) area_gate is empty, so every model area shows its raw cell
step inputs         $PY pipeline/app/inputs.py
step pages          node tooling/build_tables.mjs "$PAGES"
[ "$MOUNTAIN" = 1 ] && step gate_report $PY pipeline/mountain/gate_apply.py --report "$PAGES"
step checks         bash -c "SNOWLINE_PAGES='$PAGES' $PY pipeline/global/checks.py && $PY pipeline/na/sanity.py"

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
# never write ungated pages: no area_* page may hold snow_source 'era5', and the gate's scores must be as new as the
# drivers they describe
for f in "$PAGES"/area_*.parquet; do
  has=$(duckdb -noheader -list -c "SELECT count(*) FROM (DESCRIBE SELECT * FROM '$f') WHERE column_name = 'snow_source'")
  if [ "$has" = 1 ] && [ "$(duckdb -noheader -list -c "SELECT count(*) FROM '$f' WHERE snow_source = 'era5'")" != 0 ]; then
    echo "refusing to write: $(basename "$f") holds snow_source 'era5' (the gate did not run over it)" >&2; exit 1
  fi
done
if [ ! -f "$SNOWLINE_TABLES/mountain_gate.parquet" ] || [ "$SNOWLINE_TABLES/mountain_gate.parquet" -ot "$SNOWLINE_TABLES/area_driver.parquet" ]; then
  echo "refusing to write: mountain_gate is missing or older than area_driver" >&2; exit 1
fi
rsync -a "$SNOWLINE_TABLES/" data-local/tables/
rsync -a "$SNOWLINE_WORK_APP/" data-local/work/app/
mkdir -p data-local/work/pages && rsync -a "$PAGES/" data-local/work/pages/
unset SNOWLINE_TABLES SNOWLINE_WORK_APP
bash tooling/restage.sh
echo "== done in $(( $(date +%s) - T_START ))s"
