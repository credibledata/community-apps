# Climate tables

Built by `pipeline/climate/build_climate.py`. Run from the package root:
`pipeline/.venv/bin/python -I pipeline/climate/build_climate.py`. Raw downloads are cached in `data-local/raw/noaa/`
and `data-local/raw/prism/`. The script exits non-zero if coverage falls below the counts in "Coverage" below.

`heat_future` is built by `pipeline/climate/build_heat_future.py`, run the same way. It caches its responses in
`data-local/raw/loca2/cris/`. See the last section.

## climate_monthly

Grain: one row per county per calendar month. Key: `fips`, `month`. 3,144 counties x 12 = 37,728 rows. Every master
county has 12 rows; a county NOAA does not cover has nulls.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | County, 5-character Census FIPS | | translated from NOAA's key, see below |
| `month` | Calendar month, 1 to 12 | | column position in the NOAA record |
| `avg_high_f` | Average daily high, 1991-2020 | °F | `climdiv-norm-tmaxcy`, element 27, period `0010` |
| `avg_low_f` | Average daily low, 1991-2020 | °F | `climdiv-norm-tmincy`, element 28, period `0010` |
| `avg_temp_f` | Average temperature, 1991-2020 | °F | `climdiv-norm-tmpccy`, element 02, period `0010` |
| `precip_in` | Average precipitation for the month, 1991-2020 | inches | `climdiv-norm-pcpncy`, element 01, period `0010` |

## climate

Grain: one row per county. Key: `fips`. 3,144 rows.

