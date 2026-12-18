# Moves and friendship ties

Two sources: where people moved (IRS county-to-county migration) and where people's friends are (Meta's Social
Connectedness Index). Built by `build_moves.py` and `build_friend_ties.py` in this folder.

## moves

Grain: one row per year span, origin county and destination county, for flows of 20 or more tax returns.
Key: `year_span`, `from_fips`, `to_fips`. 263,539 rows.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `year_span` | The two filing years compared, `'2019-2020'` to `'2023-2024'`. The address on the year-1 return is the origin, the year-2 return the destination. | text | file name (`countyinflow2324.csv` is 2023-2024) |
| `from_fips` | Origin county | 5-char FIPS | `y1_statefips` + `y1_countyfips` |
| `to_fips` | Destination county | 5-char FIPS | `y2_statefips` + `y2_countyfips` |
| `returns` | Tax returns that moved; close to households | returns | `n1` |
| `people` | People on those returns (filers and dependents) | people | `n2` |
| `agi_usd` | Total adjusted gross income on those returns, from the year-2 return; may be negative | US dollars | `agi` (thousands) x 1,000 |

Rows per year span: 2019-2020 50,484; 2020-2021 52,758; 2021-2022 54,522; 2022-2023 53,614; 2023-2024 52,161.
Destination counties with at least one row: 2,766 to 2,806 per year span; origin counties: 2,810 to 2,842.

**Small flows are not here.** IRS publishes a county-to-county flow only when it has at least 20 returns (users
guide section D: "For the county-to-county migration flows a cell must have at least 20 returns to be shown").
Smaller flows are lumped into "Other flows" rows by region, which this table drops. So this table holds only
flows of 20 returns or more: the smallest `returns` in it is 20. The pairs add up to about 73% of all domestic
movers in `move_totals` each year (72.6% in 2023-2024). A missing pair means "under 20 returns or suppressed", never
zero moves. IRS also removes a return from a cell when it dominates the cell's value; the threshold is not released.

## move_totals

Grain: one row per county and year span. Key: `fips`, `year_span`. 15,700 rows.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | County | 5-char FIPS | `y2_*` in the inflow file, `y1_*` in the outflow file |
| `year_span` | As in `moves` | text | |
| `people_in` | People who moved in from another US county | people | inflow file, row `97`/`000` "Total Migration-US", `n2` |
| `people_out` | People who moved out to another US county | people | outflow file, row `97`/`000`, `n2` |
| `net_people` | `people_in` minus `people_out`; null if either is null | people | computed |
| `returns_in` | Returns that moved in from another US county | returns | inflow `97`/`000`, `n1` |
| `returns_out` | Returns that moved out to another US county | returns | outflow `97`/`000`, `n1` |
| `agi_in_usd` | AGI of the returns that moved in, from their year-2 return | US dollars | inflow `97`/`000`, `agi` x 1,000 |
| `agi_out_usd` | AGI of the returns that moved out, from their year-2 return | US dollars | outflow `97`/`000`, `agi` x 1,000 |
| `people_in_from_other_states` | People who moved in from a different state | people | inflow `97`/`003` "Total Migration-Different State", `n2` |
| `non_mover_people` | People on returns filed in this county both years (a move within the county counts as a non-mover) | people | inflow row whose origin is the county itself, `n2` |
| `non_mover_returns` | Returns filed in this county both years | returns | same row, `n1` |

All totals are domestic: moves to and from abroad (`98`/`000`, `57`) are left out. They are the IRS's own county
totals, which include the flows under 20 returns, so they are larger than the sum of the county's `moves` rows.

Coverage, master counties with a value (of 3,144):

| Year span | people_in | people_out | net_people | people_in_from_other_states | non_mover_people |
|---|---|---|---|---|---|
| 2019-2020 | 3,094 | 3,096 | 3,080 | 2,797 | 3,134 |
| 2020-2021 | 3,093 | 3,089 | 3,080 | 2,830 | 3,134 |
| 2021-2022 | 3,098 | 3,107 | 3,090 | 2,822 | 3,143 |
| 2022-2023 | 3,096 | 3,111 | 3,087 | 2,805 | 3,143 |
| 2023-2024 | 3,091 | 3,102 | 3,084 | 2,799 | 3,143 |

