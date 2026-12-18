# Where to live: model notes

The Malloy model for the "where to live" app, built 2026-12-18 against the local tables in `data-local/tables` and
checked through a local Publisher 0.26.0 (port 4331; 4330 was taken by another package's Publisher). Every number
here is a query result from that server unless it says otherwise.

## Files

| File | What it holds |
|---|---|
| `sources.malloy` | One source per table, every column documented, codes decoded. Long tables keep their grain and join `counties` for names; each has the views for one county's page |
| `county.malloy` | `county`: one row per county, every one-row table joined, the long tables summed to the county, flat headline fields, `pct.<field>` (percentile among counties) and `national.<field>` (median county), and its views. Scaffolding: `county_base`, `county_ranks`, `national_medians`, `*_facts`, `places_wide`, `doctors_national` |
| `match.malloy` | The reader's givens, `match_fits` (scaffolding: `county` plus each fit), and `match`: one row per county with every fit, its raw value, `coverage`, `match_score`, `ranking_score` and the views |
| `index.malloy` | The surface: `match`, `county`, then the long sources. Imports whole files so the givens reach callers |
| `pipeline/model/build_similar.py`, `pipeline/model/TABLES.md` | The precomputed `similar_counties` table |
| `tooling/q.sh` | One query against the local Publisher; `GIVENS='{...}'` sets the reader |
| `tooling/stage.sh` | Restage for the running Publisher and print the first compile error |
| `tooling/check_views.sh` | Every view once, first rows of each; non-zero exit on any error |
| `tooling/profiles.json`, `tooling/run_profiles.sh`, `tooling/match_example.malloy` | The reader profiles and how to run them |
| `tooling/famous.sh`, `tooling/famous_format.mjs`, `tooling/famous_counties.md` | The famous-counties check |

`tooling/tables.txt` gained `heat_future` and `similar_counties`; `gen_tables.sh` was rerun (23 tables).
`../publisher.config.json` lists the package. `publisher.json` is name `where-to-live`, version `0.0.1`.

## How the reader's settings reach the query: givens

**Decision: Malloy givens, declared in `match.malloy` with defaults.** Checked on Publisher 0.26.0: a number given
and a string given each changed a dimension's value when sent as `givens` in the query request, and the defaults
applied when none were sent. Values are bound by Publisher, not pasted into the query: a string given of
`some') or 1=1 --` returned rows with the snow fit simply null, and `"W_SUMMER": "abc"` was refused with 400
`givens.W_SUMMER: number-as-string must be numeric`. The app passes them as
`Publisher.query('index.malloy', 'run: match -> top_matches', { givens: {...} })` (the runtime's `opts.givens`).
`index.malloy` imports `match.malloy` whole, so all 28 givens are on the surface (the model listing shows 28).

Why givens over substituting numbers into query text: the rules live in one place (the model), the app builds no
formula, Credible's agent and an analyst run the same `match` with the balanced defaults, and nothing the reader types
becomes query text. Not checked: whether Credible's own agent can send givens; if it cannot, it gets the balanced
reader.

The givens (defaults are the "balanced reader"):

| Given | Default | Meaning |
|---|---|---|
| `SUMMER_HIGH_F` | 85 | July high the reader wants, °F |
| `WINTER_LOW_F` | 25 | January low the reader can live with, °F |
| `SNOW` | `'some'` | `'none'`, `'some'` or `'lots'` |
| `HOUSING` | `'buy'` | `'rent'` or `'buy'` |
| `RENT_BUDGET_USD` | 1600 | dollars a month |
| `HOME_BUDGET_USD` | 350000 | dollars |
| `PLACE_TYPE` | `'suburb'` | `'big_city'`, `'suburb'`, `'small_town'`, `'rural'` |
| `CROWD_AGE` | `'mixed'` | `'younger'`, `'mixed'`, `'older'` |
| `GROWTH` | `'growing'` | `'growing'` or `'steady'` |
| `PLACES` | `'grocery,coffee,parks'` | comma-separated keys: grocery, coffee, restaurants, bars, gyms, parks, trails, libraries, bookstores, pharmacies, hospitals, farmers_markets, dog_parks |
| `W_SUMMER`, `W_WINTER`, `W_HOUSING`, `W_PLACE`, `W_RISK` | 1 | weights, any number 0 or more; 0 leaves the factor out; only ratios matter |
| the other 13 `W_*` | 0.5 | |

An unknown string value (a `SNOW` of `'heaps'`) makes that fit null, so it drops out and coverage falls; the app
should send only the listed values. When `PLACES` names no category, the places weight is left out of the total too,
so coverage is not lowered for every county.

## The factors

Each fit is 0 to 100. The rule is the field's `#(doc)` and is the rule the app shows.

| Factor | Fit field | Raw value | Rule |
|---|---|---|---|
| Summer heat | `summer_fit` | `july_high_f` | 100 within 2 °F of `SUMMER_HIGH_F`, minus 8 per degree beyond (0 at 14.5 °F off) |
| Winter cold | `winter_fit` | `jan_low_f` | 100 within 3 °F of `WINTER_LOW_F`, minus 5 per degree beyond (0 at 23 °F off) |
| Snow | `snow_fit` | `annual_snow_in` | none: 100 at 2 in or less, minus 3 per inch. some: 100 from 10 to 40 in, minus 8 per inch below 10, minus 2 per inch above 40. lots: 100 at 60 in or more, minus 2 per inch below |
| Muggy summers | `muggy_fit` | `july_dewpoint_f` | 100 at a 55 °F dew point or below, minus 5 per degree (50 at 65, 25 at 70, 0 at 75) |
| Heat in the future | `future_heat_fit` | `hot_days_95f_added` | 100 when the models add 5 or fewer days over 95 °F by 2040-2069 (SSP2-4.5) against their own 1991-2020, minus 2 per extra day (0 at 55) |
| Housing cost | `housing_fit` | `housing_cost_usd` | ACS median rent (rent) or median home value (buy) against the budget: 100 at or under, minus 2 per 1% over (0 at 50% over) |
| Property tax | `property_tax_fit` | `property_tax_rate` | 100 minus the rate's percentile: share of counties with a higher rate |
| City or country | `place_fit` | `place_type` | 100 same type, 50 one step away, 10 two, 0 three (big city, suburb or small city, small town, rural) |
| Crowd age | `crowd_fit` | `median_age` | younger: 100 at 37 or under; mixed: 100 from 39 to 44; older: 100 at 46 or over; minus 8 per year outside |
| Growing or steady | `growth_fit` | `net_migration_per_1k_yearly` | growing: its percentile. steady: 100 within 3 per 1,000 a year of zero, minus 5 per 1 beyond |
| Disaster risk | `risk_fit` | `loss_rate_percentile` | 100 minus FEMA's expected annual loss rate percentile (size-free). `risk_score`, FEMA's composite, is shown, not scored |
| Air | `air_fit` | `air_bad_days_per_year` | 100 minus the percentile of bad air days among monitored counties; null with no monitor or under 300 monitored days |
| Doctors | `doctors_fit` | `doctors_per_100k` (`doctors_per_100k_steadied`) | percentile of the steadied rate |
| Internet | `broadband_fit` | `share_broadband` | percentile (subscriptions of any kind, not speed) |
| Short commutes | `commute_fit` | `mean_commute_min` | 100 minus the percentile |
| Near a National Park | `park_fit` | `dist_national_park_mi` | 100 within 30 miles, minus 1 per 2 miles beyond (0 at 230) |
| Near a big airport | `airport_fit` | `dist_airport_mi` | 100 within 30 miles of a 1M+ boardings airport, minus 1 per mile (0 at 130) |
| Everyday places | `places_fit` | `places.<key>_per_10k` on `county` | mean over the picked categories of the percentile of listings per 10,000 people (steadied) |

The match: `match_score` is the weighted mean of the fits that have data; `coverage` is the share of the reader's
weight that had data; `ranking_score = coverage x match_score + (1 - coverage) x 50` orders `top_matches`.

### Choices behind the rules, and why

- **The list is the brief's list, with three changes.** Snow became three presets with stated ranges instead of a
  number, because a reader thinks "some snow", not "25 inches". Heat in the future is the change within the models,
  not their future count, per the coordinator's framing rule (the models' 1991-2020 runs about 8 days hotter than
  NOAA's record), and present heat is left to the summer factor. Live music and theaters is not offered in the
  everyday-places choice, per the coordinator (12 of 20 listings checked were venues); it stays in `amenities`.
- **Percentiles are mid-rank**: the share of counties with a lower value, ties counted half. So the 102 scored counties
  with 0 bad air days get an air fit of 94.8 rather than 89.6 or 100, and the 1,467 counties with no trail listings get about 23 rather than
  0 or 47. They are window functions in `county_ranks` (`rank()` up and down, partitioned by "has a value"), joined
  to `county` as `pct`. National medians are the smallest value at or above the 50th percentile (`national`). Both
  are among counties, not people.
- **Steadied rates** for everyday places and doctors: the count over population plus 10,000. Without it, Loving
  County TX (33 people, 1 coffee listing) is 303 coffee shops per 10,000 and tops the country; steadied it is 1.0,
  the 11th percentile, while San Juan County CO (724 people, 8 listings) stays at the 96th and Gallatin MT (142
  listings) at the 99th. A first version shrank toward the national rate instead, which put tiny counties with no
  trail listings at the 70th percentile for trails; shrinking toward zero keeps every county with no listings at the
  bottom (about 23 for trails). The shown per-10k rate is the plain one; the percentile and the fit use the steadied
  one. The 10,000 is this model's choice. Top doctors after steadying: Montour PA, Charlottesville VA, Olmsted MN.
- **Air floor**: 300 monitored days over 2023-2025, as the air TABLES.md suggests a floor; it leaves 981 of the
  1,000 monitored counties.
- **Place type** (`county.place_type`), this model's rule on USDA's code and density: Big city = metro of 250k+
  (codes 1-2) with 100,000+ people at 1,000+ per square mile, or 1 million+ people; Suburb or small city = any
  metro county (codes 1-3) at 150+ per square mile or with 100,000+ people; Small town = other metro counties and
  codes 4-7; Rural = codes 8-9. Counts: 138 big city (152M people), 564 suburb or small city (121M), 1,387 small
  town (51M), 1,055 rural (11M). Two fixes after checks: a 100,000-people floor on the density route to big city
  moved 16 dense small counties (14 Virginia independent cities such as Bristol and Hopewell, plus Broomfield CO and
  Bristol RI) to suburb or small city; and, at the coordinator's request, a metro county with 100,000+ people is at
  least suburb or small city whatever its density, which moved 72 counties up from small town. Those 72, largest
  first: Kern CA, Washoe NV, Tulare CA, Pinal AZ, Monterey CA, Lane OR, Larimer CO, Weld CO, Merced CA, San Luis
  Obispo CA, Webb TX, Yakima WA, Yavapai AZ, Whatcom WA, Dona Ana NM, Jackson OR, Mohave AZ, Benton WA, Yuma AZ, Butte
  CA, Deschutes OR, St. Louis MN, Washington UT, Cass ND, El Dorado CA, Kootenai ID, Shasta CA, Imperial CA, McLean
  IL, Pueblo CO, Yellowstone MT, Maui HI, Madera CA, Stearns MN, Mesa CO, Centre PA, Santa Fe NM, Penobscot ME,
  Sandoval NM, Kings CA, Coconino AZ, Cache UT, Marathon WI, Skagit WA, Linn OR, Bonneville ID, Berkshire MA,
  Rapides LA, Cochise AZ, Gallatin MT, Comanche OK, San Juan NM, Missoula MT, Tom Green TX, Oswego NY, Potter TX,
  Jefferson NY, Pennington SD, Lycoming PA, Matanuska-Susitna AK, Cowlitz WA, Hunt TX, Bastrop TX, Woodbury IA,
  Terrebonne LA, Franklin MO, Highlands FL, Fond du Lac WI, Liberty TX, Laramie WY, Burleigh ND, Garland AR.
- **ranking_score**: added after a check. With `W_AIR: 3` and the rest at defaults, the top 10 by `match_score` was
  nine counties with no air monitor (coverage 0.79), because a reader who said air matters most got counties where
  it was never measured. Ranked by `ranking_score`, the same reader's top 10 is all monitored counties (coverage 1):
  after the final rule changes, Buncombe NC, Lorain OH, Sullivan TN, Chesterfield VA, Licking OH, Wythe VA, Lincoln
  NC, Jessamine KY, Greenville SC, Hanover VA.
  `match_score` itself still leaves missing factors out, as the brief asks; the app shows both and marks "no data".
- **`match` is three query stages, not dimensions on `county`.** Written as dimensions that reuse each other, the
  SQL for one `match` column was 146 KB and `top_matches` failed on the local Publisher with "this query needed more
  memory than the server allows". In stages, each fit is computed once per county; `top_matches` returns in about
  0.4 s. The cost: fields passed through stages lose their docs, so `match` has an `include {}` that re-documents
  them (generated from the docs in `county.malloy` and `match.malloy`; edit both if a doc changes).
- **Housing fit uses the ACS medians**, which cover every county but a few tiny ones and Connecticut; Zillow is for
  display and trend (`zillow_value_usd`, changes over 1 and 5 years, `zillow_rent_usd`), null where Zillow has none.
- **Migration**: the growing fit uses the average yearly net per 1,000 over the year spans with data (needs 3 of 5),
  so Connecticut, missing two spans, still scores. The 5-year sum is shown only when all five spans exist.
- **Permits per 1,000** need all 12 latest months reported; otherwise null.
- **Friend ties**: `strength_for_distance` (the table's `relative_to_distance`) is shown only when both counties have
  10,000+ people. This model's cut, because the TABLES.md caveat names small-county pairs as the extreme ratios.
- **Biggest gainers and losers** use counties of 20,000+ people (this model's floor).
- **Disaster risk is size-free.** FEMA's composite `risk_score` grows with what a county has to lose: every county
  of 1 million+ people scores 91.7 or more, so a fit on it was near 0 for every big city (Hennepin 2, Cook 0, Travis
  2). The risk pipeline added `loss_rate_percentile` (FEMA's ALR_NPCTL, the share of exposed buildings, people and
  crops expected to be lost in a year, ranked across counties) to `risk` and per hazard to `hazards`. `risk_fit` is
  now 100 minus it: Hennepin 91, Travis 79, Cook 72, Miami-Dade 20, Los Angeles 11, Lee FL 4. `risk_score` stays on
  `county`, `match` and `hazards` as a documented display field, and `loss_rate_percentile` is exposed on all three.
- **A county's hazards are ranked by expected yearly loss in dollars** (`hazards -> ranked_for_county`), the hazard
  that costs the county most first. Not by the per-hazard percentile: that says how unusual a hazard is in this
  county, not how big. Ordered by it, Lee FL's top hazard was "Cold wave" (99.5th percentile, $1.8 million a year)
  above hurricanes ($300 million).
- **Counties like this one** now use `loss_rate_percentile` as the risk feature instead of `risk_score`, for the
  same reason; `build_similar.py` was rerun. Travis's and San Francisco's matches are the same counties; Gallatin's
  are Larimer CO, Missoula MT, Teton ID, Bonneville ID and Wasatch UT.

## Reader profiles

`tooling/run_profiles.sh`, top 10 by `ranking_score`, each weighted factor's fit (full output with every factor
below in "Profile output").

- **Balanced (defaults)**: Buncombe NC, Washington TN, Henderson NC, Winchester VA, Hamblen TN, Mesa CO, Jefferson
  WV, Sullivan TN, Lorain OH, Blount TN. Believable: the Asheville area, East Tennessee and the Shenandoah Valley
  are what an 85 °F July, a 25 °F January, some snow and $350,000 describe. Mesa CO (Grand Junction) counts as a
  suburb or small city under the 100,000-people place-type rule. Several have coverage 0.96 (no air monitor).
- **Warm and affordable, small town**: Richland LA, Greenwood SC, Laurens GA, Natchitoches LA, Tift GA, Pike AL,
  Lamar MS, Lincoln LA, Franklin LA, Webster LA. Believable for the settings: warm, cheap Deep South small towns,
  all with coverage 1, and their future-heat fits are low at weight 0.5. Chattahoochee GA (mostly a military base)
  was second before the steadying change and is no longer in the top 10.
- **Remote worker near mountains**: Sagadahoc ME, Park MT, Larimer CO, Gilpin CO, Knox ME, Gallatin MT, Teller CO,
  Jefferson CO, Kennebec ME, Medina OH. Believable: the Rockies and Maine, near Rocky Mountain, Yellowstone and
  Acadia. Medina OH is the one surprise; its National Park is Cuyahoga Valley. Sagadahoc's park fit (85) is
  Acadia's boundary 60 miles away.
- **Big city, mild, near a big airport**: Multnomah OR, Alameda CA, San Mateo CA, San Francisco CA, Santa Clara CA,
  Orange CA, Contra Costa CA, Los Angeles CA, Santa Cruz CA, King WA (risk has weight 0 here, so unchanged).
  Believable. Los Angeles's summer fit is 30 because its county-wide July high (88.8 °F) includes the inland valleys.

None of the four lists was dominated by counties with thin data or one extreme value; the air-weighted check above is
the case that was, and `ranking_score` is the fix.

## Coverage

Counties (of 3,144) with a fit under the default givens: summer 3,143, winter 3,143, snow 3,123, muggy 3,109,
future heat 3,109, housing 3,139 (buy) or 3,137 (rent), property tax 3,135, place 3,144, crowd 3,144, growth 3,088,
risk 3,144, air 981, doctors 3,144, broadband 3,144, commute 3,143, park 3,144, airport 3,144, places 3,144.
With the default weights, 962 counties have every factor (the gap is almost all air) and the average coverage is
0.97. Per headline field, `run: county -> data_coverage` (zillow 1-year change 3,096; permits per 1,000 3,011).

## Open items and what a reviewer should double-check

1. **Disaster risk: resolved.** The fit now uses FEMA's size-free loss rate percentile (see "Disaster risk is
   size-free" above). The famous-counties check has Los Angeles and Lee FL added for it.
2. **Doctor counts may not be publishable.** The health TABLES.md quotes HRSA: AMA and AHA data "may not be copied or
   reproduced in whole or in part without the prior consent of the copyright owner", and says showing them in a
   public app needs that answered first. The model uses `primary_care_per_100k` in the doctors fit and the profile.
   If the answer is no, drop the doctors factor (weight 0 and remove the field from the views).
3. **New tables to load before publish**: `heat_future` and `similar_counties` are in `tooling/tables.txt`, so
   `tooling/load_tables.sh` will load them, but they are not in Credible's database yet. `tables.malloy` already
   names `where_to_live__heat_future` and `where_to_live__similar_counties`.
4. **Not run against Credible.** Everything was checked on a local Publisher over Parquet. The model has no
   DuckDB-only functions that I know of (regex match on a given, `rank()`, `first_value()`, `months()`), but the
   community database's dialect was not tested.
5. **Speed on Credible.** A `match` query rebuilds `county` (17 joins, two passes of the percentile windows) every
   time: about 0.4 s locally. If it is slow on Credible, `county` (no givens) is the source to materialize.
6. **Rules that are this model's choices**: every slope and threshold in the factor table, the place-type cut-offs,
   the 10,000 steadying, the 300-day air floor, the 10,000-person friend-tie floor and the 20,000-person migration
   floor. Each is in its field's doc.
7. **Numbers that look odd but are the data's**: San Francisco's Zillow value up 18.3% in a year (the table has
   $1.25M in Nov 2025 and $1.48M in Nov 2026); Travis, Hennepin, Miami-Dade and King lose people in the IRS files
   (domestic county-to-county moves only; no arrivals from abroad); Alaska and mountain counties read cool and snowy
   (area averages, station means); a "West Yellowstone Lodging" listed among Gallatin's gyms (Overture listing).
8. **Docs with a date in them**: a few docs say "November 2026", "2023-2024" or "2025" where the data's vintage is
   fixed. A refresh would leave those words stale while the numbers move.
9. **Not built**: a long "factor, fit, weight" breakdown view (Malloy has no unpivot without a table; the app reads
   the wide `county_fit` row), and no README or community card (the app agent's job).

## Hand-off to the app

- Query `index.malloy`. Pages: `match` (`top_matches`, `map_scores`, `county_fit`, `kpis`) with the reader's
  givens; `county` (`profile`, `distribution`, `state_summary`, `biggest_gainers`, `biggest_losers`,
  `data_coverage`, `data_facts`, `records`); per county, add `+ { where: fips = '<fips>' }` to `climate_monthly ->
  by_month`, `hazards -> ranked_for_county`, `heat_future -> added_vs_now`, `amenities -> places_in_county`,
  `home_values -> value_by_month`, `rents -> rent_by_month`, `permits -> permits_by_month`, `permits_annual ->
  permits_by_year`, `move_totals -> moves_by_year`, `friend_ties -> top_ties` / `surprising_ties`,
  `similar_counties -> most_similar`; and `to_fips` / `from_fips` on `moves -> came_from_latest`, `came_from_5yr`,
  `went_to_latest`, `went_to_5yr`.
- Search: `county.county_label` and `county_name` carry `#(index)`.
- Credits each source needs are in the source docs and the pipeline TABLES.md files (FEMA's endorsement line, the
  Overture/Foursquare lines, CRIS CC BY 4.0, Zillow, PRISM's access date).

## View output (every view, first rows, Travis County where a county is needed)

From `tooling/check_views.sh 2`, all 30 views with no errors. Long rows are cut at 600 characters.

```
### run: match -> kpis
[{"county_count":3144,"counties_scored":3144,"counties_fully_covered":962,"share_fully_covered":0.3059796437659033,"avg_coverage":0.9677231994689547,"best_match_score":88.36528127319568,"avg_match_score":60.46833213649828,"zillow_latest_month":"2026-11-01T00:00:00.000Z"}]

### run: match -> top_matches + { limit: 2 }
[{"fips":"37021","county_label":"Buncombe County, NC","state_abbr":"NC","place_type":"Suburb or small city","population":274360,"match_score":87.18207868491012,"coverage":1,"ranking_score":87.18207868491012,"summer_fit":90.39999999999998,"july_high_f":81.8,"winter_fit":100,"jan_low_f":25.9,"snow_fit":100,"annual_snow_in":12.5,"muggy_fit":53.500000000000014,"july_dewpoint_f":64.3,"future_heat_fit":100,"hot_days_95f_added":2.5999999999999996,"housing_fit":76.11428571428571,"housing_cost_usd":391800,"property_tax_fit":76.1327377153797,"property_tax_rate":0.005671260847371107,"place_fit":100,"crow
{"fips":"47179","county_label":"Washington County, TN","state_abbr":"TN","place_type":"Suburb or small city","population":136261,"match_score":88.36528127319568,"coverage":0.9565217391304348,"ranking_score":86.69722556566543,"summer_fit":100,"july_high_f":86.4,"winter_fit":100,"jan_low_f":27.3,"snow_fit":94.4,"annual_snow_in":9.3,"muggy_fit":47.5,"july_dewpoint_f":65.5,"future_heat_fit":93.2,"hot_days_95f_added":8.4,"housing_fit":100,"housing_cost_usd":249000,"property_tax_fit":81.94001276324187,"property_tax_rate":0.005228915662650603,"place_fit":100,"crowd_fit":100,"median_age":40.2,"growth_

### run: match -> map_scores + { limit: 2 }
[{"fips":"01001","county_label":"Autauga County, AL","match_score":57.96950019533505,"coverage":0.9565217391304348,"ranking_score":57.62300018684222},
{"fips":"01003","county_label":"Baldwin County, AL","match_score":62.64635631752385,"coverage":1,"ranking_score":62.64635631752385}]

### run: match -> county_fit + { where: fips = "48453" }
[{"fips":"48453","county_label":"Travis County, TX","match_score":44.28308538206121,"coverage":1,"ranking_score":44.28308538206121,"weight_with_data":11.5,"weight_total":11.5,"summer_fit":30.399999999999977,"july_high_f":95.7,"w_summer":1,"winter_fit":48.500000000000014,"jan_low_f":38.3,"w_winter":1,"snow_fit":21.599999999999994,"annual_snow_in":0.2,"w_snow":0.5,"muggy_fit":28.500000000000014,"july_dewpoint_f":69.3,"w_muggy":0.5,"future_heat_fit":37,"hot_days_95f_added":36.5,"w_future_heat":0.5,"housing_fit":1.142857142857153,"housing_cost_usd":523000,"housing_budget_usd":350000,"w_housing":1,

### run: county -> profile + { where: fips = "48453" }
[{"fips":"48453","county_label":"Travis County, TX","county_name":"Travis County","state_abbr":"TX","state_name":"Texas","place_type":"Big city","rucc_label":"Big metro","risk_rating":"Relatively High","nearest_national_park":"Big Bend National Park","nearest_airport":"AUS Austin-Bergstrom International","zillow_value_usd":451632.8,"zillow_value_change_5y":-0.16008936327458057,"zillow_rent_usd":1576.06,"zillow_rent_change_1y":0.013517337174606459,"net_migration_latest":-8201,"net_migration_5yr":-36962,"net_migration_per_1k":-6.166095871099198,"homes_permitted_12m":12619,"doctors_per_100k":97,"

### run: county -> distribution + { limit: 2 }
[{"fips":"01001","county_label":"Autauga County, AL","state_abbr":"AL","place_type":"Small town","july_high_f":91.7,"jan_low_f":35.1,"july_dewpoint_f":71.1,"annual_snow_in":0.2,"hot_days_95f_added":30,"median_gross_rent_usd":1263,"median_home_value_usd":207200,"property_tax_rate":0.003026061776061776,"median_household_income_usd":72481,"zillow_value_change_1y":0.029688036333492818,"population":59947,"pop_density_per_sqmi":100.84362987946942,"median_age":39,"net_migration_per_1k_yearly":8.474152167748178,"permits_per_1k_12m":3.586501409578461,"risk_score":57.56997455470738,"air_bad_days_per_yea
{"fips":"01003","county_label":"Baldwin County, AL","state_abbr":"AL","place_type":"Suburb or small city","july_high_f":91,"jan_low_f":40.7,"july_dewpoint_f":72.7,"annual_snow_in":0.1,"hot_days_95f_added":30.1,"median_gross_rent_usd":1277,"median_home_value_usd":316900,"property_tax_rate":0.003029346797096876,"median_household_income_usd":78775,"zillow_value_change_1y":0.002072548637618743,"population":246989,"pop_density_per_sqmi":155.35032744527274,"median_age":43.9,"net_migration_per_1k_yearly":22.12487195786047,"permits_per_1k_12m":13.449991700035223,"risk_score":96.72391857506362,"air_bad

### run: county -> state_summary + { limit: 2 }
[{"state_abbr":"CA","state_name":"California","county_count":58,"total_population":39287377,"july_high_f_for_residents":88.82606203259637,"jan_low_f_for_residents":40.04031636166497,"home_value_for_residents_usd":800086.2380860907,"rent_for_residents_usd":2041.840512674498,"net_migration_latest_total":-192103},
{"state_abbr":"TX","state_name":"Texas","county_count":254,"total_population":30188424,"july_high_f_for_residents":94.636968597632,"jan_low_f_for_residents":38.798538055514236,"home_value_for_residents_usd":290988.21867806447,"rent_for_residents_usd":1385.8059714931387,"net_migration_latest_total":64852}]

### run: county -> biggest_gainers + { limit: 2 }
[{"fips":"04021","county_label":"Pinal County, AZ","population":469006,"net_migration_latest":29877,"net_migration_per_1k":63.702809772156435,"net_migration_5yr":88765},
{"fips":"51075","county_label":"Goochland County, VA","population":26410,"net_migration_latest":1449,"net_migration_per_1k":54.86558121923514,"net_migration_5yr":4958}]

### run: county -> biggest_losers + { limit: 2 }
[{"fips":"20061","county_label":"Geary County, KS","population":35815,"net_migration_latest":-975,"net_migration_per_1k":-27.22323049001815,"net_migration_5yr":-5872},
{"fips":"31047","county_label":"Dawson County, NE","population":24202,"net_migration_latest":-529,"net_migration_per_1k":-21.85769771093298,"net_migration_5yr":-1251}]

### run: county -> data_coverage
[{"county_count":3144,"july_high_f_counties":3143,"jan_low_f_counties":3143,"july_dewpoint_f_counties":3109,"annual_snow_in_counties":3123,"hot_days_95f_added_counties":3109,"median_gross_rent_usd_counties":3137,"median_home_value_usd_counties":3139,"property_tax_rate_counties":3135,"median_household_income_usd_counties":3143,"zillow_value_change_1y_counties":3096,"population_counties":3144,"pop_density_per_sqmi_counties":3144,"median_age_counties":3144,"net_migration_per_1k_yearly_counties":3088,"permits_per_1k_12m_counties":3011,"risk_score_counties":3144,"loss_rate_percentile_counties":3144

### run: county -> data_facts
[{"county_count":3144,"total_population":334922499,"zillow_latest_month":"2026-11-01T00:00:00.000Z","counties_with_zillow_value":3099,"counties_with_air_monitor":981}]

### run: county -> records + { limit: 2 }
[{"fips":"06037","county_label":"Los Angeles County, CA","state_name":"California","population":9808667,"place_type":"Big city","rucc_label":"Big metro","median_age":38.2,"median_household_income_usd":90112,"median_home_value_usd":834200,"median_gross_rent_usd":1954,"property_tax_rate":0.006802924958043635,"july_high_f":88.8,"jan_low_f":40.6,"july_dewpoint_f":50.5,"annual_snow_in":0.1,"risk_score":100,"loss_rate_percentile":89.23267326732673,"air_bad_days_per_year":105.90328467153284,"doctors_per_100k":98.8,"share_broadband":0.9298745568864045,"mean_commute_min":30.427509575940647,"dist_nation
{"fips":"17031","county_label":"Cook County, IL","state_name":"Illinois","population":5182090,"place_type":"Big city","rucc_label":"Big metro","median_age":38,"median_household_income_usd":83498,"median_home_value_usd":324500,"median_gross_rent_usd":1435,"property_tax_rate":0.019078582434514636,"july_high_f":83.7,"jan_low_f":16.9,"july_dewpoint_f":62.8,"annual_snow_in":35.2,"risk_score":99.96819338422391,"loss_rate_percentile":28.279702970297027,"air_bad_days_per_year":23.31204379562044,"doctors_per_100k":124.7,"share_broadband":0.9063883479428444,"mean_commute_min":31.456945315579652,"dist_na

### run: climate_monthly -> by_month + { where: fips = "48453" }
[{"month_number":1,"month_name":"Jan","high_f":61.9,"low_f":38.3,"precip_month_in":2.46},
{"month_number":2,"month_name":"Feb","high_f":65.8,"low_f":42.5,"precip_month_in":2.1},

### run: hazards -> ranked_for_county + { where: fips = "48453" }
[{"hazard":"Inland flooding","expected_annual_loss_usd":214189302.1228621,"loss_rate_percentile":45.42079207920792,"risk_score":98.34605597964376,"risk_rating":"Relatively High","annualized_frequency":5.464285714285714},
{"hazard":"Tornado","expected_annual_loss_usd":95874011.66538921,"loss_rate_percentile":25.333333333333336,"risk_score":99.68193384223919,"risk_rating":"Very High","annualized_frequency":0.5378112954461534},

### run: heat_future -> hot_days_by_period + { where: fips = "48453" }
[{"scenario":"ssp245","scenario_label":"middle path (SSP2-4.5)","period":"1991-2020","hot_days_90f":116,"hot_days_95f":64.4,"warm_nights_70f":102.9},
{"scenario":"ssp245","scenario_label":"middle path (SSP2-4.5)","period":"2040-2069","hot_days_90f":144.4,"hot_days_95f":100.9,"warm_nights_70f":133.2},

### run: heat_future -> added_vs_now + { where: fips = "48453" }
[{"scenario":"ssp245","scenario_label":"middle path (SSP2-4.5)","period":"1991-2020","hot_days_90f":116,"hot_days_95f":64.4,"warm_nights_70f":102.9,"days_90f_added":0,"days_95f_added":0,"nights_70f_added":0},
{"scenario":"ssp245","scenario_label":"middle path (SSP2-4.5)","period":"2040-2069","hot_days_90f":144.4,"hot_days_95f":100.9,"warm_nights_70f":133.2,"days_90f_added":28.400000000000006,"days_95f_added":36.5,"nights_70f_added":30.299999999999983},

### run: amenities -> places_in_county + { where: fips = "48453" }
[{"category":"Gyms and fitness studios","category_key":"gyms","places":1074,"places_per_10k":8.075096897403412,"national_per_10k":4.87459040486856,"places_pct":98.60006363347121,"is_reader_choice":true,"examples":[{"example_rank":1,"place_name":"24 Hour Fitness"},
{"example_rank":2,"place_name":"F45 Training Soco Lab"},

### run: home_values -> value_by_month + { where: fips = "48453"; order_by: value_month desc }
[{"value_month":"2026-11-01T00:00:00.000Z","home_value_usd":451632.8},
{"value_month":"2026-10-01T00:00:00.000Z","home_value_usd":452294.97},

### run: rents -> rent_by_month + { where: fips = "48453"; order_by: rent_month desc }
[{"rent_month":"2026-11-01T00:00:00.000Z","asking_rent_usd":1576.06},
{"rent_month":"2026-10-01T00:00:00.000Z","asking_rent_usd":1579.82},

### run: permits -> permits_by_month + { where: fips = "48453"; order_by: permit_month desc }
[{"permit_month":"2026-10-01T00:00:00.000Z","homes_permitted":1276,"single_family_permitted":398,"apartments_permitted":860},
{"permit_month":"2026-09-01T00:00:00.000Z","homes_permitted":2530,"single_family_permitted":475,"apartments_permitted":2049},

### run: permits_annual -> permits_by_year + { where: fips = "48453" }
[{"permit_year":2015,"homes_permitted":13824,"single_family_permitted":5652,"apartments_permitted":7808},
{"permit_year":2016,"homes_permitted":13503,"single_family_permitted":7172,"apartments_permitted":6253},

### run: moves -> came_from_latest + { where: to_fips = "48453" }
[{"from_fips":"48491","from_label":"Williamson County, TX","from_state":"TX","people_moved":13881,"returns_moved":8589},
{"from_fips":"48209","from_label":"Hays County, TX","from_state":"TX","people_moved":4412,"returns_moved":2949},

### run: moves -> came_from_5yr + { where: to_fips = "48453" }
[{"from_fips":"48491","from_label":"Williamson County, TX","from_state":"TX","people_moved":67675,"returns_moved":41008,"years_listed":5},
{"from_fips":"48201","from_label":"Harris County, TX","from_state":"TX","people_moved":21193,"returns_moved":14625,"years_listed":5},

### run: moves -> went_to_latest + { where: from_fips = "48453" }
[{"to_fips":"48491","to_label":"Williamson County, TX","to_state":"TX","people_moved":20410,"returns_moved":11710},
{"to_fips":"48209","to_label":"Hays County, TX","to_state":"TX","people_moved":8560,"returns_moved":4697},

### run: moves -> went_to_5yr + { where: from_fips = "48453" }
[{"to_fips":"48491","to_label":"Williamson County, TX","to_state":"TX","people_moved":110078,"returns_moved":61874,"years_listed":5},
{"to_fips":"48209","to_label":"Hays County, TX","to_state":"TX","people_moved":46575,"returns_moved":25058,"years_listed":5},

### run: move_totals -> moves_by_year + { where: fips = "48453" }
[{"year_span":"2019-2020","moved_in":82497,"moved_out":85361,"net_moved":-2864},
{"year_span":"2020-2021","moved_in":83368,"moved_out":91376,"net_moved":-8008},

### run: friend_ties -> top_ties + { where: fips = "48453" }
[{"tie_rank":1,"friend_fips":"48021","friend_label":"Bastrop County, TX","dist_mi":24.7,"scaled_sci":368385,"strength_for_distance":4.64},
{"tie_rank":2,"friend_fips":"48055","friend_label":"Caldwell County, TX","dist_mi":28.4,"scaled_sci":315050,"strength_for_distance":4.52},

### run: friend_ties -> surprising_ties + { where: fips = "48453" }
[{"friend_fips":"48007","friend_label":"Aransas County, TX","dist_mi":152.6,"strength_for_distance":2.98,"tie_rank":33},
{"friend_fips":"48265","friend_label":"Kerr County, TX","dist_mi":100.1,"strength_for_distance":2.54,"tie_rank":23},

### run: similar_counties -> most_similar + { where: fips = "48453" }
[{"similarity_rank":1,"similar_fips":"48121","similar_label":"Denton County, TX","distance":0.2508,"features_compared":10},
{"similarity_rank":2,"similar_fips":"48491","similar_label":"Williamson County, TX","distance":0.2732,"features_compared":10},

### run: amenity_examples -> { where: fips = "48453"; select: category, example_rank, place_name; limit: 3 }
[{"category":"Bars and breweries","example_rank":1,"place_name":"Copperhead Club"},
{"category":"Bars and breweries","example_rank":2,"place_name":"Aussie's Grill & Beach Bar"},
```

## Profile output

```
## balanced
The model's defaults: an 85 F July, a 25 F January, some snow, buying at $350,000, a suburb or small city, a mixed crowd, a growing place, groceries, coffee and parks.
 1 Buncombe County, NC              Suburb or small city  rank 87.2 score 87.2 cov 1.00 | summer=90 winter=100 snow=100 muggy=54 future_heat=100 housing=76 property_tax=76 place=100 crowd=100 growth=61 risk=79 air=95 doctors=99 broadband=76 commute=72 park=100 airport=100 places=83
 2 Washington County, TN            Suburb or small city  rank 86.7 score 88.4 cov 0.96 | summer=100 winter=100 snow=94 muggy=48 future_heat=93 housing=100 property_tax=82 place=100 crowd=100 growth=80 risk=96 air=- doctors=99 broadband=66 commute=69 park=88 airport=68 places=64
 3 Henderson County, NC             Suburb or small city  rank 85.8 score 87.4 cov 0.96 | summer=94 winter=100 snow=83 muggy=49 future_heat=100 housing=99 property_tax=83 place=100 crowd=72 growth=82 risk=82 air=- doctors=89 broadband=73 commute=62 park=97 airport=100 places=81
 4 Winchester city, VA              Suburb or small city  rank 84.3 score 85.8 cov 0.96 | summer=100 winter=100 snow=100 muggy=51 future_heat=84 housing=100 property_tax=54 place=100 crowd=82 growth=7 risk=99 air=- doctors=100 broadband=53 commute=81 park=100 airport=89 places=89
 5 Hamblen County, TN               Suburb or small city  rank 84.1 score 85.6 cov 0.96 | summer=99 winter=100 snow=96 muggy=38 future_heat=86 housing=100 property_tax=93 place=100 crowd=100 growth=80 risk=98 air=- doctors=66 broadband=56 commute=52 park=100 airport=82 places=40
 6 Mesa County, CO                  Suburb or small city  rank 83.9 score 83.9 cov 1.00 | summer=100 winter=74 snow=100 muggy=100 future_heat=82 housing=84 property_tax=95 place=100 crowd=100 growth=71 risk=93 air=53 doctors=96 broadband=89 commute=85 park=90 airport=0 places=70
 7 Jefferson County, WV             Suburb or small city  rank 83.9 score 85.4 cov 0.96 | summer=100 winter=100 snow=100 muggy=50 future_heat=82 housing=100 property_tax=81 place=100 crowd=100 growth=86 risk=78 air=- doctors=88 broadband=88 commute=2 park=98 airport=97 places=53
 8 Sullivan County, TN              Suburb or small city  rank 83.8 score 83.8 cov 1.00 | summer=100 winter=100 snow=78 muggy=47 future_heat=93 housing=100 property_tax=75 place=100 crowd=92 growth=81 risk=90 air=78 doctors=96 broadband=58 commute=66 park=83 airport=54 places=45
 9 Lorain County, OH                Suburb or small city  rank 83.7 score 83.7 cov 1.00 | summer=99 winter=91 snow=89 muggy=63 future_heat=90 housing=100 property_tax=16 place=100 crowd=100 growth=72 risk=96 air=83 doctors=78 broadband=65 commute=40 park=100 airport=100 places=58
10 Blount County, TN                Suburb or small city  rank 83.0 score 83.0 cov 1.00 | summer=100 winter=96 snow=76 muggy=40 future_heat=85 housing=100 property_tax=89 place=100 crowd=100 growth=88 risk=70 air=45 doctors=82 broadband=77 commute=41 park=100 airport=100 places=55

## warm_affordable_small_town
Warm and affordable, small town: hot summers are fine, mild winters matter most, no snow, buying under $250,000, a small town, low disaster risk and a doctor nearby.
 1 Richland Parish, LA              Small town            rank 92.7 score 92.7 cov 1.00 | summer=100 winter=97 snow=100 future_heat=34 housing=100 property_tax=99 place=100 risk=83 doctors=78 places=82
 2 Greenwood County, SC             Small town            rank 91.5 score 91.5 cov 1.00 | summer=100 winter=83 snow=100 future_heat=64 housing=100 property_tax=80 place=100 risk=85 doctors=95 places=80
 3 Laurens County, GA               Small town            rank 91.4 score 91.4 cov 1.00 | summer=100 winter=99 snow=100 future_heat=51 housing=100 property_tax=65 place=100 risk=84 doctors=90 places=69
 4 Natchitoches Parish, LA          Small town            rank 90.7 score 90.7 cov 1.00 | summer=100 winter=100 snow=100 future_heat=36 housing=100 property_tax=90 place=100 risk=78 doctors=66 places=71
 5 Tift County, GA                  Small town            rank 90.3 score 90.3 cov 1.00 | summer=100 winter=100 snow=100 future_heat=43 housing=100 property_tax=46 place=100 risk=80 doctors=89 places=94
 6 Pike County, AL                  Small town            rank 90.0 score 90.0 cov 1.00 | summer=100 winter=96 snow=100 future_heat=51 housing=100 property_tax=99 place=100 risk=75 doctors=55 places=69
 7 Lamar County, MS                 Small town            rank 89.8 score 89.8 cov 1.00 | summer=100 winter=100 snow=100 future_heat=34 housing=100 property_tax=65 place=100 risk=55 doctors=96 places=89
 8 Lincoln Parish, LA               Small town            rank 89.7 score 89.7 cov 1.00 | summer=100 winter=89 snow=100 future_heat=43 housing=100 property_tax=88 place=100 risk=85 doctors=71 places=64
 9 Franklin Parish, LA              Small town            rank 89.6 score 89.6 cov 1.00 | summer=100 winter=100 snow=100 future_heat=33 housing=100 property_tax=98 place=100 risk=65 doctors=52 places=90
10 Webster Parish, LA               Small town            rank 89.6 score 89.6 cov 1.00 | summer=100 winter=91 snow=100 future_heat=44 housing=100 property_tax=95 place=100 risk=58 doctors=69 places=94

## remote_worker_mountains
Remote worker near mountains with fast internet: a cool summer, real winters with lots of snow, a National Park close, broadband, trails and coffee, an airport within reach, buying up to $500,000.
 1 Sagadahoc County, ME             Small town            rank 91.9 score 91.9 cov 1.00 | summer=100 winter=100 snow=100 muggy=76 housing=100 place=100 risk=72 broadband=95 park=85 airport=99 places=86
 2 Park County, MT                  Small town            rank 90.9 score 90.9 cov 1.00 | summer=88 winter=100 snow=100 muggy=100 housing=100 place=100 risk=50 broadband=75 park=96 airport=100 places=97
 3 Larimer County, CO               Suburb or small city  rank 89.8 score 89.8 cov 1.00 | summer=100 winter=100 snow=100 muggy=100 housing=72 place=50 risk=73 broadband=92 park=100 airport=80 places=92
 4 Gilpin County, CO                Small town            rank 89.0 score 89.0 cov 1.00 | summer=60 winter=100 snow=100 muggy=100 housing=70 place=100 risk=12 broadband=93 park=100 airport=87 places=93
 5 Knox County, ME                  Small town            rank 88.6 score 88.6 cov 1.00 | summer=85 winter=100 snow=100 muggy=79 housing=100 place=100 risk=84 broadband=76 park=100 airport=64 places=95
 6 Gallatin County, MT              Suburb or small city  rank 87.9 score 87.9 cov 1.00 | summer=98 winter=100 snow=100 muggy=100 housing=33 place=50 risk=79 broadband=93 park=95 airport=100 places=97
 7 Teller County, CO                Small town            rank 87.5 score 87.5 cov 1.00 | summer=82 winter=87 snow=98 muggy=100 housing=100 place=100 risk=8 broadband=90 park=77 airport=100 places=95
 8 Jefferson County, CO             Suburb or small city  rank 87.3 score 87.3 cov 1.00 | summer=98 winter=100 snow=100 muggy=100 housing=45 place=50 risk=20 broadband=98 park=96 airport=100 places=87
 9 Kennebec County, ME              Small town            rank 87.0 score 87.0 cov 1.00 | summer=100 winter=89 snow=100 muggy=80 housing=100 place=100 risk=71 broadband=81 park=85 airport=71 places=89
10 Medina County, OH                Suburb or small city  rank 86.9 score 86.9 cov 1.00 | summer=93 winter=93 snow=81 muggy=63 housing=100 place=50 risk=98 broadband=91 park=100 airport=100 places=61

## big_city_mild_airport
Big city, mild climate, near a big airport: a 78 F July, a 40 F January, no snow, renting at up to $2,500, restaurants, coffee and bars.
 1 Multnomah County, OR             Big city              rank 97.4 score 97.4 cov 1.00 | summer=100 winter=88 snow=90 muggy=100 housing=100 place=100 airport=100 places=99
 2 Alameda County, CA               Big city              rank 95.2 score 95.2 cov 1.00 | summer=74 winter=100 snow=100 muggy=100 housing=100 place=100 airport=100 places=84
 3 San Mateo County, CA             Big city              rank 94.0 score 94.0 cov 1.00 | summer=84 winter=100 snow=100 muggy=100 housing=66 place=100 airport=100 places=82
 4 San Francisco County, CA         Big city              rank 92.5 score 92.5 cov 1.00 | summer=53 winter=95 snow=100 muggy=100 housing=100 place=100 airport=100 places=100
 5 Santa Clara County, CA           Big city              rank 91.7 score 91.7 cov 1.00 | summer=70 winter=100 snow=95 muggy=100 housing=71 place=100 airport=100 places=76
 6 Orange County, CA                Big city              rank 90.8 score 90.8 cov 1.00 | summer=74 winter=81 snow=100 muggy=80 housing=100 place=100 airport=100 places=81
 7 Contra Costa County, CA          Big city              rank 90.5 score 90.5 cov 1.00 | summer=52 winter=100 snow=100 muggy=100 housing=100 place=100 airport=100 places=63
 8 Los Angeles County, CA           Big city              rank 88.6 score 88.6 cov 1.00 | summer=30 winter=100 snow=100 muggy=100 housing=100 place=100 airport=100 places=81
 9 Santa Cruz County, CA            Suburb or small city  rank 88.2 score 88.2 cov 1.00 | summer=100 winter=100 snow=100 muggy=100 housing=100 place=50 airport=100 places=85
10 King County, WA                  Big city              rank 87.0 score 87.0 cov 1.00 | summer=71 winter=75 snow=32 muggy=100 housing=100 place=100 airport=100 places=94
```
