#!/usr/bin/env bash
# Serve the package on a local Publisher without touching a tracked file. The stage in data-local/work/serve is the
# package's published files with tables.malloy replaced by its local twin, pointed at hard links to the tables inside
# the stage (Publisher reads files only inside a package). Rerun after a table or model change.
#   tooling/serve.sh                 # http://localhost:4330/environments/community-apps/packages/where-to-live/index.html
#   STAGE_ONLY=1 tooling/serve.sh    # restage only, for a Publisher already running with --watch-env
set -euo pipefail
cd "$(dirname "$0")/.."
PKG="$(pwd)"
ROOT="$PKG/data-local/work/serve"
FINAL="$ROOT/where-to-live"
STAGE="$ROOT/.next"
bash tooling/gen_tables.sh >/dev/null
rm -rf "$STAGE" && mkdir -p "$STAGE/data-local/tables" "$FINAL"
rsync -a --exclude data-local --exclude tooling --exclude pipeline/.venv --exclude node_modules \
  --exclude tables.local.malloy --exclude .gitignore --exclude .credignore "$PKG/" "$STAGE/"
cp tables.local.malloy "$STAGE/tables.malloy"
while read -r t; do
  [ -n "$t" ] || continue; case "$t" in \#*) continue ;; esac
  ln "$PKG/data-local/tables/$t.parquet" "$STAGE/data-local/tables/$t.parquet"
done < tooling/tables.txt
rsync -a --delete "$STAGE/" "$FINAL/"
rm -rf "$STAGE"
touch "$FINAL/index.malloy"
cat > "$ROOT/publisher.config.json" <<JSON
{ "frozenConfig": true, "environments": [ { "name": "community-apps", "packages": [ { "name": "where-to-live", "location": "./where-to-live" } ], "connections": [] } ] }
JSON
[ "${STAGE_ONLY:-0}" = "1" ] && { echo "staged $FINAL"; exit 0; }
cd "$ROOT"
exec npx -y @malloy-publisher/server@0.26.0 --root "$ROOT" --port "${PORT:-4330}" --mcp-port "${MCP_PORT:-4370}" --init --watch-env community-apps
