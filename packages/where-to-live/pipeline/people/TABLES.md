# People tables

Two county tables: `people` (who lives there and what housing costs, from the Census ACS) and `rural_urban`
(how metro or rural, from USDA ERS). Both are keyed by `fips` and hold exactly the 3,144 master counties.

```
pipeline/.venv/bin/python -I pipeline/people/build_people.py       # data-local/tables/people.parquet
pipeline/.venv/bin/python -I pipeline/people/check_people.py       # known-county checks, below
pipeline/.venv/bin/python -I pipeline/people/build_rural_urban.py  # data-local/tables/rural_urban.parquet
```

## people

Grain: one row per master county. Key: `fips`.

Source: U.S. Census Bureau, American Community Survey 2020-2024 5-year estimates, table-based Summary File,
released 2026-01-29 (files dated 29 Jan 2026). One pipe-delimited file per table, no API key:
`https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-<table>.dat`.
Table and line numbers were read from the release's table shells,
`.../table-based-SF/documentation/ACS20245YR_Table_Shells.txt` (cached in `data-local/raw/acs/docs/`).
Rows are kept where `GEO_ID` starts `0500000US`; the last 5 characters are the fips. The files carry the
current county set (Connecticut's 9 planning regions, Alaska's 2019 split), so no crosswalk is needed; the 78
Puerto Rico rows fall away in the join to the master.

Credit to show: "Source: U.S. Census Bureau, American Community Survey 2020-2024 5-year estimates."
Terms: no license text was read for the Summary File. It is a U.S. federal work (17 U.S.C. 105). The Census
API's "uses the Census Bureau Data API" notice does not apply; the API is not used.

Vintage and cadence: yearly. The 2021-2025 5-year release is not out as of 2026-12-18.

All dollar values are in 2024 inflation-adjusted dollars, as the ACS publishes them.