| Column | Meaning | Unit | Source |
|---|---|---|---|
| `july_high_f` | Average daily high in July | °F | nClimDiv tmax, July |
| `jan_low_f` | Average daily low in January | °F | nClimDiv tmin, January |
| `annual_avg_temp_f` | Mean of the 12 monthly average temperatures | °F | nClimDiv tmpc |
| `annual_precip_in` | Sum of the 12 monthly precipitation averages | inches | nClimDiv pcpn |
| `cooling_degree_days` | Sum of the 12 monthly cooling degree day averages, base 65 °F | °F-days | nClimDiv `climdiv-norm-cddccy` |
| `heating_degree_days` | Sum of the 12 monthly heating degree day averages, base 65 °F | °F-days | nClimDiv `climdiv-norm-hddccy` |
| `hottest_month` | Month with the highest average high (first on a tie) | 1-12 | nClimDiv tmax |
| `hottest_month_high_f` | Average high in that month. Differs from `july_high_f` where summer peaks late, for example on the Pacific coast | °F | nClimDiv tmax |
| `coldest_month` | Month with the lowest average low (first on a tie) | 1-12 | nClimDiv tmin |
| `coldest_month_low_f` | Average low in that month | °F | nClimDiv tmin |
| `summer_high_f` | Mean of the June, July and August average highs | °F | nClimDiv tmax |
| `winter_low_f` | Mean of the December, January and February average lows | °F | nClimDiv tmin |
| `wettest_month` | Month with the most precipitation (first on a tie) | 1-12 | nClimDiv pcpn |
| `wettest_month_precip_in` | Precipitation in that month | inches | nClimDiv pcpn |
| `driest_month_precip_in` | Precipitation in the driest month | inches | nClimDiv pcpn |
| `climate_from` | `county`, or `old CT counties, land-area weighted` for Connecticut's 9 planning regions; null where NOAA has no data | | script |
| `july_dewpoint_f` | Mean July dew point over the county, 1991-2020. Higher feels muggier: about 55 °F is comfortable, 65 °F sticky, 70 °F and up oppressive | °F | PRISM `tdmean` July normal, converted from °C |
| `annual_snow_in` | Average yearly snowfall, 1991-2020. **An estimate from weather stations**, see "Snow" below | inches | NOAA station normals `ANN-SNOW-NORMAL` |
| `snow_days_1in` | Average number of days a year with 1 inch or more of new snow, from the same stations as `annual_snow_in` | days | NOAA station normals `ANN-SNOW-AVGNDS-GE010TI` |
| `snow_from` | `county stations` (mean of all stations inside the county) or `nearest station` (no station inside; nearest within 50 km of the county's internal point) | | script |
| `snow_station_count` | Stations averaged: the count inside the county, or 1 for `nearest station` | | script |
| `snow_station_km` | Distance from the county's internal point to the station, for `nearest station` rows only; null for `county stations` | km | script |

## Sources

**NOAA nClimDiv county data** (temperature, precipitation, degree days)
- Publisher: NOAA National Centers for Environmental Information (NCEI).
- Files: `https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/climdiv-norm-{tmax,tmin,tmpc,pcpn,hddc,cddc}cy-v1.0.0-20261207`,
  plus `county-to-climdivs.txt`, `county-readme.txt` and `normals-readme.txt` from the same folder. The old path
  `/pub/data/cirs/climdiv/` redirects here.
- Vintage: version stamp `v1.0.0-20261207`, pinned as `STAMP` in the script. The 1991-2020 rows do not change
  between monthly releases except through a dataset version change.
- What it is: monthly county values from 5 km grids interpolated from GHCN-Daily stations, area-averaged over each
  county. The normals files are "simple arithmetic averages of monthly data values" over fixed periods. The readme
  says they "are not official normals as published by the NCEI Normals Program".
- Period code: `normals-readme.txt` lists `0010` as 1991-2020. The script also checks it. It recomputes the
  1991-2020 mean of every county's monthly high-temperature series and compares it with the `0010` rows. All 3,142
  counties match within 0.067 °F, which is rounding.
- Terms: no license is stated. The NCEI metadata page
  (https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C00005) gives a citation and a
  no-warranty disclaimer. It is a US federal work.
- Credit line: "Climate averages 1991-2020: NOAA NCEI, Monthly U.S. Climate Divisional Database (nClimDiv), doi:10.7289/V5M32STR."

**PRISM 1991-2020 normals** (July dew point)
- Publisher: PRISM Group, Oregon State University.
- File: https://data.prism.oregonstate.edu/normals/us/4km/tdmean/monthly/prism_tdmean_us_25m_202007_avg_30y.zip
  (GeoTIFF, 2.5 arc-minute or about 4 km, NAD83, degrees C). The file's own metadata says "United States Average July
  Daily Mean Dew Point Temperature, 1991-2020". It was modelled at 800 m and upscaled with a Gaussian filter.
  Created 2024-01-09; dataset version M5.
- Terms: https://prism.oregonstate.edu/terms/ says the data "may be freely reproduced and distributed". Any
  description must state PRISM's name, URL and the date of access. The file's metadata asks for acknowledgement of
  the "PRISM Climate Group at Oregon State University".
- Credit line: "July dew point: PRISM Group, Oregon State University, https://prism.oregonstate.edu, accessed 18 Dec 2026."

**NOAA U.S. Climate Normals 1991-2020, station annual and seasonal** (snow, and the checks)
- Publisher: NOAA NCEI. Page: https://www.ncei.noaa.gov/products/land-based-station/us-climate-normals
- File: https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/archive/us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz
  (15,616 station CSVs). Field definitions and flags are in
  https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/doc/Readme_By-Variable_By-Station_Normals_Files.txt
- Vintage: 1991-2020, archive v1.0.1 dated 2023-04-04. The next normals are 2001-2030.
- Terms: none stated beyond NOAA's usual disclaimer. It is a US federal work.
- Credit line: "Snowfall: NOAA NCEI, U.S. Climate Normals 1991-2020, station normals."

**Census boundaries and Connecticut crosswalk**
- `cb_2024_us_county_500k` from https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip, stored in
  `data-local/raw/prism/`. Used for the dew point zonal mean and to place snow stations in counties. It has every
  master county.
- CT: https://www2.census.gov/geo/docs/reference/ct_change/ct_cou_to_cousub_crosswalk.txt (town to old county
  and planning region) and the 2024 Gazetteer CT county subdivisions,
  https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_gaz_cousubs_09.txt (town land area).
- Public domain. No credit needed.

## Choices the script makes

**NOAA key to Census FIPS.** nClimDiv uses NOAA's alphabetical state codes, for example 02 is Arizona and 50 is
Alaska, with the Census county code. `county-to-climdivs.txt` maps `NCDC_FIPS_ID` to `POSTAL_FIPS_ID` for 3,104 of
the 3,142 counties with data. For the other 38 the script swaps the NOAA state code for the Census one, using the
state pairs the crosswalk itself shows plus 49 to 15 for Hawaii and 50 to 02 for Alaska, from the county readme's
state table. Those 38 are all 35 Alaska and Hawaii counties (the crosswalk has no rows for either state) and three
counties the crosswalk leaves out: LA 087 St Bernard, VA 735 Poquoson and WA 029 Island. DC is NOAA `18511`, filed
under Maryland, and the crosswalk maps it to `11001`. The crosswalk has three rows with no data: VA 515 Bedford city,
VA 560 Clifton Forge city (both now part of their counties) and VA 678 Lexington city.

