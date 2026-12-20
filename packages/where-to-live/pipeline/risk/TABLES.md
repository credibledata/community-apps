# Risk, air, doctors, outdoors and travel tables

Built by the scripts in this folder, run from the package root:

```
pipeline/.venv/bin/python -I pipeline/risk/build_risk.py           # risk.parquet, hazards.parquet
pipeline/.venv/bin/python -I pipeline/risk/build_air.py            # air.parquet
pipeline/.venv/bin/python -I pipeline/risk/build_health_access.py  # health_access.parquet
pipeline/.venv/bin/python -I pipeline/risk/build_county_centers.py # county_centers.parquet
pipeline/.venv/bin/python -I pipeline/risk/build_outdoors.py       # outdoors.parquet (needs county_centers)
pipeline/.venv/bin/python -I pipeline/risk/build_travel.py         # travel.parquet (needs county_centers)
```

Every table is keyed by `fips` and holds only master counties. Coverage numbers below are from the runs on
2026-12-18, out of 3,144 master counties.

---

## risk.parquet

FEMA National Risk Index, one row per county. Grain: county. Key: `fips`. Rows: 3,144.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| fips | County fips | text | `STCOFIPS` |
| risk_score | National Risk Index score, all 18 hazards together, a national percentile rank | 0 to 100 | `RISK_SCORE` |
| risk_rating | FEMA's rating for the score: Very Low, Relatively Low, Relatively Moderate, Relatively High, Very High | text | `RISK_RATNG` |
| expected_annual_loss_usd | Expected annual loss from all 18 hazards: building value, population equivalence (FEMA's dollar value of lives and injuries) and agriculture | USD per year | `EAL_VALT` |
| expected_annual_loss_score | Expected annual loss score, national percentile rank | 0 to 100 | `EAL_SCORE` |
| expected_annual_loss_rating | Rating of that score | text | `EAL_RATNG` |
| social_vulnerability_score | Social vulnerability score, higher is more vulnerable | 0 to 100 | `SOVI_SCORE` |
| social_vulnerability_rating | Rating of that score | text | `SOVI_RATNG` |
| community_resilience_score | Community resilience score, higher is more resilient | 0 to 100 | `RESL_SCORE` |
| community_resilience_rating | Rating of that score | text | `RESL_RATNG` |
| loss_rate_percentile | Where the county ranks among all counties on its expected annual loss rate: the share of the buildings, people and crops exposed to the 18 hazards that it is expected to lose in a year. Because it is a share, not a dollar total, a big county is not penalised for being big | 0 to 100, higher loses a larger share | `ALR_NPCTL` ("Expected Annual Loss Rate - National Percentile - Composite") |

Coverage: every column 3,144.

Which to show a reader. `risk_score` and `expected_annual_loss_usd` grow with how much property and how many people a
county has. Every one of the 50 counties with at least 1 million people (2024 population in health_access) has a
`risk_score` of 91.7 or more. On `loss_rate_percentile` the same 50 run from 1.4 to 98.8, with a median of 29.3. Use
`loss_rate_percentile` to say how hazardous a place is for the people and property in it.

Spot checks (2026-12-18), loss rate percentile against the composite risk score:

| County | loss_rate_percentile | risk_score |
|---|---|---|
| Lee FL 12071 | 95.6 | 99.0 |
| Los Angeles CA 06037 | 89.2 | 100.0 |
| Cook IL 17031 | 28.3 | 100.0 |
| Hennepin MN 27053 | 8.8 | 98.3 |

## hazards.parquet

The 18 hazards of the same release, long form. Grain: county by hazard. Key: `fips`, `hazard`. Rows: 56,592
(3,144 x 18).

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| fips | County fips | text | `STCOFIPS` |
| hazard | Hazard as a reader names it | text | see the list below |
| hazard_code | FEMA's four-letter prefix | text | field prefix |
| risk_score | Hazard type risk index score, national percentile rank | 0 to 100 | `<code>_RISKS` |
| risk_rating | Hazard type risk index rating, including FEMA's "Not Applicable", "Insufficient Data" and "No Rating" | text | `<code>_RISKR` |
| expected_annual_loss_usd | Expected annual loss from this hazard, all three consequence types | USD per year | `<code>_EALT` |
| expected_annual_loss_rating | Rating of the hazard's expected annual loss | text | `<code>_EALR` |
| annualized_frequency | Expected number of events, or event-days for some hazards, per year | per year | `<code>_AFREQ` |
| loss_rate_percentile | The same size-free rank for this one hazard: the share of exposed buildings, people and crops the county is expected to lose to it in a year, ranked across counties, so a big county is not penalised for being big. Null where the hazard has no score | 0 to 100 | `<code>_ALR_NPCTL` ("<Hazard> - Expected Annual Loss Rate - National Percentile") |

Hazards: Avalanche (AVLN), Coastal flooding (CFLD), Cold wave (CWAV), Drought (DRGT), Earthquake (ERQK), Hail (HAIL),
Heat wave (HWAV), Hurricane (HRCN), Ice storm (ISTM), Inland flooding (IFLD), Landslide (LNDS), Lightning (LTNG),
Strong wind (SWND), Tornado (TRND), Tsunami (TSUN), Volcanic activity (VLCN), Wildfire (WFIR), Winter weather (WNTW).
v1.20 has no Riverine flooding: it replaced it with Inland flooding, which counts riverine and rainfall flooding.

Scored rows per hazard: Avalanche 684, Coastal flooding 500, Cold wave 3,144, Drought 3,144, Earthquake 3,144,
Hail 3,144, Heat wave 3,114, Hurricane 2,397, Ice storm 3,001, Inland flooding 3,144, Landslide 3,144,
Lightning 3,144, Strong wind 3,144, Tornado 3,144, Tsunami 65, Volcanic activity 307, Wildfire 3,144,
Winter weather 3,142. Every county has at least one scored hazard (coverage of `risk_score`: 3,144).
`loss_rate_percentile` is filled on exactly the rows that have a score: the same counts per hazard, and coverage
3,144. The build stops if the two ever disagree.

Choices:
- A row with no score keeps FEMA's rating text: "Not Applicable" (11,604 rows) or "Insufficient Data" (338 rows:
  tsunami 308, heat wave 30, all 30 Alaska heat wave rows among them). Its loss and frequency are null in the
  source too.