| Column | Meaning | Unit | Source (`<table>_E<line>`) |
|---|---|---|---|
| `fips` | County fips | 5-char text | `GEO_ID` |
| `population` | Total population | people | B01003_E001 |
| `pop_density_per_sqmi` | Population per square mile of land | people / sq mi | B01003_E001 / `counties.land_sqmi` (2024 Gazetteer) |
| `median_age` | Median age | years | B01002_E001 |
| `share_under_18` | Share of people under 18 | 0 to 1 | B01001 lines 3-6 + 27-30, over line 1 |
| `share_65_plus` | Share of people 65 and over | 0 to 1 | B01001 lines 20-25 + 44-49, over line 1 |
| `median_household_income_usd` | Median household income | USD | B19013_E001 |
| `median_gross_rent_usd` | Median gross rent (rent plus utilities), renter units paying cash rent | USD / month | B25064_E001 |
| `median_home_value_usd` | Median value, owner-occupied units (owner's estimate) | USD | B25077_E001 |
| `median_real_estate_tax_usd` | Median real estate taxes paid, owner-occupied units | USD / year | B25103_E001 (open-ended values, see below) |
| `real_estate_tax_open_ended` | `at_least` when the Census reports "$10,000+" (stored as 10000), `less_than` when it reports "less than $200" (stored as 200), else null | text | B25103_E001 with margin -333333333 |
| `effective_property_tax_rate` | **Approximate** effective property tax rate: median tax paid divided by median home value | 0 to 1 per year | `median_real_estate_tax_usd` / B25077_E001 |
| `mean_commute_min` | Mean one-way travel time to work, for workers 16+ who commute (those who work from home are not in either number) | minutes | B08013_E001 (aggregate minutes) / B08303_E001 (workers 16+ who did not work from home) |
| `share_work_from_home` | Share of workers 16+ who worked from home | 0 to 1 | B08301_E021 / B08301_E001 |
| `share_broadband` | Share of households with a broadband subscription of any type (includes cellular data plans and satellite) | 0 to 1 | B28002_E004 / B28002_E001 |
| `share_moved_from_other_county_last_year` | Share of people 1 year and over who lived in a different U.S. county a year ago (other county in the same state, or another state). Moves from abroad are not counted | 0 to 1 | (B07003_E010 + B07003_E013) / B07003_E001 |
| `share_owner_occupied` | Share of occupied housing units that are owner-occupied | 0 to 1 | B25003_E002 / B25003_E001 |
| `share_bachelors_plus` | Share of people 25 and over with a bachelor's, master's, professional or doctorate degree | 0 to 1 | B15003 lines 22-25, over line 1 |

### Choices the script makes

- **Codes the file writes instead of an estimate become null.** -666666666 (too few sample cases to compute),
  -999999999, -888888888, -222222222 and -555555555 when they appear in an estimate column. A margin of
  -555555555 means the estimate is controlled to an official count: margin 0.
- **Open-ended tax medians.** B25103 writes 10001 for "$10,000 or more" and 199 for "less than $200", each with
  margin -333333333; data.census.gov shows them as `10,000+` and `200-` (checked for 34003 and 02013). The table
  stores the bound (10000 or 200) and says which side in `real_estate_tax_open_ended`. 17 counties are
  `at_least` (06041 06085 34003 34013 34019 34025 34027 34031 34035 34039 36059 36061 36079 36087 36103 36119
  51610), so their tax and effective rate are floors. 7 are `less_than` (02013 02050 02066 02158 02188 22123
  46102), so theirs are ceilings. No other median used here hit an open end in a county row.
- **Effective property tax rate is approximate.** A median tax over a median value is not the median of each
  home's tax over its value, and tax is what owners say they paid, while value is what owners think the home is
  worth. It ranks counties well and gives the right order of size (median 0.81%, 1st percentile 0.27%,
  99th 2.29%), but do not quote it as a county's legal rate.
- **Commute** follows the Census's own definition: aggregate minutes over workers who did not work from home.
  It matches the published Data Profile value (DP03_0025E) in all three checks below.
- **Density** uses the 2024 Gazetteer land area from the master table, not the ACS.
- **Moves from abroad** are left out of `share_moved_from_other_county_last_year` (B07003 line 16). This is the
  Data Profile's "Different house in the U.S.: Different county" (DP02_0084PE).

### Coverage (3,144 master counties)

| Column | With a value | Missing, and why |
|---|---|---|
| `population`, `pop_density_per_sqmi`, `median_age`, `share_under_18`, `share_65_plus` | 3,144 | |
| `median_household_income_usd` | 3,143 | 35011 De Baca NM: not computable (-666666666) |
| `median_gross_rent_usd` | 3,137 | 06003 06091 48033 48261 48269 48301 48443: not computable |
| `median_home_value_usd` | 3,139 | 15005 48105 48137 48261 48301: not computable |
| `median_real_estate_tax_usd` | 3,137 | 02068 02164 13239 15005 28055 48261 48301: not computable |
| `effective_property_tax_rate` | 3,135 | the tax gaps plus the home value gaps (union of both) |
| `mean_commute_min` | 3,143 | 48301 Loving TX: no B08013 row in the file |
| `share_work_from_home`, `share_broadband`, `share_moved_from_other_county_last_year`, `share_owner_occupied`, `share_bachelors_plus` | 3,144 | |

The script exits non-zero if any column has more gaps than a small allowance per column (0 for the full
columns, 2 to 12 for the medians), or if the row count differs from the master.

### Which estimates are unreliable in small counties

ACS 5-year county estimates come from a sample, and the margins get wide where few people live. The script
prints, from the margins in the same files, how many counties have a coefficient of variation (CV = margin /
1.645 / estimate) over 30%, a common line past which an estimate should be read as rough. Margins of the derived
shares and ratios use the Census's approximation formulas for sums, proportions and ratios. Margins are not
stored in the table.

| Column | Counties with CV over 30% | of which under 5k people | 5k-20k | 20k-100k | 100k+ | Median CV, counties under 5k |
|---|---|---|---|---|---|---|
| (counties in band) | 3,144 | 319 | 1,004 | 1,206 | 615 | |
| `population` | 2 | 2 | 0 | 0 | 0 | 0.00 |
| `median_age` | 1 | 1 | 0 | 0 | 0 | 0.04 |
| `share_under_18` | 9 | 9 | 0 | 0 | 0 | 0.09 |
| `share_65_plus` | 3 | 3 | 0 | 0 | 0 | 0.09 |
| `median_household_income_usd` | 8 | 8 | 0 | 0 | 0 | 0.10 |
| `median_gross_rent_usd` | 33 | 27 | 6 | 0 | 0 | 0.10 |
| `median_home_value_usd` | 16 | 14 | 2 | 0 | 0 | 0.10 |
| `median_real_estate_tax_usd` | 12 | 11 | 1 | 0 | 0 | 0.09 |
| `effective_property_tax_rate` | 32 | 26 | 6 | 0 | 0 | 0.14 |
| `mean_commute_min` | 26 | 25 | 1 | 0 | 0 | 0.15 |
| `share_work_from_home` | **340** | 132 | 192 | 16 | 0 | 0.28 |
| `share_broadband` | 0 | 0 | 0 | 0 | 0 | 0.03 |
| `share_moved_from_other_county_last_year` | **289** | 181 | 104 | 4 | 0 | 0.33 |
| `share_owner_occupied` | 3 | 3 | 0 | 0 | 0 | 0.04 |
| `share_bachelors_plus` | 12 | 10 | 2 | 0 | 0 | 0.13 |

Read this as: `share_work_from_home` and `share_moved_from_other_county_last_year` are rough in most counties
under 20,000 people (a typical county under 5,000 has a CV near 30% on both); the rent, home value, tax, tax
rate and commute medians are rough in a few dozen of the smallest counties; the rest hold up everywhere.
Population is a controlled count in 3,090 counties (margin 0); the others, such as 48301 Loving TX (33 people,
margin 30), carry sampling error.

### Known-county checks

`check_people.py` compares each column with the Census Bureau's own published value for three counties: the ACS
2020-2024 5-year Data Profiles DP02 to DP05, and table B25103, as data.census.gov serves them to its profile and
table pages (`https://data.census.gov/api/access/data/table?id=ACSDP5Y2024.DP05&g=050XX00US06075` and alike,
cached in `data-local/raw/acs/checks/`). The Data Profiles are computed by the Census, so a match checks the
table and line choices and the arithmetic, not only the download. Shares are compared as percents rounded to
one decimal, as the profiles publish them. Run on 2026-12-18: **42 of 42 matched**, plus the two open-ended
tax annotations.

| Column | Published variable | 06075 San Francisco | 48453 Travis | 30031 Gallatin MT |
|---|---|---|---|---|
| `population` | DP05_0001E | 830,235 = 830,235 | 1,330,015 = 1,330,015 | 124,074 = 124,074 |
| `median_age` | DP05_0018E | 40.0 = 40.0 | 35.6 = 35.6 | 34.2 = 34.2 |
| `share_under_18` | DP05_0019PE | 13.7% = 13.7 | 20.2% = 20.2 | 18.8% = 18.8 |
| `share_65_plus` | DP05_0024PE | 17.6% = 17.6 | 11.0% = 11.0 | 13.6% = 13.6 |
| `median_household_income_usd` | DP03_0062E | 140,970 = 140,970 | 99,611 = 99,611 | 93,528 = 93,528 |
| `mean_commute_min` | DP03_0025E | 30.4 = 30.4 | 25.2 = 25.2 | 18.3 = 18.3 |
| `share_work_from_home` | DP03_0024PE | 31.0% = 31.0 | 30.2% = 30.2 | 15.5% = 15.5 |
| `median_gross_rent_usd` | DP04_0134E | 2,476 = 2,476 | 1,744 = 1,744 | 1,694 = 1,694 |
| `median_home_value_usd` | DP04_0089E | 1,394,500 = 1,394,500 | 523,000 = 523,000 | 667,600 = 667,600 |
| `share_owner_occupied` | DP04_0046PE | 38.2% = 38.2 | 52.1% = 52.1 | 61.1% = 61.1 |
| `share_broadband` | DP02_0154PE | 93.0% = 93.0 | 94.3% = 94.3 | 93.3% = 93.3 |
| `share_bachelors_plus` | DP02_0068PE | 60.3% = 60.3 | 56.6% = 56.6 | 54.3% = 54.3 |
| `share_moved_from_other_county_last_year` | DP02_0084PE | 6.2% = 6.2 | 7.5% = 7.5 | 9.1% = 9.1 |
| `median_real_estate_tax_usd` | B25103_001E | 9,862 = 9,862 | 7,727 = 7,727 | 3,933 = 3,933 |

Open-ended tax: 34003 Bergen NJ, ours `at_least` 10000, published `10001` annotated `10,000+`; 02013 Aleutians
East AK, ours `less_than` 200, published `199` annotated `200-`.

Not checked against a published figure: `pop_density_per_sqmi` (our division, by Gazetteer land area) and
`effective_property_tax_rate` (our division; no Census table publishes it).

## rural_urban

Grain: one row per master county. Key: `fips`.

Source: USDA Economic Research Service, Rural-Urban Continuum Codes 2023,
https://www.ers.usda.gov/data-products/rural-urban-continuum-codes , file
https://www.ers.usda.gov/media/5768/2023-rural-urban-continuum-codes.csv (updated 2024-01-22). Long format, one
row per county per attribute (`FIPS,State,County_Name,Attribute,Value`), Latin-1 encoded.
Credit to show: "Source: USDA Economic Research Service, Rural-Urban Continuum Codes 2023."
Terms: none stated on the product page per the source research; U.S. federal work (17 U.S.C. 105).
Cadence: once a decade, after each census.

| Column | Meaning | Source |
|---|---|---|
| `fips` | County fips | `FIPS` |
| `rucc_2023` | Rural-Urban Continuum Code, 1 to 9 | `Attribute = 'RUCC_2023'` |
| `rucc_2023_description` | ERS's wording for the code | `Attribute = 'Description'` |
| `rucc_label` | Short reader label we derive from the code, below | derived |
| `metro` | Code 1 to 3 (county is in a metro area) | derived |

| Code | ERS description | `rucc_label` | Counties |
|---|---|---|---|
| 1 | Metro, metro area of 1 million or more | Big metro | 443 |
| 2 | Metro, 250,000 to 1 million | Mid-size metro | 385 |
| 3 | Metro, fewer than 250,000 | Small metro | 358 |
| 4 | Nonmetro, urban population 20,000 or more, adjacent to a metro area | Small city next to a metro | 201 |
| 5 | Nonmetro, urban population 20,000 or more, not adjacent | Small city, far from a metro | 76 |
| 6 | Nonmetro, urban population 5,000 to 20,000, adjacent | Small town next to a metro | 379 |
| 7 | Nonmetro, urban population 5,000 to 20,000, not adjacent | Small town, far from a metro | 247 |
| 8 | Nonmetro, urban population under 5,000, adjacent | Rural, next to a metro | 466 |
| 9 | Nonmetro, urban population under 5,000, not adjacent | Rural, far from a metro | 589 |

Coverage: 3,144 of 3,144 for every column. No master county is missing. The 2023 file already uses
Connecticut's 9 planning regions (09110 to 09190) and Alaska's 2019 split (02063 Chugach, 02066 Copper River,
both code 9), so no crosswalk was needed. 91 source counties outside the master (78 Puerto Rico, 13 in the
island areas) are dropped; two of those (60030 Rose Island, 60040 Swains Island, American Samoa) have no code,
only "Not Applicable".

Spot values: 06075 and 48453 are 1 (Big metro), 30031 Gallatin MT is 3 (Small metro), 09160 Northwest Hills
is 4 (Small city next to a metro).