**Connecticut.** NOAA has the 8 old counties, 09001 to 09015. The master has the 9 planning regions, 09110 to 09190.
The two do not nest, but the 169 towns nest in both. Each planning region gets the mean of the old counties it
overlaps. The weights are the land area of each overlap: the sum of the 2024 Gazetteer `ALAND` of the towns in both,
with each town's old county and region taken from the Census CT change crosswalk. The overlaps are exact, not computed
from boundary files. All monthly values are weighted, including degree days, and the annual columns are then derived
from the weighted months. Weights, as shares of each region's land:

| Region | Old counties (share of land) |
|---|---|
| 09110 Capitol | Hartford 0.629, Tolland 0.371 |
| 09120 Greater Bridgeport | Fairfield 1.000 |
| 09130 Lower Connecticut River Valley | Middlesex 0.871, New London 0.129 |
| 09140 Naugatuck Valley | Litchfield 0.287, New Haven 0.574, Fairfield 0.074, Hartford 0.064 |
| 09150 Northeastern Connecticut | Windham 0.878, New London 0.070, Tolland 0.052 |
| 09160 Northwest Hills | Litchfield 0.920, Hartford 0.080 |
| 09170 South Central Connecticut | New Haven 1.000 |
| 09180 Southeastern Connecticut | New London 0.955, Windham 0.045 |
| 09190 Western Connecticut | Fairfield 0.853, Litchfield 0.147 |

Hand check: 09120 matches NOAA's old Fairfield row exactly, with a July high of 83.8 and yearly precipitation of 48.92.

**Alaska.** nClimDiv covers all 30 Alaska boroughs and census areas, including the 2019 split into 02063 Chugach and
02066 Copper River. Temperature and precipitation are present for all 30. NOAA does not compute degree days for
Alaska ("the degree day algorithm does not work well for Alaska's climate"), so `cooling_degree_days` and
`heating_degree_days` are null there. Alaska's boroughs are huge and mostly mountain, glacier or tundra. A borough
average can be far from the town where people live: Anchorage averages 68.5 in of precipitation a year because the
borough includes the Chugach range, while the Anchorage airport station normal is 16.42 in. Treat Alaska values as area averages.

**Hawaii.** All 5 counties are present for temperature and precipitation. The degree-day files have no Hawaii rows
either; the readme does not say why. `cooling_degree_days` and `heating_degree_days` are null.

**Gaps.** Lexington city VA (51678) has no nClimDiv data. The crosswalk lists it, but the data files have no rows
for it. All its nClimDiv columns are null. It is not filled from Rockbridge County. It does have
`july_dewpoint_f` and snow.

**Annual values.** The annual average temperature is the plain mean of the 12 monthly means, as NOAA's annual values
are. Annual precipitation and degree days are sums of the 12 months.

**July dew point.** This is a zonal mean over each county polygon, lower 48 and DC only. The PRISM grid does not
cover Alaska or Hawaii, so those 35 counties are null. Each 4 km cell whose centre falls in the county counts
equally. Four Virginia independent cities are too small to hold a cell centre: 51600 Fairfax city, 51610 Falls
Church, 51678 Lexington and 51685 Manassas Park. For those, the script takes the mean of every cell the polygon
touches, so their value also reflects the ground around them.

**Snow.** NOAA has no county snowfall product. The value comes from the 5,749 stations with an `ANN-SNOW-NORMAL`.
Of those, 779 have completeness flag S (24 or more years) and 4,970 have P (provisional: 10 or more years, with gaps
not filled). Both are kept. Measurement flags M, Y and Z would drop a value, but none occur; X (rounded to zero) is
kept as 0. Stations are placed in counties by point in polygon on `cb_2024_us_county_500k`. A county with stations
gets their plain mean. A county with none gets the nearest station within 50 km of the county's internal point (the
master's lat/lon), with the distance in `snow_station_km`. Otherwise it is null.
- Mountain counties are poorly served. Stations sit in valleys and towns, so the county value says what the towns
  get, not the ski slopes. For example, Summit County CO is the mean of Dillon (115.5 in) and Breckenridge (184.6 in),
  which gives 150.0 in. The high SNOTEL sites in the county have no snowfall normal.
