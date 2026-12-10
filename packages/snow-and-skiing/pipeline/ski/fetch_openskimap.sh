#!/usr/bin/env bash
# Download the OpenSkiMap / OpenSkiData export once per day into data-local/raw/openskimap/<date>/.
# OpenSkiData asks for at most one automated download per file per day: a file already present for
# the day is never fetched again. GeoJSON layers are kept gzipped exactly as served.
set -euo pipefail
PKG="$(cd "$(dirname "$0")/../.." && pwd)"
DAY="${OSM_DAY:-$(date +%F)}"
DIR="$PKG/data-local/raw/openskimap/$DAY"
mkdir -p "$DIR"
BASE=https://tiles.openskimap.org
UA="snowline-community-app/0.1 (local research build)"

get() { # url dest [gzip]
  local url="$1" dest="$2" gz="${3:-}"
  if [[ -s "$dest" ]]; then echo "have $(basename "$dest")"; return; fi
  local enc="Accept-Encoding: identity"
  [[ -n "$gz" ]] && enc="Accept-Encoding: gzip"
  echo "fetch $url"
  curl -sS --fail -L -A "$UA" -H "$enc" --retry 5 --retry-delay 10 --retry-all-errors \
       -o "$dest.part" "$url"
  mv "$dest.part" "$dest"
}

get "$BASE/metadata.json" "$DIR/metadata.json"
get "$BASE/geojson/ski_areas.geojson" "$DIR/ski_areas.geojson"
get "$BASE/csv/ski_areas.csv" "$DIR/ski_areas.csv"
get "$BASE/csv/runs.csv" "$DIR/runs.csv"
get "$BASE/csv/lifts.csv" "$DIR/lifts.csv"
get "$BASE/csv/spots.csv" "$DIR/spots.csv"
get "$BASE/geojson/runs.geojson" "$DIR/runs.geojson.gz" gzip
get "$BASE/geojson/lifts.geojson" "$DIR/lifts.geojson.gz" gzip
ln -sfn "$DAY" "$PKG/data-local/raw/openskimap/latest"
echo "openskimap raw in $DIR"
