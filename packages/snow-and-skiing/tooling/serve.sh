#!/usr/bin/env bash
# Serve the published package on a local Publisher without touching a tracked file. The staging package in
# data-local/work/serve is exactly the published file set (the package minus .credignore), with one change:
# tables.malloy is replaced by its local twin, pointed at hard links to the tables inside the staging folder
# (Publisher reads files only inside the package). Rerun after a table rebuild or an app build.
#   tooling/serve.sh   # http://localhost:4320/environments/community-apps/packages/snow-and-skiing/index.html
#   STAGE_ONLY=1 tooling/serve.sh   # restage for a Publisher already running with --watch-env
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:$PATH"   # Publisher 0.18.9 needs Node 24 or newer
PKG="$(pwd)"
ROOT="$PKG/data-local/work/serve"
FINAL="$ROOT/snow-and-skiing"
# build the new stage beside the live one, then sync it in, so a running Publisher never sees a package without
# its manifest
STAGE="$ROOT/.next"
[ -f tables.local.malloy ] || bash tooling/gen_tables.sh
rm -rf "$STAGE" && mkdir -p "$STAGE" "$FINAL"
node tooling/published.mjs --files | while read -r f; do mkdir -p "$STAGE/$(dirname "$f")"; cp "$f" "$STAGE/$f"; done
mkdir -p "$STAGE/data-local/tables"
sed "s#'data-local/#'$FINAL/data-local/#" tables.local.malloy > "$STAGE/tables.malloy"
for t in $(node tooling/published.mjs --tables); do
  src="$PKG/data-local/tables/$t"
  if [ -d "$src" ]; then
    mkdir -p "$STAGE/data-local/tables/$t"
    for f in "$src"/*.parquet; do ln "$f" "$STAGE/data-local/tables/$t/$(basename "$f")"; done
  elif [ -f "$src.parquet" ]; then
    ln "$src.parquet" "$STAGE/data-local/tables/$t.parquet"
  else
    echo "no table $t in data-local/tables" >&2; exit 1
  fi
done
rsync -a --delete --exclude publisher.json "$STAGE/" "$FINAL/"
cp "$STAGE/publisher.json" "$FINAL/publisher.json"
touch "$FINAL/index.malloy"
rm -rf "$STAGE"
cat > "$ROOT/publisher.config.json" <<JSON
{ "frozenConfig": true, "environments": [ { "name": "community-apps", "packages": [ { "name": "snow-and-skiing", "location": "./snow-and-skiing" } ], "connections": [] } ] }
JSON
[ "${STAGE_ONLY:-0}" = "1" ] && exit 0
exec npx -y @malloy-publisher/server@0.18.9 --server_root "$ROOT" --port "${PORT:-4320}" --mcp_port "${MCP_PORT:-4360}" --watch-env community-apps