- Hawaii shows 0 in for all 5 counties: every Hawaii station with a snowfall normal has 0, and none of them is on the high summits where snow does fall.
- A simple station mean is not area-weighted. In counties with a snowbelt, the mix of stations moves the number:
  Erie County NY is 124.1 in, the mean of Buffalo (95.4), Wales (109.3) and Colden (167.6).

## Coverage, from the run on 2026-12-18

Out of the 3,144 master counties:

| Column(s) | Counties with a value | Missing |
|---|---|---|
| `july_high_f`, `jan_low_f`, `annual_avg_temp_f`, `annual_precip_in`, the month and summer/winter columns, `climate_from` | 3,143 | 51678 Lexington city VA |
| `cooling_degree_days`, `heating_degree_days` | 3,108 | Lexington, 30 Alaska, 5 Hawaii |
| `july_dewpoint_f` | 3,109 | 30 Alaska, 5 Hawaii |
| `annual_snow_in`, `snow_days_1in`, `snow_from`, `snow_station_count` | 3,123 (2,563 county stations, 560 nearest station) | 21, listed below |
| `climate_monthly`, all four values in all 12 months | 3,143 | Lexington |

No snow station within 50 km: AK 02070 Dillingham, 02130 Ketchikan Gateway, 02158 Kusilvak, 02188 Northwest Arctic,
02275 Wrangell; GA 13253 Seminole; ID 16029 Caribou, 16039 Elmore, 16047 Gooding, 16087 Washington; MI 26083
Keweenaw, 26153 Schoolcraft; MN 27007 Beltrami; MT 30035 Glacier, 30043 Jefferson, 30055 McCone; ND 38005 Benson;
OR 41069 Wheeler; SC 45043 Georgetown; SD 46102 Oglala Lakota; WA 53025 Grant. Keweenaw MI is among the snowiest
places in the Midwest, so a null there does not mean no snow.

Minimums the script enforces: 3,143 for the nClimDiv columns, 3,108 for degree days, 3,109 for dew point, 3,100 for
snow.

## Checks against NOAA's published normals

The county values are area averages. A station normal is one point, usually an airport, so a gap of a few degrees or
inches is expected. The fairer whole-table test compares each county with the mean of all NOAA station normals inside
it. The script prints both.

| County | Measure | This table | NOAA published station normal 1991-2020 | Reading |
|---|---|---|---|---|
| 04013 Maricopa AZ | July average high | 104.5 °F | 106.5 °F, Phoenix Sky Harbor (USW00023183, monthly normals) | County is 2 °F cooler. It includes desert mountains, and the airport sits in the urban heat island. Consistent. |
| 27053 Hennepin MN | January average low | 6.0 °F | 8.8 °F, Minneapolis-St Paul airport (USW00014922) | County is 2.8 °F colder than the airport. Consistent with the city being warmer at night. |
| 12086 Miami-Dade FL | Annual precipitation | 57.53 in | 67.41 in, Miami Intl (USW00012839); 62.87 in, mean of the 20 stations in the county | County is lower. The stations cluster in the wetter eastern city, while the western Everglades part has few stations and less rain (Royal Palm 57.36, Miami Beach 57.18). Plausible, but the largest gap of the checks. |
| 04013 / 27053 / 12086 | July dew point | 53.3 / 61.6 / 74.8 °F | 54.2 / 60.8 / 73.8 °F, mean of July hourly dew point normals at the same three airports | Within 1 °F each. Matches. |
| 36029 Erie NY | Annual snowfall | 124.1 in | 95.4 in, Buffalo | Higher because the county mean includes snowbelt Colden (167.6). Rule working as written. |
| 08117 Summit CO | Annual snowfall | 150.0 in | 184.6 in, Breckenridge | Mean of Dillon and Breckenridge. |
| 12086 Miami-Dade FL | Annual snowfall | 0.0 in | 0.0 in, Miami Intl | Matches. |

Whole table, nClimDiv minus the mean of the in-county station normals:
- Annual precipitation: 2,993 counties. Median −0.57 in, median absolute 0.98 in, 90th percentile absolute 3.06 in.
- Annual average temperature: 2,815 counties. Median +0.10 °F, median absolute 0.55 °F, 90th percentile absolute
  1.60 °F.

## heat_future

