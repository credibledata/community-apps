#!/usr/bin/env bash
# Restage the package for the running Publisher (tooling/serve.sh) and print the first compile error, if any.
set -euo pipefail
cd "$(dirname "$0")/.."
LOG=data-local/work/serve.log
before=$(wc -l < "$LOG")
STAGE_ONLY=1 tooling/serve.sh >/dev/null
sleep "${WAIT:-4}"
tail -n +"$((before + 1))" "$LOG" | grep -m1 "failed to recompile" | sed 's/\\n/\n/g' | head -40 || echo "compiled"
