#!/usr/bin/env bash
# Download every source into a raw directory (default /tmp/raw). Never writes into the package.
set -euo pipefail
RAW="${1:-/tmp/raw}"
mkdir -p "$RAW/fars"
get() { curl -sSL --fail --max-time 120 -o "$RAW/$1" "$2"; }

# NHTSA Standing General Order crash reports, automated driving systems (2025-04 onward in this file)
get sgo_ads.csv https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv

# Waymo Safety Impact data hub, through 2026-09 (https://waymo.com/safety/impact/)
W=https://storage.googleapis.com/waymo-uploads/files/documents/safety/safety-impact-data
S=202009-202609-2022benchmark
get w1.csv "$W/CSV1%20-%20RO%20Miles%20per%20Location%20$S.csv"
get w2.csv "$W/CSV2%20-%20Crashes%20with%20SGO%20ID%20and%20Group%20Membership%20$S.csv"
get w3.csv "$W/CSV3%20-%20Collision%20Counts%20and%20Comparison%20to%20Benchmarks%20$S.csv"
get w4.csv "$W/CSV4%20-%20Miles%20and%20Benchmark%20Crashes%20for%20Dynamic%20Benchmark%20$S.csv"

# NHTSA Fatality Analysis Reporting System, national CSVs by year
for y in 2019 2020 2021 2022 2023 2024; do
  get "fars/FARS${y}.zip" "https://static.nhtsa.gov/nhtsa/downloads/FARS/$y/National/FARS${y}NationalCSV.zip"
done

# US Census Bureau 2020 codes: places by county, and county names
get place_county.txt https://www2.census.gov/geo/docs/reference/codes2020/national_place_by_county2020.txt
get county_names.txt https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt

# Then shape into /tmp/shaped:
#   python3 -I pipeline/shape_crashes.py "$RAW" /tmp/shaped
#   python3 -I pipeline/shape_waymo.py   "$RAW" /tmp/shaped
#   python3 -I pipeline/shape_fars.py    "$RAW" /tmp/shaped
#   cp pipeline/reported.csv /tmp/shaped/