The gaps are small counties whose total row IRS deleted for being under 20 returns, and Connecticut in the first
two year spans.

### Choices the script made

- **Inflow file for the pairs.** Each pair appears twice: in the destination's inflow file and in the origin's
  outflow file. The script checks, every year span, that the two files hold exactly the same pairs with the same
  returns and people; AGI differs by $1,000 on 2 pairs in 2019-2020 and 4 in 2021-2022, which is rounding. It stops
  if they ever disagree. Taking the inflow file alone counts every pair once and loses nothing.
- **Totals from each file's own summary rows**: "in" from the inflow file, "out" from the outflow file. They are not
  sums of pairs, which would miss every flow under 20 returns.
- **Suppressed values** (`-1` in the CSV) become null.
- **Codes.** The 2020-2021 and 2021-2022 CSVs write codes without leading zeros; every code is padded.
- **Connecticut.** 2019-2020 and 2020-2021 use the 8 old counties (09001 to 09015). 2021-2022, 2022-2023 and
  2023-2024 use the 9 planning regions (09110 to 09190), which match the master. The old counties do not nest in the
  planning regions, so old-code rows are dropped, not split: 961 pairs in 2019-2020 and 957 in 2020-2021 (every pair
  with an old CT code at either end), and those two years have no CT rows in `move_totals`.
- **Alaska.** Every year span already uses 02063 Chugach and 02066 Copper River.
- **Kalawao, HI (15005)** is absent from the 2019-2020 and 2022-2023 files.

### Caveats from the IRS users guide (2023-2024)

- Built from Form 1040 returns matched across two filing years. People who do not file are not in it, nor are
  returns that could not be matched across the years.
- The address is a mailing address and may not be where the filer lives.
- From 2022-2023 the IRS changed how it matches returns (about 5% more returns included) and how it applies
  suppression, so 2022-2023 and 2023-2024 are not strictly comparable with earlier year spans.
- Each year span is geocoded with that year's ZIP+4-to-county crosswalk. Revisions move returns between counties
  without anyone moving; IRS says this affects the non-mover totals, not the inflow and outflow totals.

### Source

- Name: SOI Tax Stats, Migration Data, county-to-county inflow and outflow files, 2019-2020 to 2023-2024.
- Publisher: Internal Revenue Service, Statistics of Income Division.
- URL: https://www.irs.gov/statistics/soi-tax-stats-migration-data; files `https://www.irs.gov/pub/irs-soi/countyinflow<YYYY>.csv`
  and `countyoutflow<YYYY>.csv` (`1920`, `2021`, `2122`, `2223`, `2324`); users guides `<YYYY>inpublicmigdoc.pdf`,
  copies in `data-local/raw/irs`.
- Vintage: 2023-2024 is the latest published (downloaded 2026-12-18). Annual.
- Terms: none stated on the data page. A work of the US federal government.
- Credit line: "Source: IRS Statistics of Income, county-to-county migration data, 2019-2020 to 2023-2024."

## friend_ties

Grain: one row per county and one of its 50 strongest ties to another county. Key: `fips`, `friend_fips`
(or `fips`, `rank`). 155,950 rows.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | The county | 5-char FIPS | `user_region` |
| `friend_fips` | The other county | 5-char FIPS | `friend_region` |
| `scaled_sci` | Social Connectedness Index: the relative probability that a Facebook user in `fips` and one in `friend_fips` are friends, scaled by Meta. Symmetric: A to B equals B to A. Comparable across pairs; not a count of friends. | index | `scaled_sci` |
| `rank` | 1 = the strongest tie of `fips` to any other county; up to 50. Ties broken by `friend_fips`. | rank | computed |
| `dist_mi` | Miles between the two counties' internal points (`lat`, `lon` in `counties.parquet`), great circle | miles | computed |
| `relative_to_distance` | How many times stronger this tie is than the county's typical tie at this distance. Null when either county is in Alaska or Hawaii. | ratio | computed, see below |

