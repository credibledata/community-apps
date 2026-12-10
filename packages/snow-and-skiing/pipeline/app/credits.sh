#!/usr/bin/env bash
# credits: every source the app shows, with what it gives, its licence and the date its data runs through, from
# pipeline/app/credits.txt (filled from the builders' design/tables-*.md). A row whose table has not landed keeps a
# blank date. A through_expr holds no commas. Writes data-local/tables/credits.parquet. The list is comma-separated,
# named .txt because Publisher lists every .csv in a published package as a data file.
set -euo pipefail
cd "$(dirname "$0")/../.."
T=${SNOWLINE_TABLES:-data-local/tables}   # tooling/refresh.sh points this at a staging copy
WA=${SNOWLINE_WORK_APP:-data-local/work/app}
sel="SELECT key, source, gives, licence, link, attribution, sort, NULL::DATE AS through FROM read_csv('pipeline/app/credits.txt', header=true, all_varchar=true) WHERE coalesce(through_table, '') = ''"
while IFS='|' read -r key table expr; do
  [ -e "$T/$table.parquet" ] || [ -d "$T/$table" ] || continue
  loc="$T/$table.parquet"; [ -d "$T/$table" ] && loc="$T/$table/*.parquet"
  sel="$sel UNION ALL SELECT c.key, c.source, c.gives, c.licence, c.link, c.attribution, c.sort, (SELECT $expr FROM '$loc')::DATE FROM read_csv('pipeline/app/credits.txt', header=true, all_varchar=true) c WHERE c.key = '$key'"
done < <(duckdb -list -separator "|" -noheader -c "SELECT key, through_table, through_expr FROM read_csv('pipeline/app/credits.txt', header=true, all_varchar=true, quote='\"') WHERE coalesce(through_table, '') <> ''")
duckdb -c "COPY (SELECT * EXCLUDE (sort) FROM ($sel) ORDER BY try_cast(sort AS INT)) TO '$T/credits.parquet' (FORMAT parquet)"
duckdb -c "SELECT key, through FROM '$T/credits.parquet'"
