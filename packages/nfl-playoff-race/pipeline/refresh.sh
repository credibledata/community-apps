#!/usr/bin/env bash
# The app's refresh: fetch nflverse afresh, shape, simulate, and write one Parquet file per refreshed table plus
# manifest.json into <out>. Every row carries built_at = $BUILT_AT (the run's start, UTC).
# Usage: BUILT_AT=2026-12-15T15:00:03 pipeline/refresh.sh <out>
set -euo pipefail
OUT="${1:?usage: refresh.sh <out>}"
HERE="$(cd "$(dirname "$0")" && pwd -P)"
export BUILT_AT="${BUILT_AT:-$(date -u +%FT%T)}"
RAW="$(mktemp -d)"
mkdir -p "$OUT"

bash "$HERE/fetch.sh" "$RAW" || { echo "fetch from nflverse failed"; exit 1; }
python3 -I "$HERE/shape_games.py" "$RAW" "$OUT" || { echo "shaping games failed"; exit 1; }
python3 -I "$HERE/simulate.py" "$RAW" "$OUT" || { echo "simulation failed"; exit 1; }

python3 -I - "$OUT" <<'EOF'
import json, sys
out = sys.argv[1]
m = json.load(open(f"{out}/sim_meta.json"))
n, wk, games = m["n_sims"], m["through_week"], m["week_games"]
tables = [
    ("games", ["game_id"], 250, 300),
    ("team_odds", ["team"], 32, 32),
    ("seed_odds", ["team", "seed"], 256, 256),
    ("game_swings", ["game_id", "team"], 32, 32 * 200),
    ("week_games", ["slot"], 1, 16),
    ("sim_picks", ["sim"], n, n),
    ("team_history", ["as_of_week", "team"], 32 * wk, 32 * wk),
]
json.dump({"built_at": m["built_at"].replace(" ", "T"), "data_through": m["data_through"],
           "tables": [{"table": t, "file": f"{t}.parquet", "key": k + ["built_at"], "min_rows": lo, "max_rows": hi}
                      for t, k, lo, hi in tables]},
          open(f"{out}/manifest.json", "w"), indent=1)
EOF
rm -f "$OUT/sim_meta.json"
rm -rf "$RAW"
echo "refresh written to $OUT"
