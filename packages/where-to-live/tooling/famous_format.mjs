// Formats the famous-counties check (tooling/famous.sh) as Markdown from the two JSON files it writes.
import { readFileSync } from 'node:fs'
const f = JSON.parse(readFileSync('data-local/work/famous_fit.json', 'utf8'))
const r = JSON.parse(readFileSync('data-local/work/famous_raw.json', 'utf8'))
const by = Object.fromEntries(r.map((x) => [x.fips, x]))
const n = (v, d = 0) => (v == null ? 'none' : (+v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }))
const pc = (v, d = 1) => (v == null ? 'none' : (v * 100).toFixed(d) + '%')
for (const x of f) {
  const y = by[x.fips]
  console.log(`### ${x.county_label} (${x.fips})`)
  console.log(`- ${y.place_type} (${y.rucc_label}), ${n(y.population)} people, ${n(y.pop_density_per_sqmi)} per sq mi. Balanced reader: match ${n(x.match_score, 1)}, coverage ${n(x.coverage, 2)}`)
  console.log(`- Climate: July high ${n(x.july_high_f, 1)} °F (fit ${n(x.summer_fit)}), January low ${n(x.jan_low_f, 1)} °F (fit ${n(x.winter_fit)}), snow ${n(x.annual_snow_in, 1)} in (some-snow fit ${n(x.snow_fit)}), July dew point ${n(x.july_dewpoint_f, 1)} °F (fit ${n(x.muggy_fit)}), ${n(x.hot_days_95f_added, 1)} more days over 95 °F by mid-century (fit ${n(x.future_heat_fit)})`)
  console.log(`- Cost: ACS home value $${n(y.median_home_value_usd)} (buy-at-$350k fit ${n(x.housing_fit)}), ACS rent $${n(y.median_gross_rent_usd)}, Zillow value $${n(y.zillow_value_usd)} (${pc(y.zillow_value_change_1y)} in a year), Zillow rent $${n(y.zillow_rent_usd)}, tax rate ${pc(y.property_tax_rate, 2)} (fit ${n(x.property_tax_fit)})`)
  console.log(`- Place: suburb fit ${n(x.place_fit)}; median age ${n(x.median_age, 1)} (mixed-crowd fit ${n(x.crowd_fit)}); net migration ${n(y.net_migration_per_1k, 1)} per 1,000 in 2023-24 and ${n(y.net_migration_per_1k_yearly, 1)} a year on average (growing fit ${n(x.growth_fit)}); ${n(y.permits_per_1k_12m, 1)} homes permitted per 1,000 in 12 months`)
  console.log(`- Safety and health: FEMA loss rate percentile ${n(y.loss_rate_percentile, 1)} (risk fit ${n(x.risk_fit)}; FEMA risk score ${n(y.risk_score, 1)}, shown only), ${n(y.air_bad_days_per_year, 1)} bad air days a year (fit ${n(x.air_fit)}), ${n(y.doctors_per_100k)} primary care doctors per 100,000 (fit ${n(x.doctors_fit)})`)
  console.log(`- Daily life: broadband ${pc(x.share_broadband)} (fit ${n(x.broadband_fit)}), commute ${n(x.mean_commute_min, 1)} min (fit ${n(x.commute_fit)}), ${n(y.dist_national_park_mi)} mi to ${y.nearest_national_park} (fit ${n(x.park_fit)}), ${n(y.dist_airport_mi)} mi to a 1M+ airport (fit ${n(x.airport_fit)}), coffee ${n(y.coffee, 1)} per 10,000 (percentile ${n(y.coffee_pct)}), trails percentile ${n(y.trails_pct)}; groceries, coffee and parks fit ${n(x.places_fit)}`)
  console.log()
}
