# Housing: home values, rents and building permits

Two sources: Zillow's monthly county home value and rent indexes, and the Census Bureau's Building Permits Survey.
Built by `build_zillow.py` and `build_permits.py` in this folder.

## home_values

Grain: one row per county and month with a value. Key: `fips`, `month`. 710,404 rows.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | County | 5-char FIPS | `StateCodeFIPS` + `MunicipalCodeFIPS`, padded to 2 + 3 digits |
| `month` | First day of the month | date | the column header, a month-end date such as `2026-11-30`, moved to the 1st |
| `zhvi_usd` | Zillow Home Value Index: typical value of homes in the 33rd to 67th percentile, all homes (single-family and condo/co-op), smoothed, seasonally adjusted | US dollars | the month's column in the file, rounded to cents |

Months: March 2000 (the file's first column) to November 2026. 3,099 of 3,144 master counties have a value, all
3,099 of them for November 2026; 1,026 have one for March 2000. 424 counties have months missing inside their
series, where Zillow's cell is empty; no row is written for an empty cell.

Counties with no value (45): the 9 Connecticut planning regions (see below), 14 Alaska boroughs and census areas
(02013, 02016, 02050, 02060, 02063, 02066, 02068, 02105, 02158, 02164, 02188, 02230, 02282, 02290), Kalawao HI
(15005), and 21 small counties in NE, NV, NM, ND, SD and TX that are not in Zillow's file.

## rents

Grain: one row per county and month with a value. Key: `fips`, `month`. 96,433 rows.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | County | 5-char FIPS | `StateCodeFIPS` + `MunicipalCodeFIPS` |
| `month` | First day of the month | date | column header, moved to the 1st |
| `zori_usd` | Zillow Observed Rent Index: typical observed market asking rent, all homes plus multifamily, smoothed | US dollars per month | the month's column, rounded to cents |

Months: January 2015 to November 2026. Only 1,303 of 3,144 master counties have a value, all 1,303 for November
2026; 387 had one in January 2015. 213 counties have months missing inside their series. ZORI covers mostly
metro counties; a missing county is missing, not a zero rent.

### Choices the Zillow script made

- **Which series.** ZHVI is the file Zillow names `County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv`; ZORI is
  `County_zori_uc_sfrcondomfr_sm_month.csv`. The meanings above are read from those names (all homes, middle tier,
  smoothed, seasonally adjusted for ZHVI; all homes plus multifamily, smoothed for ZORI). Zillow's methodology
  pages refused scripted access (HTTP 403), so their wording was not read.
- **Connecticut.** Both files use the 8 old counties (09001 to 09015). They do not nest in the master's 9 planning
  regions, and an index value cannot be added up or split by area, so those rows are dropped: Connecticut has no
  Zillow values in either table.
- **Alaska.** Neither file has 02261, 02063 or 02066, so nothing is translated.
- The script stops if any county and month appears twice.

### Source

- Name: Zillow Home Value Index (ZHVI) and Zillow Observed Rent Index (ZORI), county, monthly.
- Publisher: Zillow Economic Research.
- URLs: https://files.zillowstatic.com/research/public_csvs/zhvi/County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
  and https://files.zillowstatic.com/research/public_csvs/zori/County_zori_uc_sfrcondomfr_sm_month.csv; index page
  https://www.zillow.com/research/data/ (it blocks scripts, so it was not read).
- Vintage: both files through November 2026, downloaded 2026-12-18. Zillow updates them monthly.
- Terms, word for word from https://zillowgroup.com/developers/api/public-data/real-estate-metrics/ : "All data
  accessed and downloaded from this page is free for public use by consumers, media, analysts, academics and
  policymakers, consistent with our published Terms of Use. Proper and clear attribution of all data to Zillow is
  required." Commercial use is not addressed there.
- Credit line: "Home values and rents: Zillow Home Value Index and Zillow Observed Rent Index, Zillow Economic
  Research." Show it wherever a Zillow number appears.

## permits

Grain: one row per county and month. Key: `fips`, `month`. 138,723 rows.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | County | 5-char FIPS | file fields 2 + 3 (FIPS state, FIPS county) |
| `month` | First day of the survey month | date | field 1, `YYYYMM` |
| `units_total` | New privately-owned housing units authorized by building permits | units | 1-unit + 2-units + 3-4 units + 5+ units, "Units", estimates with imputation |
| `units_single_family` | Units in 1-unit buildings | units | "1-unit Units", estimates with imputation |
| `units_5_plus` | Units in buildings with 5 or more units | units | "5+ units Units", estimates with imputation |
| `buildings_total` | Buildings authorized | buildings | the four "Bldgs" fields, estimates with imputation |

Months: January 2023 to October 2026 (46 months; the latest file, `co2610c.txt`, was posted 2026-11-25). 3,018
master counties appear in at least one month, 3,011 to 3,018 in each month, 3,011 in October 2026. A county with
no row has no permit-issuing office in the survey: its permits are unknown, not zero. A row of zeros means the
county's offices are in the survey and authorized nothing (32,609 of the rows).

## permits_annual

Grain: one row per county and year. Key: `fips`, `year`. 33,329 rows. Columns as in `permits`, with `year`
(integer, 2015 to 2025) in place of `month`, from the annual files `co<YYYY>a.txt`. 3,042 master counties appear in
at least one year, 3,023 to 3,035 in each year.

### What the Census Bureau says the numbers are

From the methodology page (https://www.census.gov/construction/bps/methodology.html), word for word:

- Coverage: "The Building Permits Survey covers all "permit-issuing places," which are jurisdictions that issue
  building or zoning permits." "Areas for which no authorization is required to construct a new privately-owned
  housing unit are not included in the survey." "Over 99 percent of all privately-owned residential buildings
  constructed are in permit-issuing places."
- Monthly figures are partly estimated: "Slightly less than half of the permit-issuing places in the United States
  are surveyed monthly. The remainder of places are surveyed annually." "The remaining places in the universe
  represent about 1% of total permit activity and will only be surveyed annually. The monthly estimates shown for
  the United States, Census Regions, Census Divisions, States, Counties, and each jurisdiction are based on received
  reports for places in the monthly survey and imputed activity for non-reporters and those not surveyed monthly."
- The universe: "Beginning in January 2023, the Building Permits Survey universe methodology changed to an
  annually updated universe where jurisdictions are added and deleted from the target universe each year."
- Imputation changed in January 2025: "Beginning in January 2025, residential permit data are imputed by factors
  calculated at a mix of division and large individual states." Before that, by region.

From the county file documentation (`cntyasc.pdf`, February 9, 2022), the two sets of columns in every file:
"Estimates with Imputation - includes reported data for monthly respondents and imputed data for
nonrespondents." and "Reported Only - includes only reported data for respondents." These tables use the first.
The same document says the monthly "current month" file is "data tabulated for only that survey period", while
the year-to-date file includes "late reports and corrections for prior months". The monthly table uses the
current-month files, so a month is as first published and twelve months do not add up to the annual file
(Maricopa 2025: 30,908 summed monthly, 31,651 annual; all counties: 1,412,962 and 1,428,446).

### Choices the permits script made

- **Monthly from January 2023**, the month the survey moved to the yearly-updated universe. That gives 46 months,
  over the 36 asked for, with one universe method throughout.
- **Statewide rows dropped.** Rows with county code 000 ("Balance of State" or "Unorganized Territory" in ME, MI,
  MT, NM and OR) are permits the survey does not place in any county: 12,098 units across the 46 months, 563 to
  3,601 a year in the annual files.
- **Connecticut and Valdez-Cordova, annual 2015-2022.** Those files use the 8 old Connecticut counties and Alaska's
  02261. Permits are issued by towns, and each Connecticut town lies wholly inside one planning region, so the
  script rebuilds those years for the planning regions by adding up the towns in the BPS place files
  (`Place/Northeast Region/ne<YYYY>a.txt`). Each town goes to the planning region it carries in the 2023 place
  file, matched on its FIPS MCD (town) code, so Stonington borough, which issued its own permits up to 2021, goes
  with Stonington town. The Valdez-Cordova offices (Cordova, Valdez, Whittier, in `Place/West Region/we<YYYY>a.txt`)
  all carry 02063 Chugach in 2023, so 02261 becomes 02063. For every year the script checks that the towns add up
  exactly to the old county rows, on all four columns, and stops if not. They did, every year. Nothing is split.
- **02066 Copper River** has no permit office in any file, so it has no rows.
- **Renamed codes in 2015**: 02270 Wade Hampton is 02158 Kusilvak, 46113 Shannon is 46102 Oglala Lakota (same areas).
- Monthly files from January 2023 on already use the planning regions and 02063.

### Source

- Name: Building Permits Survey, county-level residential building permits.
- Publisher: U.S. Census Bureau.
- URL: https://www.census.gov/construction/bps/; files https://www2.census.gov/econ/bps/County/ and
  https://www2.census.gov/econ/bps/Place/; documentation https://www2.census.gov/econ/bps/Documentation/cntyasc.pdf
  (copy in `data-local/raw/permits`).
- Vintage: monthly through October 2026 (posted 2026-11-25); annual through 2025. Monthly, each month posted late in
  the following month.
- Terms: none stated on the pages read. A work of the US federal government.
- Credit line: "Building permits: U.S. Census Bureau, Building Permits Survey."
