#!/usr/bin/env bash
# Rehearse the daily-refresh job on this machine, as the agent computer runs it: the box's daily_job.sh, in a fresh
# work directory, reading back from the local Publisher (tooling/serve.sh, which serves data-local/tables as the stored
# tables) instead of the agent computer's own. Nothing loads: the run ends with the rows to add and load_plan.json.
#
#   tooling/rehearse_daily.sh [YYYY-MM-DD]     # work directory: data-local/work/rehearse/<day>
#
# Restage the local Publisher first (STAGE_ONLY=1 tooling/serve.sh) so it serves this checkout's model.
set -euo pipefail
cd "$(dirname "$0")/.."
PKG="$(pwd)"
DAY="${1:-$(date -u +%F)}"
WORK="$PKG/data-local/work/rehearse/$DAY"
rm -rf "$WORK" && mkdir -p "$WORK" && cd "$WORK"
PM_PUBLISHER="${PM_PUBLISHER:-http://localhost:4330}" PM_ENVIRONMENT="${PM_ENVIRONMENT:-community-apps}" \
  bash "$PKG/skill_sets/refresh/pm-refresh/assets/box/daily_job.sh" "$DAY"
