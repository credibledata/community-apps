#!/usr/bin/env bash
# Rebuild every ski-area table from the raw downloads. Downloads happen at most once a day per file
# (OpenSkiMap, Wikidata) and DEM tiles are cached, so a rerun the same day fetches nothing.
# Set OSM_DAY=YYYY-MM-DD to rebuild from an earlier OpenSkiMap download.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PKG="$(cd "$HERE/../.." && pwd)"
PY="$PKG/pipeline/.venv/bin/python -I"
cd "$PKG"
"$HERE/fetch_openskimap.sh"
$PY "$HERE/areas_base.py"          # stage 1 rows (add --publish to write a first ski_areas table)
$PY "$HERE/geometry.py"            # 3D run and lift geometry: aspect, top and bottom points, profiles
$PY "$HERE/runs_lifts.py"          # runs, lifts, per-area stats, pitch, lift mix, run profiles
$PY "$HERE/dem.py"                 # DEM fill for lost and point-only areas (cached tiles)
$PY "$HERE/wikidata.py"            # wikidata_links
$PY "$HERE/nsaa.py"                # nsaa_season from the transcribed CSVs
$PY "$HERE/assemble.py"            # full ski_areas, atomic replace
