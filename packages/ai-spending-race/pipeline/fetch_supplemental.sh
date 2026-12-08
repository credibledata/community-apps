#!/usr/bin/env bash
# Download the supplemental public-domain datasets into $1 (default /tmp/raw/sup). Never writes into the package.
set -euo pipefail
OUT="${1:-/tmp/raw/sup}"; mkdir -p "$OUT"; cd "$OUT"
c() { curl -sSL --fail --max-time 120 -o "$1" "$2"; }
# US Census Bureau, Construction Spending (C30): value of private construction put in place, monthly
c privtime.xlsx   https://www.census.gov/construction/c30/xlsx/privtime.xlsx
c privsatime.xlsx https://www.census.gov/construction/c30/xlsx/privsatime.xlsx
# US EIA, Form EIA-861M: monthly electricity sales, revenue, customers and price by state and sector
c eia861m_sales_revenue.xlsx https://www.eia.gov/electricity/data/eia861m/xls/sales_revenue.xlsx
# US Census Bureau, U.S. imports by end-use category and country, annual
c enduse_imports.xlsx https://www.census.gov/foreign-trade/statistics/product/enduse/imports/enduse_imports.xlsx
# US BLS public API v1 (no key): producer prices for data hosting and semiconductors; jobs in data processing and hosting
for span in "2015 2024" "2025 2026"; do set -- $span
  curl -sS --fail --max-time 60 -X POST -H 'Content-Type: application/json' \
    -d "{\"seriesid\":[\"PCU518210518210\",\"PCU334413334413\",\"CEU5051800001\"],\"startyear\":\"$1\",\"endyear\":\"$2\"}" \
    https://api.bls.gov/publicAPI/v1/timeseries/data/ -o "bls_$1_$2.json"
done
