#!/usr/bin/env bash
# The app's monthly refresh: fetches Wikimedia page views, edits and article views and Stack Overflow questions
# afresh, and writes one Parquet file per refreshed table, every row stamped with this run's BUILT_AT, plus
# manifest.json. Run by skill_sets/refresh/dead-internet-theory-refresh/assets/refresh_job.sh.
#   BUILT_AT=2026-12-15T15:00:03 bash pipeline/refresh.sh <out>
set -euo pipefail
OUT="${1:?usage: refresh.sh <out>}"
: "${BUILT_AT:?BUILT_AT is not set}"
HERE="$(cd "$(dirname "$0")" && pwd -P)"
RAW="$(mktemp -d)"
mkdir -p "$OUT"
python3 -I "$HERE/fetch.py" "$RAW" --only=wikimedia,stackoverflow || { echo "a fetch failed: nothing written"; exit 1; }
for f in wm_pageviews wm_edits wm_article stackoverflow; do
  [ -s "$RAW/$f.jsonl" ] || { echo "$f came back empty: nothing written"; exit 1; }
done
python3 -I "$HERE/shape_refresh.py" "$RAW" "$OUT" "$BUILT_AT"
rm -rf "$RAW"
echo "refresh written to $OUT"
