#!/usr/bin/env bash
# Download every source into a raw directory (default /tmp/raw). Never writes into the package.
set -euo pipefail
RAW="${1:-/tmp/raw}"; mkdir -p "$RAW/qcew"
get() { curl -sSL --fail --retry 3 --max-time 120 -A 'community-apps data app (community@credibledata.com)' -o "$2" "$1"; }
# Quarterly Census of Employment and Wages, industry 722 (food services and drinking places), every quarter since 2014.
for y in $(seq 2014 2026); do for q in 1 2 3 4; do
  f="$RAW/qcew/${y}q${q}.csv"; [ -s "$f" ] && continue
  get "https://data.bls.gov/cew/data/api/$y/$q/industry/722.csv" "$f" || { rm -f "$f"; echo "no QCEW $y Q$q"; }
done; done
# County population estimates, Census Bureau (2010s and 2020s vintages).
get https://www2.census.gov/programs-surveys/popest/datasets/2010-2020/counties/totals/co-est2020-alldata.csv "$RAW/co-est2020.csv"
get https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv "$RAW/co-est2025.csv"
# State minimum wage history, US Department of Labor.
get https://www.dol.gov/agencies/whd/state/minimum-wage/history "$RAW/minwage.html"
# 2024 presidential vote by state, MIT Election Data and Science Lab.
get https://raw.githubusercontent.com/MEDSL/2024-elections-official/main/2024-president-state.csv "$RAW/president-2024-state.csv"