Coverage: 3,119 of 3,144 master counties have all 50 ties. The 25 master counties not in Meta's file have no rows:
02060, 02282, 08053, 15005, 16033, 30069, 30103, 30109, 31005, 31007, 31009, 31075, 31091, 31103, 31113, 31115, 31117,
31171, 32009, 35021, 48033, 48261, 48269, 48443, 49009 (all very small counties). `relative_to_distance` is filled
on all 153,685 rows with no Alaska or Hawaii end.

### relative_to_distance

Ties fall off with distance, so a county's strongest ties are nearly always its neighbours. This column finds the
ties that are strong for their distance. For each county, the script fits one straight line through all of its
ties to every other lower-48 and DC county: log of `scaled_sci` against log of miles (pairs under 10 miles count as
10). That line is the county's typical tie at each distance. `relative_to_distance` is the actual tie divided by the
line's value at that distance. 1 means typical; 10 means ten times stronger than this county's ties at that
distance usually are.

Read it within one county's list. Because these are each county's 50 strongest ties, nearly all sit above the line:
across the table the median is 5.1 and the 5th to 95th percentiles run 1.3 to 29. The unexpected ties are the
highest values in a county's list. Example, Travis County TX: its top four ties are its neighbours (3.7 to 4.6),
and its highest values are Brewster (9.8), Presidio (9.4) and Jeff Davis (7.8), the Big Bend counties over 330
miles away.

Why one line per county: an earlier version used one national distance curve, and a second added a general
connectedness level per county. Both rated big-city neighbours as far weaker than expected (Travis to Bastrop came
out at 0.1 and 0.03), because a metro's ties fall off with distance much more slowly than a rural county's. The
per-county lines' slopes run from -2.6 to -0.8 (5th to 95th percentile).

Why Alaska and Hawaii get no value: their ties are either a few dozen or a few thousand miles long, and a straight
line across that gap predicted their local ties about 100 times too strong (Hawaii County to Maui came out at 0.01).
Their counties are also left out of every other county's line.

Caution: between two very small counties the index rests on few users and the ratio can be extreme. The highest
values in the table are pairs of small rural counties far apart (Foard County TX to Sweet Grass County MT, 3,904).
The 99th percentile is 79. The master list has no population column, so the script does not screen these out.

### Choices the script made

- The file already uses the master's codes for Connecticut (the 9 planning regions 09110 to 09190) and Alaska
  (02063, 02066), so nothing is translated.
- Rows with either end outside the master list are dropped: Puerto Rico (72xxx) and the island areas (60010, 60050,
  66010, 69110, 78010, 78020, 78030). Self-pairs (a county with itself) are left out of the ranking. 9,725,042
  master-to-master pairs remain from the file's 10,265,616 rows (3,204 regions squared).
- The 245 MB file is read by DuckDB from disk, never loaded whole into pandas.

### Source

- Name: Facebook Social Connectedness Index, `us_counties.csv` (US county-to-county pairs).
- Publisher: AI for Good at Meta, on the Humanitarian Data Exchange.
- URL: https://data.humdata.org/dataset/social-connectedness-index; file
  https://data.humdata.org/dataset/e9988552-74e4-4ff4-943f-c782ac8bca87/resource/97dc352f-c9c5-47d6-a6ef-88709e14006c/download/us_counties.csv
- Vintage: snapshot of Facebook users 2025-12-26 to 2026-01-25 (HDX `dataset_date`).
- Terms: HDX license "Public Domain / No restrictions (CC0)".
- Meta's caveat (HDX metadata): "We do not provide older versions of the Social Connectedness Index as we do not
  recommend it being interpreted as a time series."
- Citations Meta lists for the data: Bailey, Cao, Kuchler, Stroebel and Wong (2018), "Social Connectedness:
  Measurement, Determinants, and Effects", Journal of Economic Perspectives 32(3); and Johnston, Kuchler, Kulkarni
  and Stroebel (2026), "The Social Connectedness Index".
- Credit line: "Friendship ties: Meta Social Connectedness Index (January 2026), via the Humanitarian Data Exchange."
