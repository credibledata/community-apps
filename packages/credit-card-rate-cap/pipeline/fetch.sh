#!/usr/bin/env bash
# Download every source of the app into a raw directory (default /tmp/raw). Never writes into the package.
set -euo pipefail
RAW="${1:-/tmp/raw}"
mkdir -p "$RAW"
get() { curl -sSL --fail --max-time 900 -A 'Mozilla/5.0' -o "$RAW/$1" "$2"; echo "fetched $1"; }

# CFPB Terms of Credit Card Plans survey, every release from 2023 H1 on
for f in cfpb_tccp-data_2025-12-31.xlsx cfpb_tccp-data_2025-06-30.xlsx cfpb_tccp-data_2024-12-31_uYJ9Krf.xlsx \
         cfpb_tccp-data_2024-06-30.xlsx cfpb_tccp-data_2023-07-01_2023_12-31.xlsx \
         cfpb_tccp-data_2023-01-01_2023-06-30.xlsx; do
  get "$f" "https://files.consumerfinance.gov/f/documents/$f"
done

# Federal Reserve G.19 Consumer Credit, the whole release (card interest rates and revolving credit)
get g19.zip 'https://www.federalreserve.gov/datadownload/Output.aspx?rel=G19&filetype=zip'

# CFPB Consumer Complaint Database, bulk CSV (about 380 MB zipped)
get complaints.csv.zip 'https://files.consumerfinance.gov/ccdb/complaints.csv.zip'