Grain: one row per county, scenario and period. Key: `fips`, `scenario`, `period`. 3,144 counties x 2 scenarios x
3 periods = 18,864 rows. Alaska and Hawaii rows are present with nulls, because the source is lower 48 and DC only.

| Column | Meaning | Unit | Source field |
|---|---|---|---|
| `fips` | County | | CRIS `GEOID` (TIGER/Line 2023; CT as planning regions) |
| `scenario` | `ssp245` (middle emissions) or `ssp585` (very high emissions) | | CRIS field suffix `_SSP245`, `_SSP585` |
| `period` | `1991-2020`, `2040-2069` or `2070-2099`; each value is a 30-year average | | script |
| `days_over_90f` | Days a year with a high of 90 °F or more. Multi-model mean of the 16 LOCA2 models | days | `TMAXDAYSGE90F` |
| `days_over_95f` | Days a year with a high of 95 °F or more | days | `TMAXDAYSGE95F` |
| `days_over_100f` | Days a year with a high of 100 °F or more | days | `TMAXDAYSGE100F` |
| `nights_over_70f` | Nights a year with a low of 70 °F or more | days | `TMINDAYSGE70F` |
| `nights_over_75f` | Nights a year with a low of 75 °F or more | days | `TMINDAYSGE75F` |
| `<measure>_model_min`, `<measure>_model_max` | Lowest and highest of the 16 models' own 30-year means: how far the models disagree | days | same |
| `n_models` | Models averaged, 16 everywhere there is data | | script |

"Over" means "at or above", as CRIS counts it.

### Source

- **NOAA Climate Resilience Information System (CRIS), "CRIS Zonal Statistics by County"**: county summaries of the
  downscaled CMIP6 projections made for the 5th National Climate Assessment. ArcGIS feature service, public, no key:
  https://services3.arcgis.com/0Fs3HcaFfvzXvm7w/arcgis/rest/services/CRIS_County_D/FeatureServer
  (item https://www.arcgis.com/home/item.html?id=f5134f46a5a3491f8259145271644eed, owner `maps_nationalclimate`,
  item modified 2026-05-06). Tables used: 5 "Modeled History (Annual)" (1950-2014), 6 "Modeled Projections
  (Annual)" (2015-2100) and, for the checks, 4 "Observed Climatology (Annual)".
- Rows are per county, year, `MODEL_SET` and `MODEL`. Only `MODEL_SET = 'LOCA2'` is used, with the 16 named models:
  ACCESS-CM2, ACCESS-ESM1-5, BCC-CSM2-MR, CanESM5, EC-Earth3, FGOALS-g3, GFDL-ESM4, INM-CM4-8, INM-CM5-0,
  IPSL-CM6A-LR, MIROC6, MPI-ESM1-2-HR, MPI-ESM1-2-LR, MRI-ESM2-0, NorESM2-LM and NorESM2-MM. The service's STAR
  rows, a second downscaling method, are left out. So are its `Ensemble` rows: CRIS's weighted ensemble of LOCA2,
  STAR and both blended.
- County polygons are TIGER/Line 2023, per the item. The service has exactly 3,109 counties: the lower 48 and DC,
  with CT as the 9 planning regions 09110 to 09190. Every key is in the master and none is missing outside Alaska
  and Hawaii.
- Terms: "This work is licensed under a Creative Commons by Attribution 4.0 International (CC BY 4.0) license."
- Credit line, from the item's credits with the date filled in: "U.S. Federal Government, 2024: Climate
  Resilience Information System. [Online] https://cris.climate.gov. Accessed 18 Dec 2026." The app can shorten it to
  "Future heat: NOAA Climate Resilience Information System (LOCA2 CMIP6 projections, 5th National Climate
  Assessment), CC BY 4.0."

### Choices the script makes

- **Fetching.** The script asks the service for server-side averages per county (`outStatistics` avg grouped by
  `GEOID`), one model and one year span per query, in pages of 2,000. That is 129 requests, one at a time, each
  cached as JSON. A rerun makes no requests.
- **Same-model baseline.** `1991-2020` comes from the models, not from observations, so then and later come from the
  same models. CMIP6 historical runs end in 2014. So for each model, 1991-2020 is 1991-2014 from modeled history plus
  2015-2020 from that scenario's run, weighted 24 to 6 years. That is why the `1991-2020` rows differ slightly
  between `ssp245` and `ssp585`: for days ≥ 90 °F, by a median of 0.2 days and at most 1.4. The script stops if any county lacks a year.
