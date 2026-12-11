#!/usr/bin/env bash
# The weekly-questions workflow's job, started with start_job on Credible's agent computer. It runs in the job's own
# directory (/workspace/jobs/<id>/work), writes nothing in the draft's checkout or under a package mount, and keeps
# nothing between runs.
#
#   bash <skill>/assets/box/weekly_job.sh [YYYY-MM-DD]     # default: today, UTC
#
# It runs the preflight, copies the package's pipeline/weekly/pick.py into ./pkg, and runs it against the list on the
# repository's main branch (what the pull request diffs against) and the venues' public APIs. It writes ./out:
# questions.json (the proposed list, whole), summary.md (what changed and why; the pull request's body) and
# proposal.json (every decision with its numbers; `changed` says whether the list moved). Standard library only:
# nothing is installed.
# Exit codes: 0 the proposal is written (changed or not); 2 refused (run inside the checkout or a mount, or not a
# day); 3 the preflight failed (nothing fetched); 5 the pick failed (the log names why; nothing written); 6 the
# proposal failed its check (it would change a kept question's ids or verdicts, repeat a slug or miss a field;
# nothing written). On any exit but 0, change nothing in the draft.
set -euo pipefail
ASSETS="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$(cd "$ASSETS/../../../.." && pwd)"  # the package: <package>/skill_sets/refresh/pm-weekly/assets
WORK="$(pwd)"
case "$WORK" in /workspace/siblings/*|/workspace/checkout|/workspace/checkout/*)
  echo "refusing to run inside the package: cd to the job directory" >&2; exit 2;; esac
DAY="${1:-$(date -u +%F)}"
[[ "$DAY" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { echo "not a day: $DAY (YYYY-MM-DD)" >&2; exit 2; }
say() { echo "$(date -u +%FT%TZ) $*"; }
T0=$(date +%s)

say "preflight"
python3 -I "$ASSETS/box/preflight.py" --work "$WORK" || { say "stopped at the preflight (exit 3): nothing fetched"; exit 3; }

say "copy the pick from $SRC"
rm -rf "$WORK/pkg" "$WORK/out"
mkdir -p "$WORK/pkg"
cp "$SRC/pipeline/weekly/pick.py" "$WORK/pkg/pick.py"

say "weekly pick for $DAY"
rc=0
python3 -I "$WORK/pkg/pick.py" --from-main --out "$WORK/out.partial" --today "$DAY" || rc=$?
if [ "$rc" = 6 ]; then rm -rf "$WORK/out.partial"; say "stopped at the proposal's check (exit 6): change nothing"; exit 6; fi
if [ "$rc" != 0 ]; then rm -rf "$WORK/out.partial"; say "stopped at the pick (exit 5): change nothing"; exit 5; fi
mv "$WORK/out.partial" "$WORK/out"
say "done in $(( $(date +%s) - T0 ))s: $WORK/out holds questions.json, summary.md and proposal.json"
