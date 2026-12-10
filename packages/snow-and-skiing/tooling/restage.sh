#!/usr/bin/env bash
# Rebuild the app and the table list, then restage for the running Publisher (it reloads the package).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"
bash tooling/gen_tables.sh
node tooling/run_queries.mjs | grep -v '^ok' || true
node tooling/run_queries.mjs > /dev/null || { echo 'a named query fails: not restaging' >&2; exit 1; }
npx vite build --logLevel warn
STAGE_ONLY=1 bash tooling/serve.sh
