#!/usr/bin/env bash
# Run every view in the model once through the local Publisher (tooling/serve.sh) and print the first rows of each,
# so a model change can be checked in one go. Exits non-zero if any view errors. Usage: tooling/check_views.sh [rows]
set -uo pipefail
cd "$(dirname "$0")/.."
N="${1:-2}"
fail=0
run() {
  local q="$1"
  local out
  out=$(tooling/q.sh "$q" 2>&1)
  local code=$?
  echo "### $q"
  if [ $code -ne 0 ]; then echo "$out" | head -5; fail=1; else echo "$out" | head -"$N" | cut -c1-600; fi
  echo
}
T='"48453"'
run "run: match -> kpis"
run "run: match -> top_matches + { limit: $N }"
run "run: match -> map_scores + { limit: $N }"
run "run: match -> county_fit + { where: fips = $T }"
run "run: county -> profile + { where: fips = $T }"
run "run: county -> distribution + { limit: $N }"
run "run: county -> state_summary + { limit: $N }"
run "run: county -> biggest_gainers + { limit: $N }"
run "run: county -> biggest_losers + { limit: $N }"
run "run: county -> data_coverage"
run "run: county -> data_facts"
run "run: county -> records + { limit: $N }"
run "run: climate_monthly -> by_month + { where: fips = $T }"
run "run: hazards -> ranked_for_county + { where: fips = $T }"
run "run: heat_future -> hot_days_by_period + { where: fips = $T }"
run "run: heat_future -> added_vs_now + { where: fips = $T }"
run "run: amenities -> places_in_county + { where: fips = $T }"
run "run: home_values -> value_by_month + { where: fips = $T; order_by: value_month desc }"
run "run: rents -> rent_by_month + { where: fips = $T; order_by: rent_month desc }"
run "run: permits -> permits_by_month + { where: fips = $T; order_by: permit_month desc }"
run "run: permits_annual -> permits_by_year + { where: fips = $T }"
run "run: moves -> came_from_latest + { where: to_fips = $T }"
run "run: moves -> came_from_5yr + { where: to_fips = $T }"
run "run: moves -> went_to_latest + { where: from_fips = $T }"
run "run: moves -> went_to_5yr + { where: from_fips = $T }"
run "run: move_totals -> moves_by_year + { where: fips = $T }"
run "run: friend_ties -> top_ties + { where: fips = $T }"
run "run: friend_ties -> surprising_ties + { where: fips = $T }"
run "run: similar_counties -> most_similar + { where: fips = $T }"
run "run: amenity_examples -> { where: fips = $T; select: category, example_rank, place_name; limit: 3 }"
exit $fail
