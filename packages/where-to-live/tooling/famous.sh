#!/usr/bin/env bash
# Famous-counties check: raw values and the balanced reader's fits for 14 counties a reader knows, as Markdown.
# Needs the local Publisher (tooling/serve.sh). Usage: tooling/famous.sh
set -euo pipefail
cd "$(dirname "$0")/.."
W='fips ? "04013" | "12086" | "06075" | "48453" | "17031" | "53033" | "30031" | "56039" | "27053" | "37021" | "09110" | "02020" | "06037" | "12071"'
tooling/q.sh "run: match -> county_fit + { where: $W }" > data-local/work/famous_fit.json
tooling/q.sh "run: county -> { where: $W; select: fips, county_label, population, place_type, rucc_label, pop_density_per_sqmi, median_home_value_usd, median_gross_rent_usd, zillow_value_usd, zillow_value_change_1y, zillow_rent_usd, property_tax_rate, net_migration_per_1k, net_migration_per_1k_yearly, permits_per_1k_12m, risk_score, loss_rate_percentile, air_bad_days_per_year, doctors_per_100k, dist_national_park_mi, nearest_national_park, dist_airport_mi, hot_days_95f_added, coffee is places.coffee_per_10k, coffee_pct is places.coffee_pct, trails_pct is places.trails_pct }" > data-local/work/famous_raw.json
node tooling/famous_format.mjs