- "No Rating" (845 rows) comes with a score of 0: FEMA scores the hazard but rates no risk.

### Source

- Name: National Risk Index, County level, version "December 2025" (FEMA's item page calls it 1.20.0; the
  service's `NRI_VER` field reads "December 2025").
- Publisher: Federal Emergency Management Agency.
- Read from: FEMA's National Risk Index Counties feature service,
  https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/National_Risk_Index_Counties/FeatureServer/0
  (item page https://fema.maps.arcgis.com/home/item.html?id=39485e8035d446a5bff03259508ae355, owner
  FEMA_NationalRiskIndex). Retrieved 2026-12-18 21:56 UTC (`data-local/raw/nri/retrieved_at.txt`).
- Why not the OpenFEMA zip: https://www.fema.gov/about/reports-and-data/openfema/nri/v120/NRI_Table_Counties.zip and
  the fema.gov pages answered HTTP 403 "Access Denied" to this pipeline's User-Agent on 2026-12-18. The feature
  service is FEMA's own API for the same release, so the script reads that instead.
- The service has 3,232 county rows: the 3,144 master counties plus Puerto Rico and four territories, which are
  dropped. Connecticut is its 9 planning regions and Alaska has 02063 Chugach and 02066 Copper River in the source,
  so no translation is needed.
- Cadence: not stated by FEMA.

### Terms, word for word

From the Terms & Conditions FEMA publishes on its National Risk Index items (same text on the county and the tract
items; fema.gov itself refused this pipeline's requests, see above). The citation section reads:

> Users must clearly state that “This product uses the Federal Emergency Management Agency’s National Risk Index
> dataset API or downloadable datasets but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for
> the data or analyses derived from these data after the data have been retrieved from the Agency's website(s).”
>
> Users should cite the specific API endpoint or downloadable dataset (including the version) either by name or
> preferably by URL. Either the dataset page or the API endpoint URL’s may be used.
>
> Users should cite the date and preferably the time when the FEMA data are accessed, retrieved, or downloaded using
> the API or from the OpenFEMA site.
>
> The logos and/or seals of the Federal Emergency Management Agency and the Department of Homeland Security (DHS)
> shall not be used without prior written authorization from the appropriate Agency or Department.

Other clauses in the same terms that matter for a public app:

> You may not claim or represent that content accessed through the National Risk Index dataset API or downloadable
> datasets and modified by you is attributable to FEMA or FEMA.gov.

> By accessing the National Risk Index dataset API or downloadable datasets, you agree that the data will be used
> only in accordance with these Terms and Conditions. You further agree not to reverse engineer, decompile, or
> attempt to access or derive the underlying datasets, structures, or information from these datasets. FEMA may
> rescind your use of the data if FEMA believes that it does not serve the public interest. You agree you will cease
> using the data and destroy any copy you may have if requested by FEMA.

> The National Risk Index data are meant for planning purposes only. This National Risk Index dataset was created for
> broad nationwide comparisons and is not a substitute for localized risk assessment analysis.

### Credit line to show

> Federal Emergency Management Agency (FEMA), National Risk Index Dataset: National Risk Index Counties, December
> 2025 release (v1.20). Retrieved from
> https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/National_Risk_Index_Counties/FeatureServer/0 on
> December 18, 2026, 21:56 UTC. This product uses the Federal Emergency Management Agency’s National Risk Index
> dataset API or downloadable datasets but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for
> the data or analyses derived from these data after the data have been retrieved from the Agency's website(s).

The date must change when the data is pulled again: delete `data-local/raw/nri/` and rerun.

### Spot checks (2026-12-18)

| County | Hazard | Score | Rating | Expected annual loss | Annualized frequency |
|---|---|---|---|---|---|
| Miami-Dade FL 12086 | Hurricane | 99.96 | Very High | $330,598,603 | 0.305 |
| Los Angeles CA 06037 | Earthquake | 100.0 | Very High | $4,565,736,367 | 0.094 |
| Oklahoma County OK 40109 | Tornado | 99.52 | Very High | $54,245,076 | 0.861 |

---

## air.parquet

EPA AirData annual AQI by county, 2023 to 2025. Grain: county. Key: `fips`. Rows: 1,000. Only counties with a
monitor are in the table; a missing county means no monitor, not clean air.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| fips | County fips | text | from `State` and `County` names, see below |
| days_with_aqi_<year> | Days in the year with an AQI value from any monitor in the county | days | `Days with AQI` |
| median_aqi_<year> | Median of the year's daily AQI | AQI | `Median AQI` |
| days_unhealthy_sensitive_or_worse_<year> | Days with AQI above 100: unhealthy for sensitive groups, unhealthy, very unhealthy and hazardous days added | days | sum of `Unhealthy for Sensitive Groups Days`, `Unhealthy Days`, `Very Unhealthy Days`, `Hazardous Days` |
| days_ozone_main_<year> | Days ozone was the main pollutant, the one setting the day's AQI | days | `Days Ozone` |
| days_pm25_main_<year> | Days fine particles were the main pollutant | days | `Days PM2.5` |
| years_with_data | How many of 2023, 2024, 2025 the county has a row for | 1 to 3 | count |
| days_with_aqi_2023_2025 | Monitored days over the years it has | days | sum of `Days with AQI` |
| median_aqi_mean_2023_2025 | Mean of the years' median AQI | AQI | mean of `Median AQI` |
| bad_days_per_365_2023_2025 | Days with AQI above 100 per 365 monitored days: total bad days divided by total monitored days, times 365 | days per year | computed |
| share_days_ozone_main_2023_2025 | Share of monitored days on which ozone was the main pollutant | 0 to 1 | computed |
| share_days_pm25_main_2023_2025 | Share of monitored days on which fine particles were the main pollutant | 0 to 1 | computed |

`<year>` is 2023, 2024 and 2025; a year's columns are null when the county has no row that year.

Coverage: any year 1,000; 2023 984; 2024 988; 2025 976; all three years 960, two years 28, one year 12. The fewest
monitored days in the three years is 60, and 19 counties have fewer than 300; a model that ranks counties may want a
floor on `days_with_aqi_2023_2025`. Alaska has 8 counties with data, Hawaii 3.

### Source

- Name: Air Quality Index annual summary by county (`annual_aqi_by_county_<year>.zip`), AirData pre-generated files.
- Publisher: U.S. Environmental Protection Agency.
- URLs: https://aqs.epa.gov/aqsweb/airdata/annual_aqi_by_county_2023.zip, `_2024.zip`, `_2025.zip`, from
  https://aqs.epa.gov/aqsweb/airdata/download_files.html. All three files say "As of 2026-06-25" on that page.
- Code list: https://aqs.epa.gov/aqsweb/documents/codetables/states_and_counties.csv.
- Cadence: the page says the files are "updated twice per year: once in June to capture the complete data for the
  prior year and once in December to capture the data for the summer (ozone season)." EPA's report notes say current
  year data are preliminary until May 1 of the following year, so 2025 is past that point.
- Terms: none stated on the download page. No credit line is required by a page I read; suggested credit:
  "Air quality: U.S. EPA AirData, annual AQI by county, 2023 to 2025."

### Choices

- Names to fips. The annual file has only `State` and `County` names. They are matched, after trimming spaces and
  ignoring case, to EPA's AQS code list, which spells counties the same way, trailing spaces in Alaska names
  included ("Anchorage "). Every name in the three years matched a code. The code list still has two retired Alaska
  codes: 02270 Wade Hampton is renamed to 02158 Kusilvak, and a row for 02261 Valdez-Cordova would be dropped because
  it cannot be split into Chugach and Copper River. No Valdez-Cordova row appears in 2023 to 2025.
- Left out because they are not master counties, every year: Country Of Mexico / SONORA (80026); Puerto Rico Bayamon,
  Caguas, Catano, Fajardo, Guayama, Guaynabo, Mayagnez, Ponce; Virgin Islands St John.
- Connecticut. EPA reports the 8 old counties. Each planning region takes all values of the old county that holds
  most of its 2024 population. Shares come from the Census town crosswalk
  https://www2.census.gov/geo/docs/reference/ct_change/ct_cou_to_cousub_crosswalk.txt and the Census 2024 town
  population estimates https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_9.csv
  (towns only; the water-only "County subdivisions not defined" rows are skipped).

  | Planning region | Takes values of | Share of the region's people in each old county |
  |---|---|---|
  | 09110 Capitol | 09003 Hartford | Hartford 85%, Tolland 15% |
  | 09120 Greater Bridgeport | 09001 Fairfield | Fairfield 100% |
  | 09130 Lower Connecticut River Valley | 09007 Middlesex | Middlesex 94%, New London 6% |
  | 09140 Naugatuck Valley | 09009 New Haven | New Haven 65%, Hartford 13%, Litchfield 12%, Fairfield 9% |
  | 09150 Northeastern Connecticut | 09015 Windham | Windham 96%, New London 3%, Tolland 1% |
  | 09160 Northwest Hills | 09005 Litchfield | Litchfield 90%, Hartford 10% |
  | 09170 South Central Connecticut | 09009 New Haven | New Haven 100% |
  | 09180 Southeastern Connecticut | 09011 New London | New London 91%, Windham 9% |
  | 09190 Western Connecticut | 09001 Fairfield | Fairfield 95%, Litchfield 5% |

  Two pairs of regions share an old county's values (09120 and 09190 from Fairfield, 09140 and 09170 from New Haven),
  and Tolland's monitor feeds no region. Naugatuck Valley is the weakest fit, at 65%.
- A county's daily AQI is EPA's: the highest pollutant index measured anywhere in the county that day. One monitor can
  decide a whole large county.

---

## health_access.parquet

Doctors, hospitals and primary care shortage designation. Grain: county. Key: `fips`. Rows: 3,144.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| fips | County fips | text | `fips_st_cnty` |
| primary_care_physicians | Active primary care MDs and DOs, federal and non-federal, residents excluded, as of December 31, 2024 | people | `md_do_pcp_24_nr` |
| primary_care_physicians_year | Year of that count | year | 2024 |
| population | Census county population estimate | people | `popn_est_24` |
| population_year | Year of that estimate | year | 2024 |
| primary_care_per_100k | primary_care_physicians / population x 100,000 | per 100,000 people | computed |
| hospitals | Total hospitals | count | `hosp_24` (AHA Survey 2024) |
| hospital_beds | Hospital beds, total hospitals | beds | `hosp_beds_24` (AHA Survey 2024) |
| primary_care_shortage_area | Primary care Health Professional Shortage Area status: 'whole county', 'part of county' or 'none' | text | `hpsa_prim_care_24` (codes 1, 2, 0), HRSA Data Warehouse as of May 1, 2024 |

Primary care in this release, from the user guide: family medicine (with general practice and family practice),
general internal medicine, pediatrics, and the geriatrics subspecialties of family and internal medicine. It does not
include obstetrics and gynecology. "Active" leaves out physicians who are retired, semiretired, working part time,
temporarily not in practice, or who work 20 hours or less a week. The count includes physicians in administration,
teaching and research, not only patient care.

Coverage: primary_care_physicians 3,144; population 3,144; primary_care_per_100k 3,144; hospitals 3,135;
hospital_beds 3,135; primary_care_shortage_area 3,135 (whole county 821, part of county 2,031, none 283). 221
counties have 0 primary care physicians; that is the file's count, not a gap.

### Source

- Name: Area Health Resources File (AHRF), county file, 2025-2026 release (CY2024 data). The release is called
  "AHRF County CY2024"; HRSA's download page lists it as "2025-2026 (CY2024)".
- Publisher: Health Resources and Services Administration, Bureau of Health Workforce, National Center for Health
  Workforce Analysis.
- URLs: data https://data.hrsa.gov/DataDownload/AHRF/AHRF_COUNTY_DATA_CY2024_CSV.zip, documentation
  https://data.hrsa.gov/DataDownload/AHRF/AHRF_COUNTY_USER_TECH_CY2024.zip, listed at
  https://data.hrsa.gov/data/download?data=AHRF . Files dated October 2026.
- Field names from "AHRF County CY2024 Technical Documentation.xlsx" (sheets HP, HF, GEO, POP) and definitions from
  "AHRF County CY2024 User Guide.docx".
- Why this release and not 2024-2025: the 2024-2025 file (`AHRF_2024-2025_CSV.zip`, 2023 counts) is also on the
  page, but the newer release has 2024 counts and puts Connecticut's physicians on the planning regions; the
  2024-2025 file has no physician count for any planning region. Its nearest field,
  `phys_nf_prim_care_pc_exc_rsdt_23` (non-federal, patient care, no residents, 2023), totals 252,024 nationally
  against 314,522 for `md_do_pcp_24_nr`; the two correlate at 0.998 across counties. The 2025-2026 release also
  redefined physician specialties, so the two releases are not a time series.
- Cadence: yearly. From this release on, HRSA ships one data year per release.

### Terms, word for word

From the user guide, "Public Domain Notice":

> The Area Health Resources Files are made available by Health Resources and Services Administration’s Bureau of
> Health Workforce. Reproduction for reuse or resale is not authorized without the expressed permission of the
> Bureau. Further, data from the American Dental Association (ADA) the American Hospital Association (AHA), and the
> American Medical Association (AMA) are subject to copyright restrictions; these data may not be copied or
> reproduced in whole or in part without the prior consent of the copyright owner.

Every column here except `population` and `primary_care_shortage_area` comes from AMA (physicians) or AHA (hospitals,
beds) data. The app shows primary care doctors per 100,000 people; the hospital columns are in the table but not
shown.

Citation the guide asks for when AMA or AHA data are used:

> Health Resources and Services Administration. (2026). Area Health Resources Files: Physician data from the American
> Medical Association [Data set]. https://data.hrsa.gov/data/download?data=AHRF
>
> Health Resources and Services Administration. (2026). Area Health Resources Files: Hospital data from the American
> Hospital Association [Data set]. https://data.hrsa.gov/data/download?data=AHRF

### Choices

- Connecticut. The file has rows for both the 8 old counties and the 9 planning regions. AMA physicians and Census
  population are on the planning regions, so those columns are filled for all 9. AHA hospitals, beds and the HPSA
  code are on the old counties only. Old counties and planning regions do not nest, so these three columns are left
  null for the 9 planning regions rather than copied or split. These 9 are the only nulls in the table.
- Alaska. 02063 Chugach and 02066 Copper River have their own rows; 02261 Valdez-Cordova is empty and not used.
- Small places: Kalawao HI (81 people) and Loving TX (48) have 0 physicians, so 0 per 100,000. Lexington city VA
  shows 0 physicians and 1 hospital; physicians are placed by address, so small independent cities can look odd.

---

## county_centers.parquet

Where each county's people live: the population-weighted center, the point outdoors and travel distances start from.
Grain: county. Key: `fips`. Rows: 3,144.

| Column | Meaning | Unit |
|---|---|---|
| fips | County fips | text |
| pop_lat | Latitude of the county's 2020 population-weighted center | degrees |
| pop_lon | Longitude of that center | degrees |
| method | 'population-weighted 2020 block group centers', or 'internal point (no populated block group inside the county)' when the county falls back to the Gazetteer internal point | text |
| population_2020 | 2020 census population of the block groups placed in the county, the weight total | people |

Coverage: every column 3,144. All 3,144 use the block group method; no county fell back to the internal point.

### Sources

- Census 2020 centers of population by block group, https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG.txt
  (242,335 block groups, 240,942 with people), and by county for the check,
  https://www2.census.gov/geo/docs/reference/cenpop2020/county/CenPop2020_Mean_CO.txt . Publisher: U.S. Census Bureau.
- Census 2024 cartographic boundary counties, 1:500,000, https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip .
- Terms: none stated on the files. Credit line: "Population centers: U.S. Census Bureau, 2020 Census."
- Static until the 2030 census.

### Method and choices

- Each county's center uses the Census formula over its block group centers: latitude is the population-weighted
  mean of latitudes; longitude is the mean of longitudes weighted by population times cos(latitude).
- Placing block groups in 2024 counties. Every block group center is tested against the 2024 county polygons. A block
  group whose own 2020 county code is still a master county keeps that code; the polygon test decides the rest. In
  practice the polygon test places only Connecticut's 2,705 populated block groups, which carry the old county codes,
  into the 9 planning regions. Their total, 3,605,944, equals Connecticut's 2020 block group population. Alaska's
  2019 split already shows in the 2020 codes.
- Why own codes win. The polygon test alone put 51 block groups outside Connecticut, 60,776 people, in a
  neighbouring county. A block group's mean center can sit outside the block group itself, and the 500k lines are
  generalized. Esmeralda NV lost 1,147 of its 4,104 people that way, and its center moved 3.4 miles.
- 60 block group centers, 70,585 people, fall in no 2024 polygon, all in coastal or Great Lakes states. Each goes to the nearest
  county polygon. That decides the county for only one, a Connecticut block group of 958 people; the other 59 keep
  their own code, and the nearest polygon agrees with it in every case.
- Check against the Census's own 2020 county centers, for the 3,135 counties whose code did not change: median
  difference 0.0000 miles, 95th percentile 0.0001, largest 0.046 (Aleutians West AK). The 2020 population matches
  in every one of them. The 9 planning regions are not in that file.
- Distance from the internal point to the population center: median 3.6 miles. The largest is 527.7 miles for
  Aleutians West AK, whose internal point is west of the date line while most of its people live in Unalaska.

## outdoors.parquet

Distances from each county's population-weighted center (`county_centers.pop_lat`, `pop_lon`) to National Park
Service units. Grain: county. Key: `fips`. Rows: 3,144.

| Column | Meaning | Unit |
|---|---|---|
| fips | County fips | text |
| nearest_national_park | Name of the nearest unit with the National Park designation | text |
| dist_national_park_mi | Great-circle distance to the nearest point of that park's boundary; 0 when the county point is inside the park | miles |
| nearest_nps_unit | Name of the nearest NPS unit of any type: monuments, seashores, recreation areas, historic sites, trails... | text |
| nearest_nps_unit_type | That unit's type, as NPS types it | text |
| dist_nps_unit_mi | Great-circle distance to the nearest point of that unit's boundary; 0 when inside | miles |
| nps_units_within_100mi | Number of distinct NPS units whose boundary comes within 100 miles of the county point | count |

Coverage: every column 3,144. 3 county centers fall inside a national park and 5 inside some NPS unit. 226 counties
have no unit within 100 miles. Farthest from a national park: Aleutians West AK, 545.5 miles to Katmai.

### Source

- Name: NPS Land Resources Division Tract and Boundary Service, layer 2 `nps_boundary`.
- Publisher: National Park Service, Land Resources Division.
- URL: https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2
  (item https://www.arcgis.com/home/item.html?id=a2848257cf5541338bab9b656440bd0c, owned by an nps.gov account in the
  "National Park Service" organization). Item modified 2026-10-21; 437 boundary features.
- Cadence: edited as boundaries change; no schedule stated.
- Terms: the item's license field is a disclaimer, not a restriction. It says the data "are not legal documents",
  that NPS "gives no warranty, expressed or implied, as to the accuracy, reliability, or completeness of these data",
  and that "It is strongly recommended that these data are directly acquired from an NPS server". The description
  says the data are "intended for use as a tool for GIS analysis" and "in no way intended for engineering or legal
  purposes". Credit field: "National Park Service Land Resources Division". Credit line to show: "Park boundaries:
  National Park Service Land Resources Division."

### Choices

- National parks are the 62 boundaries typed "National Parks" plus New River Gorge National Park and Preserve, whose
  single boundary NPS types "National Preserves": 63 parks, including the two outside the states (American Samoa,
  Virgin Islands), which are never the nearest for a master county. Where a park and its preserve are separate
  boundaries under one code (Denali, Katmai, Gates of the Arctic, Glacier Bay, Lake Clark, Wrangell-St. Elias, Great
  Sand Dunes), only the park half counts as a national park.
- "Any NPS unit" is every boundary in the layer except the one typed "Affiliated Areas" (American Memorial Park,
  which NPS supports but does not run). This includes national scenic and historic trails and parkways, so the
  Appalachian Trail is the nearest unit for 105 counties and the Natchez Trace Parkway for 70. Wolf Trap "National
  Park for the Performing Arts" is an NPS unit but not a national park.
- `nps_units_within_100mi` counts unit codes, so a park and its preserve count once.
- Distance method: the service returns WGS84 boundaries simplified at 0.0005 degrees (about 50 m). Each boundary is
  cut into pieces of at most 0.005 degrees (about 0.5 km), and the distance is the great-circle distance (sphere of
  radius 3,958.76 miles) to the closest boundary vertex. Read the result as accurate to about 0.3 miles. A county
  center inside a boundary polygon gets 0.

### Spot checks (2026-12-18, from population centers)

- Teton County WY: Grand Teton, 3.8 miles (center near Jackson, 43.49 N, 110.79 W). From the internal point it was
  Yellowstone at 5.8 miles.
- Fairfax County VA: nearest national park Shenandoah, 47.9 miles; nearest unit Wolf Trap, 6.1 miles; 52 units
  within 100 miles.
- Sevier County TN: Great Smoky Mountains, 7.0 miles. Denver CO: Rocky Mountain, 44.8 miles. Miami-Dade FL:
  Biscayne, 9.2 miles (was Everglades from the internal point). McKenzie County ND: Theodore Roosevelt, 13.2 miles.

---

## travel.parquet

Distances from each county's population-weighted center (`county_centers.parquet`) to airports with real passenger
service. Grain: county. Key: `fips`.
Rows: 3,144.

| Column | Meaning | Unit |
|---|---|---|
| fips | County fips | text |
| nearest_airport_code | FAA location id of the nearest airport with at least 1,000,000 boardings in 2025 | text |
| nearest_airport | That airport's id and FAA name | text |
| nearest_airport_boardings_2025 | Its 2025 boardings | passengers |
| dist_airport_mi | Great-circle distance from the county point to the airport | miles |
| nearest_big_hub_code | FAA location id of the nearest airport with at least 10,000,000 boardings in 2025 | text |
| nearest_big_hub | Its id and FAA name | text |
| nearest_big_hub_boardings_2025 | Its 2025 boardings | passengers |
| dist_big_hub_mi | Great-circle distance to it | miles |

Coverage: every column 3,144. 105 airports have at least 1 million 2025 boardings, 30 have at least 10 million. The
cutoffs are this table's, not FAA's hub classes (FAA's large hubs are defined as a share of national boardings).

### Sources

- Boardings: FAA, "CY 2025 Commercial Service Enplanements" (Enplanements at All Commercial Service Airports, by
  Rank), https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger/arp-cy2025-commercial-service-enplanements.xlsx,
  listed at https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger as "updated 9/24/2026".
  Field `CY 25 Enplanements`, keyed by `Locid`. Publisher: Federal Aviation Administration. Cadence: yearly, final
  data in late August or September. Terms: none stated on the page. Credit line: "Boardings: FAA, CY 2025
  Commercial Service Enplanements."
- Airport coordinates: OurAirports `airports.csv`, https://davidmegginson.github.io/ourairports-data/airports.csv
  (file dated 2026-12-18), matched on `local_code`, which is the FAA location id. Terms, from
  https://ourairports.com/data/: "All data is released to the Public Domain, and comes with no guarantee of accuracy
  or fitness for use." Credit line: "Airport locations: OurAirports."

### Choices

- Every FAA airport over 1 million boardings matched an OurAirports coordinate, or the script stops. Two state codes
  differ between the files and are both right: DCA (FAA VA, OurAirports DC) and SJU (Puerto Rico region code).
- Airports in Puerto Rico and the territories stay in the candidate list; none is the nearest for a master county.
- Straight-line miles, not driving miles or time. For Alaska and Hawaii the nearest 10-million airport is across
  water: Anchorage's nearest big hub is Seattle, 1,439.7 miles.
- Farthest: Aleutians West AK, 829.8 miles to ANC and 2,017.5 miles to SEA.

### Spot checks (2026-12-18, from population centers)

- Fairfax County VA: nearest airport and nearest big hub both DCA Ronald Reagan Washington National, 11.9 miles. IAD
  Dulles is 12.6 miles, so the two are within a mile of each other; from the internal point it was IAD.
- Teton County WY: BZN Bozeman, 159.1 miles (Jackson Hole is under 1 million boardings); big hub SLC, 196.5 miles.
- Sevier County TN: TYS McGhee Tyson, 23.3 miles; big hub CLT Charlotte, 155.0 miles. Denver CO: DEN for both,
  17.4 miles.
- New York County NY: LGA, 5.0 miles. Cook County IL: MDW 5.8 miles, ORD 10.7 miles. Los Angeles County: BUR 11.3
  miles, LAX 12.7 miles.
