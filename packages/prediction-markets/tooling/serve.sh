#!/usr/bin/env bash
# Serve the published package on a local Publisher without touching a tracked file. The staging package in
# data-local/work/app/serve is exactly the published file set (the package minus .credignore), with one change:
# tables.malloy is replaced by its local twin, pointed at hard links to the tables (real or stub) inside the staging
# folder (Publisher reads files only inside the package). Rerun after a table rebuild or an app build.
#   tooling/serve.sh   # http://localhost:4330/environments/community-apps/packages/prediction-markets/index.html
#   STAGE_ONLY=1 tooling/serve.sh   # restage for a Publisher already running with --watch-env
# Its own ports (4330 and 4370): snow uses 4320/4360 and others run beside it; never stop another Publisher.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"   # Publisher 0.18.9 needs Node 24 or newer
PKG="$(pwd)"
ROOT="$PKG/data-local/work/app/serve"
FINAL="$ROOT/prediction-markets"
# build the new stage beside the live one, then sync it in, so a running Publisher never sees a package without
# its manifest
STAGE="$ROOT/.next"
rm -rf "$STAGE" && mkdir -p "$STAGE" "$FINAL"
node tooling/published.mjs --files | while read -r f; do mkdir -p "$STAGE/$(dirname "$f")"; cp "$f" "$STAGE/$f"; done
sed "s#'data-local/#'$FINAL/data-local/#" tables.local.malloy > "$STAGE/tables.malloy"
for f in $(node tooling/published.mjs --local); do
  mkdir -p "$STAGE/$(dirname "$f")"
  case "$f" in
    *'*.parquet') d="$(dirname "$f")"; for p in "$d"/*.parquet; do ln "$p" "$STAGE/$p"; done ;;
    *) [ -f "$f" ] || { echo "no table $f" >&2; exit 1; }; ln "$f" "$STAGE/$f" ;;
  esac
done
rsync -a --delete --exclude publisher.json "$STAGE/" "$FINAL/"
cp "$STAGE/publisher.json" "$FINAL/publisher.json"
touch "$FINAL/index.malloy"
rm -rf "$STAGE"
cat > "$ROOT/publisher.config.json" <<JSON
{ "frozenConfig": true, "environments": [ { "name": "community-apps", "packages": [ { "name": "prediction-markets", "location": "./prediction-markets" } ], "connections": [] } ] }
JSON
[ "${STAGE_ONLY:-0}" = "1" ] && exit 0
exec npx -y @malloy-publisher/server@0.18.9 --server_root "$ROOT" --port "${PORT:-4330}" --mcp_port "${MCP_PORT:-4370}" --watch-env community-apps