- **Mean and spread.** Each model's 30-year average is taken first. Then the 16 are combined: the plain mean with
  equal weights, and the min and max across models. This is not CRIS's weighted ensemble.
- **Scenarios.** SSP2-4.5 and SSP5-8.5. The service also has SSP3-7.0; it is not used.
- **Alaska and Hawaii.** Null: CRIS has no downscaled county data there. The NCA5 Atlas uses global models and
  station-level STAR data for those states, not county summaries.

### Checks, from the run on 2026-12-18

Multi-model mean, with the model range in brackets:

| County | Observed 1991-2020, days ≥ 90 °F | Models, 1991-2020 | SSP2-4.5 2040-2069 | SSP5-8.5 2040-2069 | SSP5-8.5 2070-2099 |
|---|---|---|---|---|---|
| 48453 Travis TX | 110.0 nClimGrid, 111.7 Livneh | 116 [108-125] | 144 [130-166] | 154 [144-181] | 184 [153-227] |
| 04013 Maricopa AZ | 158.2 nClimGrid, 163.2 Livneh | 164 [158-168] | 184 [175-197] | 192 [182-208] | 212 [194-239] |
| 27053 Hennepin MN | 6.2 nClimGrid, 8.3 Livneh | 13 [9-20] | 37 [22-63] | 48 [29-80] | 80 [46-120] |
| 12086 Miami-Dade FL | 100.4 nClimGrid, 81.8 Livneh | 89 [80-99] | 140 [122-164] | 158 [137-185] | 200 [169-242] |

The observed values are CRIS's own nClimGrid and Livneh county series. Livneh has 23 years in 1991-2020 in this
service.

- Travis TX against the research note's expectation of about 107 days now and 141 mid-century: here it is 116 now
  and 144 at mid-century under SSP2-4.5. The note's numbers came from CMRA, an older product built on CMIP5 models
  under RCP4.5. The two agree in size and direction.
- Travis TX, SSP2-4.5, 1991-2020 to 2040-2069: days ≥ 95 °F go from 64.4 to 100.9, days ≥ 100 °F from 19.0 to
  49.8, nights ≥ 70 °F from 102.9 to 133.2, and nights ≥ 75 °F from 26.9 to 77.2.
- Whole table, models' 1991-2020 (SSP2-4.5 leg) minus observed nClimGrid 1991-2020, for all 3,109 counties:
  - Days ≥ 90 °F: median +8.1, median absolute 8.2, 90th percentile absolute 14.9. Where nClimGrid has 30 or more
    such days, the median gap is +10.9; where it has fewer than 10, it is +2.6 (800 counties).
  - Nights ≥ 70 °F: median +0.9, median absolute 2.2, 90th percentile absolute 7.9.

  So the models' "1991-2020" runs warmer than the observed record for hot days. Say "about N more hot days than
  today" from the same-model numbers, or put the models' change on top of an observed baseline. Do not set the
  models' 2050 number beside NOAA's observed one as if they were one series.

### Not used, and why

- **NCA5 Atlas warming-level layers** (four feature services, for example
  `.../NCA_Atlas_GWL_2C/FeatureServer`, CC BY 4.0). Each holds only the change from the 1991-2020 average at
  +1.5, +2, +3 and +4 °C, not days per year. They have no 90 °F threshold and no model spread. They blend LOCA2
  with STAR-ESDM and all come from SSP5-8.5. CRIS above has the same underlying projections with totals, per-model
  rows, scenarios and periods, so it was used instead.
- **USGS "CMIP6-LOCA2 spatial summaries of counties (TIGER 2023)"**, DOI https://doi.org/10.5066/P1N9IRWC, file
  `CMIP6-LOCA2_Thresholds_1950-2100_County2023_annual.nc`. A script cannot download it without a login or a captcha.
  ScienceBase keeps it in S3:
  - The listed links open the ScienceBase Manager app, which calls Keycloak login on load.
  - The bucket returns 403.
  - The catalog's request page says "Before downloading, please complete the captcha."
  - The GraphQL download call returns `UNAUTHENTICATED`.
  - `sciencebasepy` 2.0.22 needs a Keycloak login for S3 files.

  Its metadata is kept in `data-local/raw/loca2/`.
- **READI and CMRA county screening services**: these use RCP scenarios, which means the older CMIP5 models. They
  were not used.
