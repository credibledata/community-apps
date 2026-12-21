# Famous-counties check

Raw values and fits for 14 counties a reader knows, for the balanced reader (the model's default givens). Made with
`tooling/famous.sh` against the local Publisher on 2026-12-18; every number below is a query result. A line under each
says whether it looks right.

Fits are 0-100. The balanced reader wants an 85 °F July, a 25 °F January, some snow (10-40 in), to buy at $350,000, a
suburb or small city, a mixed crowd, a growing place, and groceries, coffee and parks.

### Hennepin County, MN (27053)
- Big city (Big metro), 1,269,496 people, 2,291 per sq mi. Balanced reader: match 63.2, coverage 1.00
- Climate: July high 82.2 °F (fit 94), January low 6.0 °F (fit 20), snow 52.8 in (some-snow fit 74), July dew point 61.6 °F (fit 67), 10.4 more days over 95 °F by mid-century (fit 89)
- Cost: ACS home value $392,900 (buy-at-$350k fit 75), ACS rent $1,487, Zillow value $378,234 (0.9% in a year), Zillow rent $1,758, tax rate 1.14% (fit 26)
- Place: suburb fit 50; median age 37.6 (mixed-crowd fit 89); net migration -3.0 per 1,000 in 2023-24 and -9.9 a year on average (growing fit 5); 2.7 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 8.8 (risk fit 91; FEMA risk score 98.3, shown only), 10.3 bad air days a year (fit 9), 154 primary care doctors per 100,000 (fit 98)
- Daily life: broadband 92.8% (fit 90), commute 21.9 min (fit 66), 233 mi to Voyageurs National Park (fit 0), 10 mi to a 1M+ airport (fit 100), coffee 6.0 per 10,000 (percentile 91), trails percentile 69; groceries, coffee and parks fit 79
- **Looks right.** Cold January (6 °F) and 53 in of snow match Minneapolis. Disaster risk fit 91: FEMA's loss rate percentile is 8.8, so Hennepin loses a small share of what it has to hazards, although its dollar-based risk score is 98.3. The IRS shows Hennepin losing people to other counties every year (domestic moves only; IRS leaves out arrivals from abroad).

### Gallatin County, MT (30031)
- Suburb or small city (Small metro), 124,074 people, 48 per sq mi. Balanced reader: match 69.8, coverage 1.00
- Climate: July high 77.8 °F (fit 58), January low 12.6 °F (fit 53), snow 96.6 in (some-snow fit 0), July dew point 41.1 °F (fit 100), 3.7 more days over 95 °F by mid-century (fit 100)
- Cost: ACS home value $667,600 (buy-at-$350k fit 0), ACS rent $1,694, Zillow value $687,334 (0.7% in a year), Zillow rent $2,206, tax rate 0.59% (fit 73)
- Place: suburb fit 100; median age 34.2 (mixed-crowd fit 62); net migration 0.3 per 1,000 in 2023-24 and 2.2 a year on average (growing fit 48); 14.7 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 20.8 (risk fit 79; FEMA risk score 81.0, shown only), 0.0 bad air days a year (fit 95), 83 primary care doctors per 100,000 (fit 84)
- Daily life: broadband 93.3% (fit 93), commute 18.3 min (fit 87), 40 mi to Yellowstone National Park (fit 95), 7 mi to a 1M+ airport (fit 100), coffee 11.4 per 10,000 (percentile 99), trails percentile 95; groceries, coffee and parks fit 86
- **Looks right.** Yellowstone 40 miles away, BZN 7 miles, ACS home value $667,600 and 14.7 homes permitted per 1,000 people fit Bozeman. July high 77.8 °F is a county average that includes mountains (Bozeman itself is warmer); the snow figure averages valley and mountain stations.

### Cook County, IL (17031)
- Big city (Big metro), 5,182,090 people, 5,484 per sq mi. Balanced reader: match 69.7, coverage 1.00
- Climate: July high 83.7 °F (fit 100), January low 16.9 °F (fit 75), snow 35.2 in (some-snow fit 100), July dew point 62.8 °F (fit 61), 11.4 more days over 95 °F by mid-century (fit 87)
- Cost: ACS home value $324,500 (buy-at-$350k fit 100), ACS rent $1,435, Zillow value $339,688 (6.1% in a year), Zillow rent $2,176, tax rate 1.91% (fit 4)
- Place: suburb fit 50; median age 38.0 (mixed-crowd fit 92); net migration -6.7 per 1,000 in 2023-24 and -11.7 a year on average (growing fit 3); 0.9 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 28.3 (risk fit 72; FEMA risk score 100.0, shown only), 23.3 bad air days a year (fit 2), 125 primary care doctors per 100,000 (fit 96)
- Daily life: broadband 90.6% (fit 78), commute 31.5 min (fit 11), 28 mi to Indiana Dunes National Park (fit 100), 6 mi to a 1M+ airport (fit 100), coffee 5.7 per 10,000 (percentile 90), trails percentile 55; groceries, coffee and parks fit 77
- **Looks right.** 1.91% property tax and a 31.5 minute commute are Cook's known costs. Risk fit 72 (loss rate percentile 28.3) instead of 0 under the dollar-based score. 23 bad air days a year comes from EPA's worst-monitor-per-day rule over 2023-2025.

### Maricopa County, AZ (04013)
- Big city (Big metro), 4,559,748 people, 496 per sq mi. Balanced reader: match 53.3, coverage 1.00
- Climate: July high 104.5 °F (fit 0), January low 40.7 °F (fit 36), snow 0.0 in (some-snow fit 20), July dew point 53.3 °F (fit 100), 22.0 more days over 95 °F by mid-century (fit 66)
- Cost: ACS home value $452,800 (buy-at-$350k fit 41), ACS rent $1,708, Zillow value $448,785 (-1.1% in a year), Zillow rent $1,704, tax rate 0.44% (fit 90)
- Place: suburb fit 50; median age 37.6 (mixed-crowd fit 89); net migration -3.1 per 1,000 in 2023-24 and 2.6 a year on average (growing fit 51); 6.0 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 39.3 (risk fit 61; FEMA risk score 99.9, shown only), 59.6 bad air days a year (fit 1), 79 primary care doctors per 100,000 (fit 85)
- Daily life: broadband 93.1% (fit 92), commute 26.0 min (fit 36), 93 mi to Saguaro National Park (fit 68), 4 mi to a 1M+ airport (fit 100), coffee 4.5 per 10,000 (percentile 80), trails percentile 79; groceries, coffee and parks fit 51
- **Looks right.** 104.5 °F July (the county is 2 °F cooler than Sky Harbor, as climate TABLES.md says), 0.44% tax and 59.6 bad air days a year (ozone) are Phoenix. Its groceries, coffee and parks fit (51) sits mid-table: listings per person in a sprawling county are near the national median.

### San Francisco County, CA (06075)
- Big city (Big metro), 830,235 people, 17,784 per sq mi. Balanced reader: match 48.1, coverage 1.00
- Climate: July high 70.1 °F (fit 0), January low 44.0 °F (fit 20), snow 0.0 in (some-snow fit 20), July dew point 53.5 °F (fit 100), 0.4 more days over 95 °F by mid-century (fit 100)
- Cost: ACS home value $1,394,500 (buy-at-$350k fit 0), ACS rent $2,476, Zillow value $1,483,139 (18.3% in a year), Zillow rent $4,824, tax rate 0.71% (fit 60)
- Place: suburb fit 50; median age 40.0 (mixed-crowd fit 100); net migration -6.7 per 1,000 in 2023-24 and -23.4 a year on average (growing fit 0); 1.7 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 78.3 (risk fit 22; FEMA risk score 99.5, shown only), 0.5 bad air days a year (fit 82), 228 primary care doctors per 100,000 (fit 100)
- Daily life: broadband 93.0% (fit 91), commute 30.4 min (fit 14), 106 mi to Pinnacles National Park (fit 62), 10 mi to a 1M+ airport (fit 100), coffee 16.8 per 10,000 (percentile 100), trails percentile 77; groceries, coffee and parks fit 95
- **Looks right, one number to double-check.** 70 °F July, no snow, the highest coffee rate and 228 doctors per 100,000 fit San Francisco. The Zillow value is up 18.3% in a year ($1.25M in November 2025 to $1.48M in November 2026); the table has it that way, so it is Zillow's figure, but it is the largest one-year move among these twelve.

### King County, WA (53033)
- Big city (Big metro), 2,287,171 people, 1,081 per sq mi. Balanced reader: match 58.0, coverage 1.00
- Climate: July high 72.4 °F (fit 15), January low 31.9 °F (fit 81), snow 24.7 in (some-snow fit 100), July dew point 49.5 °F (fit 100), 1.0 more days over 95 °F by mid-century (fit 100)
- Cost: ACS home value $859,900 (buy-at-$350k fit 0), ACS rent $2,092, Zillow value $805,907 (-3.8% in a year), Zillow rent $2,275, tax rate 0.83% (fit 48)
- Place: suburb fit 50; median age 37.4 (mixed-crowd fit 87); net migration -5.7 per 1,000 in 2023-24 and -9.3 a year on average (growing fit 5); 4.5 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 77.5 (risk fit 22; FEMA risk score 99.7, shown only), 3.0 bad air days a year (fit 45), 145 primary care doctors per 100,000 (fit 98)
- Daily life: broadband 95.1% (fit 98), commute 27.6 min (fit 27), 32 mi to Mount Rainier National Park (fit 99), 8 mi to a 1M+ airport (fit 100), coffee 9.3 per 10,000 (percentile 98), trails percentile 88; groceries, coffee and parks fit 90
- **Looks right, with the snow caveat.** 72 °F July and a 32 °F January fit Seattle. Snow reads 24.7 in, the mean of the county's weather stations; in a county that runs up into the Cascades that can read high for Seattle (not checked station by station). A no-snow reader sees King at 32.

### Teton County, WY (56039)
- Small town (Small town, far from a metro), 23,396 people, 6 per sq mi. Balanced reader: match 57.3, coverage 1.00
- Climate: July high 72.9 °F (fit 19), January low 7.3 °F (fit 27), snow 166.4 in (some-snow fit 0), July dew point 37.1 °F (fit 100), 0.1 more days over 95 °F by mid-century (fit 100)
- Cost: ACS home value $1,633,900 (buy-at-$350k fit 0), ACS rent $1,904, Zillow value $2,271,665 (6.1% in a year), Zillow rent $4,549, tax rate 0.44% (fit 90)
- Place: suburb fit 50; median age 40.2 (mixed-crowd fit 100); net migration -12.1 per 1,000 in 2023-24 and -3.7 a year on average (growing fit 17); 7.9 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 17.1 (risk fit 83; FEMA risk score 70.6, shown only), 0.7 bad air days a year (fit 81), 116 primary care doctors per 100,000 (fit 85)
- Daily life: broadband 94.0% (fit 95), commute 15.3 min (fit 95), 4 mi to Grand Teton National Park (fit 100), 159 mi to a 1M+ airport (fit 0), coffee 13.3 per 10,000 (percentile 98), trails percentile 100; groceries, coffee and parks fit 97
- **Looks right.** Grand Teton 4 miles, 166 in of snow, $1.63M ACS home value, and the airport fit 0 because Jackson Hole has under 1 million boardings (nearest 1M+ is Bozeman, 159 miles).

### Anchorage Municipality, AK (02020)
- Suburb or small city (Mid-size metro), 288,976 people, 169 per sq mi. Balanced reader: match 57.9, coverage 0.91
- Climate: July high 58.8 °F (fit 0), January low 11.7 °F (fit 49), snow 102.9 in (some-snow fit 0), July dew point none °F (fit none), none more days over 95 °F by mid-century (fit none)
- Cost: ACS home value $395,900 (buy-at-$350k fit 74), ACS rent $1,489, Zillow value $428,653 (5.1% in a year), Zillow rent $1,817, tax rate 1.26% (fit 21)
- Place: suburb fit 100; median age 35.2 (mixed-crowd fit 70); net migration -8.2 per 1,000 in 2023-24 and -12.0 a year on average (growing fit 3); 0.9 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 78.4 (risk fit 22; FEMA risk score 97.4, shown only), 0.3 bad air days a year (fit 89), 150 primary care doctors per 100,000 (fit 98)
- Daily life: broadband 94.5% (fit 97), commute 18.8 min (fit 85), 61 mi to Kenai Fjords National Park (fit 84), 7 mi to a 1M+ airport (fit 100), coffee 10.7 per 10,000 (percentile 99), trails percentile 95; groceries, coffee and parks fit 82
- **Right by the data, cool by design.** Anchorage is a borough average: July high 58.8 °F and 103 in of snow cover a borough that includes the Chugach range; climate TABLES.md shows the same effect on Anchorage's precipitation (68.5 in for the borough, 16.42 in at the airport) and says to read Alaska as area averages. No dew point or future heat (Alaska is outside PRISM and CRIS), so coverage is 0.91 and those factors show no data.

### Miami-Dade County, FL (12086)
- Big city (Big metro), 2,738,356 people, 1,441 per sq mi. Balanced reader: match 47.2, coverage 1.00
- Climate: July high 91.4 °F (fit 65), January low 57.5 °F (fit 0), snow 0.0 in (some-snow fit 20), July dew point 74.8 °F (fit 1), 21.5 more days over 95 °F by mid-century (fit 67)
- Cost: ACS home value $463,000 (buy-at-$350k fit 35), ACS rent $1,829, Zillow value $519,813 (1.0% in a year), Zillow rent $2,755, tax rate 0.81% (fit 50)
- Place: suburb fit 50; median age 40.7 (mixed-crowd fit 100); net migration -19.9 per 1,000 in 2023-24 and -13.6 a year on average (growing fit 2); 4.2 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 79.8 (risk fit 20; FEMA risk score 99.6, shown only), 2.7 bad air days a year (fit 49), 106 primary care doctors per 100,000 (fit 93)
- Daily life: broadband 89.7% (fit 71), commute 30.9 min (fit 12), 9 mi to Biscayne National Park (fit 100), 2 mi to a 1M+ airport (fit 100), coffee 5.2 per 10,000 (percentile 87), trails percentile 48; groceries, coffee and parks fit 80
- **Looks right.** Muggiest July in the list (dew point 74.8 °F, fit 1), a 57.5 °F January, Biscayne 9 miles. Risk fit 20: hurricanes and floods take a large share of what is exposed (loss rate percentile 79.8), so it stays low after the size-free switch, as it should. The IRS net loss (-19.9 per 1,000) is domestic moves only; arrivals from abroad are not in the IRS files.

### Buncombe County, NC (37021)
- Suburb or small city (Mid-size metro), 274,360 people, 418 per sq mi. Balanced reader: match 87.2, coverage 1.00
- Climate: July high 81.8 °F (fit 90), January low 25.9 °F (fit 100), snow 12.5 in (some-snow fit 100), July dew point 64.3 °F (fit 54), 2.6 more days over 95 °F by mid-century (fit 100)
- Cost: ACS home value $391,800 (buy-at-$350k fit 76), ACS rent $1,362, Zillow value $428,905 (-4.7% in a year), Zillow rent $1,697, tax rate 0.57% (fit 76)
- Place: suburb fit 100; median age 42.6 (mixed-crowd fit 100); net migration -0.2 per 1,000 in 2023-24 and 4.6 a year on average (growing fit 61); 12.3 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 21.1 (risk fit 79; FEMA risk score 89.3, shown only), 0.0 bad air days a year (fit 95), 177 primary care doctors per 100,000 (fit 99)
- Daily life: broadband 90.3% (fit 76), commute 21.1 min (fit 72), 26 mi to Great Smoky Mountains National Park (fit 100), 10 mi to a 1M+ airport (fit 100), coffee 7.8 per 10,000 (percentile 96), trails percentile 91; groceries, coffee and parks fit 83
- **Looks right.** Asheville scores 81.2 for the balanced reader and is in that profile's top 10: mild climate, Great Smoky Mountains 26 miles, AVL 10 miles, 177 doctors per 100,000.

### Travis County, TX (48453)
- Big city (Big metro), 1,330,015 people, 1,338 per sq mi. Balanced reader: match 44.3, coverage 1.00
- Climate: July high 95.7 °F (fit 30), January low 38.3 °F (fit 49), snow 0.2 in (some-snow fit 22), July dew point 69.3 °F (fit 29), 36.5 more days over 95 °F by mid-century (fit 37)
- Cost: ACS home value $523,000 (buy-at-$350k fit 1), ACS rent $1,744, Zillow value $451,633 (-3.2% in a year), Zillow rent $1,576, tax rate 1.48% (fit 12)
- Place: suburb fit 50; median age 35.6 (mixed-crowd fit 73); net migration -6.2 per 1,000 in 2023-24 and -5.6 a year on average (growing fit 12); 9.5 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 20.5 (risk fit 79; FEMA risk score 97.7, shown only), 8.0 bad air days a year (fit 15), 97 primary care doctors per 100,000 (fit 90)
- Daily life: broadband 94.3% (fit 96), commute 25.2 min (fit 42), 312 mi to Big Bend National Park (fit 0), 10 mi to a 1M+ airport (fit 100), coffee 6.0 per 10,000 (percentile 91), trails percentile 77; groceries, coffee and parks fit 73
- **Looks right.** 95.7 °F July, 36.5 more days over 95 °F by mid-century, ACS value $523,000 above Zillow's $451,633 (ACS averages owners' estimates over 2020-2024; Zillow's value is down 16% over five years). Net migration is negative because the IRS counts Travis residents moving to Williamson and Hays; it is county-to-county, not metro growth.

### Capitol Planning Region, CT (09110)
- Suburb or small city (Big metro), 977,290 people, 951 per sq mi. Balanced reader: match 71.8, coverage 1.00
- Climate: July high 83.6 °F (fit 100), January low 17.9 °F (fit 80), snow 45.4 in (some-snow fit 89), July dew point 62.0 °F (fit 65), 4.6 more days over 95 °F by mid-century (fit 100)
- Cost: ACS home value $323,700 (buy-at-$350k fit 100), ACS rent $1,411, Zillow value none (no Zillow value), Zillow rent none, tax rate 1.99% (fit 3)
- Place: suburb fit 100; median age 40.0 (mixed-crowd fit 100); net migration -1.5 per 1,000 in 2023-24 and -2.2 a year on average (growing fit 24); 1.3 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 58.0 (risk fit 42; FEMA risk score 97.4, shown only), 7.3 bad air days a year (fit 18), 112 primary care doctors per 100,000 (fit 94)
- Daily life: broadband 91.5% (fit 83), commute 23.6 min (fit 54), 254 mi to Acadia National Park (fit 0), 11 mi to a 1M+ airport (fit 100), coffee 4.5 per 10,000 (percentile 80), trails percentile 85; groceries, coffee and parks fit 79
- **Looks right, and Connecticut works.** No Zillow values (Zillow still uses the old counties) but the ACS fills the housing fit; 1.99% tax and 45 in of snow fit Hartford; climate is the land-weighted mix of Hartford and Tolland counties.

### Los Angeles County, CA (06037)
- Big city (Big metro), 9,808,667 people, 2,416 per sq mi. Balanced reader: match 51.1, coverage 1.00
- Climate: July high 88.8 °F (fit 86), January low 40.6 °F (fit 37), snow 0.1 in (some-snow fit 21), July dew point 50.5 °F (fit 100), 15.2 more days over 95 °F by mid-century (fit 80)
- Cost: ACS home value $834,200 (buy-at-$350k fit 0), ACS rent $1,954, Zillow value $863,996 (-0.1% in a year), Zillow rent $2,783, tax rate 0.68% (fit 62)
- Place: suburb fit 50; median age 38.2 (mixed-crowd fit 94); net migration -8.5 per 1,000 in 2023-24 and -11.3 a year on average (growing fit 3); 3.1 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 89.2 (risk fit 11; FEMA risk score 100.0, shown only), 105.9 bad air days a year (fit 0), 99 primary care doctors per 100,000 (fit 91)
- Daily life: broadband 93.0% (fit 91), commute 30.4 min (fit 14), 59 mi to Channel Islands National Park (fit 86), 11 mi to a 1M+ airport (fit 100), coffee 5.5 per 10,000 (percentile 89), trails percentile 74; groceries, coffee and parks fit 67
- **Looks right.** Risk fit 11 (loss rate percentile 89.2); `hazards -> ranked_for_county` puts earthquake first (about $4.6 billion a year in expected losses), then inland flooding and wildfire. Air fit 0 with 105.9 bad air days a year, the worst in the list. The July high (88.8 °F) is a county-wide average that includes the inland valleys.

### Lee County, FL (12071)
- Big city (Mid-size metro), 817,666 people, 1,047 per sq mi. Balanced reader: match 51.6, coverage 1.00
- Climate: July high 91.9 °F (fit 61), January low 53.2 °F (fit 0), snow 0.0 in (some-snow fit 20), July dew point 74.0 °F (fit 5), 44.3 more days over 95 °F by mid-century (fit 21)
- Cost: ACS home value $362,200 (buy-at-$350k fit 93), ACS rent $1,712, Zillow value $333,881 (-2.3% in a year), Zillow rent $1,772, tax rate 0.79% (fit 52)
- Place: suburb fit 50; median age 49.0 (mixed-crowd fit 60); net migration 9.6 per 1,000 in 2023-24 and 17.5 a year on average (growing fit 92); 13.1 homes permitted per 1,000 in 12 months
- Safety and health: FEMA loss rate percentile 95.6 (risk fit 4; FEMA risk score 99.0, shown only), 0.3 bad air days a year (fit 85), 75 primary care doctors per 100,000 (fit 83)
- Daily life: broadband 92.1% (fit 86), commute 29.4 min (fit 18), 53 mi to Everglades National Park (fit 88), 7 mi to a 1M+ airport (fit 100), coffee 3.8 per 10,000 (percentile 71), trails percentile 54; groceries, coffee and parks fit 58
- **Looks right.** The most hazard-exposed of the 14: loss rate percentile 95.6, risk fit 4, hurricanes first (about $300 million a year in expected losses in `hazards -> ranked_for_county`). Fast-growing (17.5 per 1,000 a year from moves) and older (median age 49).

## What the check changed

- **Disaster risk.** The first run used FEMA's composite risk score. Every county of 1 million or more people scores
  91.7 or higher on it, so the risk fit was near 0 for every big city: Hennepin 2, Cook 0, Travis 2. The risk table
  now carries FEMA's size-free expected loss rate percentile (`loss_rate_percentile`), and the fit is 100 minus it.
  Hennepin is now 91, Cook 72 and Travis 79. The counties hazards really hit stay low: Lee FL 4, Los Angeles 11,
  Miami-Dade 20.
- **Place type.** Gallatin MT (124,000 people, 48 per sq mi) moved from small town to suburb or small city with the
  100,000-people rule.
- Alaska and mountain counties read cool and snowy because NOAA's values are county averages and station means. The
  field docs say so; the app should too.
