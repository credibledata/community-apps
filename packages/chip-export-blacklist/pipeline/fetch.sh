#!/usr/bin/env bash
# Download every source of the app into a directory (default /tmp/raw). Needs no key. Never writes into the package.
set -euo pipefail
OUT="${1:-/tmp/raw}"
mkdir -p "$OUT"

get() { # url file
  curl -gsSL --fail --retry 3 --retry-delay 5 --max-time 180 -o "$OUT/$2" "$1" \
    || { echo "fetch failed: $1" >&2; exit 3; }
}

# 1. Consolidated Screening List, International Trade Administration (every entry on 11 US export and sanctions lists)
get "https://data.trade.gov/downloadable_consolidated_screening_list/v1/consolidated.csv" csl.csv

# 2. Federal Register documents of the Bureau of Industry and Security, every page (rules and notices)
FIELDS='fields[]=document_number&fields[]=citation&fields[]=volume&fields[]=start_page&fields[]=end_page&fields[]=type&fields[]=title&fields[]=publication_date&fields[]=effective_on&fields[]=html_url&fields[]=abstract'
url="https://www.federalregister.gov/api/v1/documents.json?conditions[agencies][]=industry-and-security-bureau&per_page=1000&order=oldest&${FIELDS}"
page=1
while [ -n "$url" ]; do
  get "$url" "fr_$(printf %03d $page).json"
  url=$(python3 -I -c "import json,sys; print(json.load(open(sys.argv[1])).get('next_page_url') or '')" "$OUT/fr_$(printf %03d $page).json")
  page=$((page+1))
  [ $page -gt 50 ] && { echo "Federal Register paging did not end" >&2; exit 3; }
done

# 3. High-technology exports (current US$) by country and year, World Bank WDI (TX.VAL.TECH.CD), and countries
get "https://api.worldbank.org/v2/country/all/indicator/TX.VAL.TECH.CD?format=json&per_page=20000&date=2007:2025" wb_hightech.json
get "https://api.worldbank.org/v2/country?format=json&per_page=400" wb_countries.json
echo "fetched into $OUT"
