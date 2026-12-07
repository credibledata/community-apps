# Tables from the na builder (US and Canada stations)

Builder: `pipeline/na/` (entry point `pipeline/na/run.sh`). Shared season rules: `pipeline/shared/seasons.py`.
Built 2026-12-03. Row counts and the date each source runs through are in "Sizes and dates" at the end.

## Conventions

- Units: metres for elevation, centimetres for snow depth and snowfall, millimetres for snow water (SWE) and
  precipitation, degrees C. Source values in inches or degrees F are converted.
- `season` is the start year of a 1 Aug to 31 Jul season (2026 = 2026-27). `dos` is day of season, 0 = 1 Aug, on a
  fixed 365-day calendar: 29 Feb shares 28 Feb's dos, so dos 243 is always 1 Apr. Every na station is in the north.
- `station_id` is `<source>:<native id>`: `snotel:366:UT:SNTL`, `ghcnd:USC00420072`, `eccc:1108906`,
  `bc_pillow:1A01P`, `canswe:ALE-05AA805`, `course:06K12:CO:SNOW`, `course:bc:1A01`.
- Missing is null, never zero. A value that failed the source's QC flag is null.
- Date conventions. SNOTEL values are "start of day" (the midnight reading, local standard time), as the NRCS
  Report Generator gives them; the AWDB REST API dates the same value one day earlier. GHCN and ECCC are dated by
  the observation day (a morning reading for most manual observers). BC pillows use the 16:00 UTC reading
  (08:00 PST) of each day.
- Complete: a station-season is complete when 90% of 1 Nov to 30 Apr (163 of 181 days) has a value for the measure.
- Normal: the median of complete seasons 1991-2020 for the same dos. No percentiles from fewer than 10 such
  seasons.
- Thresholds: snow cover is SWE >= 5 mm or depth >= 2.5 cm; a powder day is >= 15 cm of new snow; a skiable base
  is depth >= 75 cm, or SWE >= 200 mm where the series is SWE (about a 75 cm base at a typical density).

## stations/na.parquet

Grain: one row per station with daily or survey data. Written as `stations/na.parquet` so the global builder can
write `stations/global.parquet` beside it with the same columns.

| column | meaning |
|---|---|
| source | snotel, ghcnd, eccc, bc_pillow, canswe, course |
| station_id | `<source>:<native id>` |
| native_id | the agency's own id (SNOTEL triplet, GHCN id, ECCC climate id, BC location id, CanSWE id) |
| name, lat, lon, elev_m | as the agency publishes them (SNOTEL elevation converted from feet) |
| country | US or CA |
| admin_region | state or province code where known |
| network | plain description: NRCS SNOTEL, NWS Cooperative Observer, CoCoRaHS, ECCC climate, BC River Forecast Centre automated snow weather station (operator), CanSWE: provider (method), NRCS snow course, BC manual snow survey |
| first_date, last_date | first and last day with data in our tables |
| is_hero | the long-record stars: Alta, Tahoe City, Crested Butte, Mount Washington, Paradise (Rainier), Breckenridge, Mount Mansfield, Stevens Pass, Soda Springs, Mammoth Lakes, Berthoud Pass (GHCN); Brighton, Snowbird, Berthoud Summit, Palisades Tahoe, Paradise, Mt Rose Ski Area (SNOTEL); Whistler Roundhouse (ECCC) |
| credit | key(s) into the Credits section, comma separated |
| hemisphere | N |
| selected_as | GHCN and ECCC only: why the station is in the set (mountain, trend, high, hero, eccc) |

GHCN selection (2,116 ghcnd plus 321 eccc stations), from SNOW and SNWD seasons that are complete:
- mountain: for every US or Canadian ski area, the 2 stations with the most complete seasons within 30 km and inside
  the area's base-to-summit range plus or minus 300 m (5 or more complete seasons, data since 2020);
- trend: in every 1 x 1 degree box, the station with the most complete seasons (60 or more, last complete 2015 or later);
- high: every station at 1,800 m or more with 20 or more complete seasons;
- hero: the hand list above.
GHCN's SNOTEL copies (USS ids) are left out: SNOTEL comes from NRCS directly. Canadian stations chosen for ECCC
freshness are listed once, under eccc (see station_daily/eccc).

## station_daily/<source>.parquet

Grain: one row per station per day with any value. Files: `snotel`, `ghcnd`, `eccc`, `bc_pillow`, `canswe`.
Sorted by station_id, date.

| column | unit | meaning |
|---|---|---|
| station_id, date, season, dos | | |
| swe_mm | mm | snow water: how much water the snowpack holds (SNOTEL, BC pillows, CanSWE) |
| depth_cm | cm | snow on the ground |
| snowfall_cm | cm | new snow in the day (GHCN SNOW, ECCC TOTAL_SNOW); trace is 0 |
| precip_mm | mm | precipitation in the day (SNOTEL PRCP increment, GHCN PRCP, ECCC TOTAL_PRECIPITATION) |
| tmax_c, tmin_c | C | daily max and min air temperature |

Per source:
- snotel: every SNOTEL site, full period of record (WTEQ, SNWD, PRCP, TMAX, TMIN). Physical range checks only
  (SWE 0-200 in, depth 0-500 in). Caveat: NRCS warns of a known SNOTEL air temperature bias from the sensor
  conversion equation, which inflates warming trends around the mid-2000s sensor change. Do not show SNOTEL
  temperature trends. Depth sensors mostly arrived 1997-2006, so depth history is much shorter than SWE history.
- ghcnd: SNOW, SNWD, PRCP, TMAX, TMIN for the selected set, rows with a non-blank GHCN quality flag dropped.
  Station moves keep the same id and snowfall observing practice changed over the decades, so single-station
  trends carry breaks; prefer statements over many stations.
- eccc: Canadian stations at 900 m or higher, or within 30 km of a Canadian ski area, reporting daily this
  season. History is the GHCN-Daily copy of the ECCC record (CAN* ids); 1 Aug 2026 onward comes from the ECCC
  climate-daily API, which wins where both exist. ECCC values flagged M (missing), A or F (accumulated over
  several days) or C (amount uncertain) are null; T (trace) is 0.
- bc_pillow: BC River Forecast Centre automated snow weather stations: daily SWE archive, the current season's
  daily file, and the 16:00 UTC hourly reading where the daily is missing; depth from the hourly archives at
  16:00 UTC. Current-season data are raw (not yet checked by the agency). SWE over 4,000 mm and depth over
  1,500 cm are dropped as sensor errors.
- canswe: CanSWE v8, all providers except BC Environment (covered by bc_pillow and the BC manual surveys) and
  Hydro-Quebec (CC BY-NC-SA, see Credits). Pillows are daily; manual surveys are a few dates a season, so they
  never make a complete season and appear mainly in april1_courses. Ends 31 Jul 2025.

## station_season/na.parquet

Grain: one row per station per season with any data. Same columns as `station_season/global.parquet`.

| column | unit | meaning |
|---|---|---|
| station_id, season | | |
| days_present | days | days of 1 Nov-30 Apr with a value for the cover measure (swe, else depth, else snowfall) |
| complete | bool | days_present >= 163 and the season is over |
| cover_measure | | swe_mm or depth_cm: which series snow_on and melt_out rest on |
| complete_swe, complete_depth, complete_snowfall | bool | completeness per measure |
| snow_on | date | first day of the first run of 30 or more days of snow cover (gaps up to 5 days bridged) |
| melt_out | date | first day after the season's peak with a measured value under the cover threshold |
| snow_on_dos, melt_out_dos | dos | the same as day of season, for trend charts |
| peak_swe_mm, peak_swe_date | mm, date | season's highest SWE and when |
| peak_depth_cm, peak_depth_date | cm, date | season's deepest snow and when |
| days_depth_ge_30 | days | days with 30 cm or more on the ground |
| total_snowfall_cm | cm | sum of measured daily snowfall, 1 Aug-31 Jul |
| powder_days | days | days with 15 cm or more of new snow |
| max_24h_snowfall_cm | cm | biggest day |
| apr1_swe_mm | mm | SWE on 1 Apr (nearest reading within 3 days) |
| snow_fraction | 0-1 | share of Nov-Mar precipitation that fell as snow: precipitation on days with 0.3 cm or more of measured snowfall over all precipitation, on days where both were measured; needs 90% of Nov-Mar days and 25 mm of precipitation. GHCN and ECCC stations only (null at SNOTEL and pillows, which measure no snowfall; the shared module's SWE-gain version ran near 1 there and is not used) |

Past seasons: a measure's columns are null unless that measure is complete for the season. The current season
(2026) shows values to date and `complete` is false.

## station_climatology/na.parquet

Grain: station x measure (swe, depth) x dos 0-364.

| column | meaning |
|---|---|
| station_id, measure, dos | measure is swe (mm) or depth (cm) |
| p10, p25, p50, p75, p90 | percentiles over complete seasons 1991-2020 (null when fewer than 10) |
| n_seasons | complete seasons 1991-2020 behind the percentiles |
| min, min_season, max, max_season | lowest and highest value on that dos over all complete seasons, any year, and the season |
| n_seasons_all | complete seasons of any year |
| source | file the station came from |
| official_median | SNOTEL only: the NRCS official 1991-2020 daily median from the Report Generator, for comparison with our p50 (NRCS fills short records by regression, so the two differ a little; ours uses only measured complete seasons) |

## station_now/na.parquet

Grain: one row per station with a value in the last 14 days.

| column | meaning |
|---|---|
| station_id, as_of, dos | as_of is the latest day with a value this season |
| measure | swe (SNOTEL, pillows) or depth: what pct_of_median and percentile refer to |
| swe_mm, depth_cm | values on as_of |
| median | the 1991-2020 median on that dos (same unit as measure): the climatology's p50 |
| pct_of_median | value / median x 100; null when the median is under 2.5 mm SWE or 1 cm depth |
| percentile | where today sits among complete 1991-2020 seasons on that dos (0-100), read off the climatology row: linear between min, p10, p25, p50, p75, p90 and max (at 0, 10, 25, 50, 75, 90, 100), the middle where today equals knots. The daily refresh reads it the same way from the published normals (seasons.vs_normal) |
| n_seasons | complete 1991-2020 seasons behind median and percentile |
| last_season_value | same measure, same dos, last season |
| analogs | list of the 5 past complete seasons closest to this one by RMSE of the measure from 1 Oct to as_of: season, rmse, peak, peak_date, melt_out, apr1_swe_mm |

## station_weekly_odds/na.parquet

Grain: station x week_of_season (0-52; week 0 = 1-7 Aug).

| column | meaning |
|---|---|
| p_base_ge_75cm | chance that a day in that week has a skiable base: depth >= 75 cm, or SWE >= 200 mm for SWE series (see base_measure) |
| base_measure | `depth_cm>=75` or `swe_mm>=200`; a station with both uses the one with the longer complete record |
| n_seasons_base | complete seasons behind it (1991 to 2025) |
| p_powder_day | share of seasons with at least one day of 15 cm or more of new snow that week (weeks with 70% of days measured) |
| n_seasons_powder | complete snowfall seasons behind it; SNOTEL and pillows have no snowfall sensor, so null there |
| source | |

## records/na.parquet

Grain: station x record_type x rank (top 3, at least 3 days apart, 60 days apart for depth and SWE).

| column | meaning |
|---|---|
| record_type | snowfall_24h, snowfall_3day (cm); depth (cm); swe (mm); swe_gain_24h, swe_gain_3day (mm; the atmospheric-river days at pillows) |
| rank, value, unit | |
| date, end_date | the day (or first and last day of the 3-day window) |
| season | |

QC. Snowfall: GHCN rows already passed the quality flag; a day also needs a rise in measured depth the same
day, and 25 cm or more of snow on a day with 0 mm measured precipitation is dropped; caps 195 cm a day and 400
cm in 3 days (the US 24 h record is 193 cm). Depth and SWE: the value must be measured with 2 of the 3 days on each
side measured, and no more than 30% (+10) above the largest of them; caps 1,200 cm and 4,000 mm; where SWE was
measured the same day, the depth must give a density of 0.08-0.65; no depth records in Jul-Sep. SWE gains (dated
by the day the snow fell, Oct-May only): still 70% there two days later, at most 250 mm a day, and at SNOTEL backed
by 3-day precipitation of at least half the gain. Then two station-level passes: a rank-1 value more than twice the
next is dropped (repeatedly), and a depth or SWE record more than 3 times the station's median season peak and above it by 100 cm (300 mm SWE), with 5 or
more complete seasons, is dropped. This removed, for example, a 737 cm depth in Mason City, Iowa (1905) and
1,029 cm at a 500 m Alaska SNOTEL site in June.

## april1_courses.parquet

Grain: one row per course per year: the survey dated closest to 1 Apr between 16 Mar and 20 Apr.

| column | meaning |
|---|---|
| course_id | `course:<triplet>` (NRCS), `course:bc:<id>` (BC), `canswe:<id>` (other Canadian provinces) |
| name, lat, lon, elev_m, country, admin_region, network, credit | |
| year, survey_date | |
| swe_mm, depth_cm | |
| n_years | years on record for the course |

Sources: NRCS snow courses for the US (AWDB network SNOW, semimonthly series with the survey date; the AWDB copies
of Alberta, BC and Yukon courses are left out), BC manual snow surveys (surveys coded PROBLEM dropped), CanSWE
manual surveys outside BC (Hydro-Quebec left out). Survey dates mistyped beyond today (one BC row said 3011) are
dropped.

2026 reads low, and that is in the source data, not an artifact: the 1 April 2026 readings median about 22% of
each course's 1991-2020 median (aggregate about 38%), with a third of courses at 0. SNOTEL pillows, a separate
automated network, agree: on 1 Apr 2026 the median site was at 0-7% of its NRCS median in UT, CO, CA, NV, OR,
NM and AZ, about 45-70% in WA, WY, ID and MT, and near normal in Alaska and BC. Brighton, UT went from 16.2 in of
SWE on 15 Mar to 5.8 in on 1 Apr and melted out by 1 May. The only comparable year in the record is 2015 (Sierra
and Cascades at 0-5%). Two cautions: 2026 has fewer courses than usual (830 with a 1991-2020 median against about
1,130 in other recent years), so compare course by course, not a raw average across all courses; and NRCS data
stay "subject to revision".

## noaa_normals.parquet

Grain: one row per US station with NOAA 1991-2020 snow normals (station_id uses the ghcnd prefix; `in_stations`
says whether it is in stations/na).

Columns: name, lat, lon, elev_m; snowfall_normal_cm (annual) and snowfall_djf_cm, snowfall_mam_cm,
snowfall_son_cm; days_snowfall_ge_2_5cm, _ge_12_7cm, _ge_25_4cm (1, 5 and 10 inches); days_depth_ge_2_5cm,
_ge_12_7cm, _ge_25_4cm; snowfall_normal_flag (NOAA completeness flag: S standard, P provisional or incomplete) and
snowfall_normal_years; white_christmas_pct (chance of 1 inch, 2.5 cm, or more on the ground on 25 Dec),
dec25_depth_ge_12_7cm_pct, dec25_snowfall_ge_2_5cm_pct, white_christmas_flag, white_christmas_years.

## region_early_vs_april.parquet

"Is a slow start a bad winter?" Grain: region_type x region x early_date.

| column | meaning |
|---|---|
| region_type | state_or_province, or ski_region (Rockies US: CO UT WY MT ID NM AZ SD; Sierra and Cascades: CA OR WA NV; Alaska; BC and Alberta: BC pillows) |
| early_date, late_date | 12-03 (today's date) or 01-01, against 04-01 |
| n_sites, n_site_seasons | SNOTEL and BC pillow site-seasons that are complete and have a median of 10 mm or more on the early date |
| rho_site_seasons | Spearman rank correlation between percent of median on the early date and on 1 Apr, over all site-seasons |
| n_seasons, rho_regional_index | the same over seasons, using each season's median percent across the region's sites (seasons with 3 or more sites; null under 10 seasons) |
| first_season, last_season | |
| share_below_70_early_ending_below_90, n_below_70_early | of site-seasons below 70% on the early date, the share still below 90% on 1 Apr |

Site-seasons in one region are not independent (one storm hits many sites), so rho_regional_index is the honest
number to quote; rho_site_seasons shows the spread.

## ua_swe_area_daily.parquet (and ua_swe_area_points.parquet)

Grain: US ski area x point x day, 1 Oct 1981 to two days ago. CONUS only (no Alaska).

| column | meaning |
|---|---|
| area_id | OpenSkiMap id (ski_areas) |
| point | base, mid, or label (the area's label point when it has no base point); mid is dropped when it falls in the same 4 km cell as base |
| date, season, dos | |
| swe_mm, depth_cm | the 4 km cell's modelled snow water and depth |
| ua_label | stable (water-year files), provisional or early (daily files from WY2026 on; recent days change as runs are redone) |

ua_swe_area_points: area_id, point, lat, lon (the point asked for), i, j, cell_lat, cell_lon (the cell used).
Caveat: a 4 km cell average, model plus station assimilation, not the snow at the lift; at a ski area it often
sits between the base and summit.

## nohrsc_area_daily.parquet

Grain: US ski area x point (same points as UA) x day, 1 Oct to 15 Jun, seasons 2008 to now.

| column | meaning |
|---|---|
| date | the 24 h ending 12:00 UTC on that date |
| snowfall_cm | 24 h snowfall after QC (null when flagged) |
| raw_cm | the grid value |
| qc_flag | over_cap (more than 120 cm in 24 h; the analysis puts 1-3 m bullseyes in big atmospheric rivers) or isolated_peak (more than twice the 90th percentile of the 5 x 5 cells around plus 15 cm) |

Caveat: an analysis of station reports and radar, not a measurement. Use for powder-day odds where no station
measures snowfall; treat single days over 75 cm as doubtful.

## Credits

| key | source | licence | attribution text |
|---|---|---|---|
| nrcs_awdb | USDA NRCS National Water and Climate Center, SNOTEL and snow courses (AWDB, Report Generator) | US Government work, public domain (17 U.S.C. 105) | "USDA Natural Resources Conservation Service, National Water and Climate Center, SNOTEL." Data are provisional and subject to revision. https://www.nrcs.usda.gov/wps/portal/wcc/home/ |
| ghcnd | NOAA NCEI GHCN-Daily, via the NOAA Open Data Dissemination program on AWS | US Government work, public domain | "Menne, M.J., I. Durre, R.S. Vose, B.E. Gleason, and T.G. Houston, 2012: An overview of the Global Historical Climatology Network-Daily Database. J. Atmos. Oceanic Technol., 29, 897-910, doi:10.1175/JTECH-D-11-00103.1" and "Menne et al. 2012: Global Historical Climatology Network - Daily (GHCN-Daily), Version 3, NOAA NCEI, doi:10.7289/V5D21VHZ" |
| cocorahs | CoCoRaHS (Community Collaborative Rain, Hail and Snow Network), the US1 and CA1 stations inside GHCN-Daily | CC BY 4.0; credit required when displayed | "Data from CoCoRaHS, www.cocorahs.org (CC BY 4.0)" |
| noaa_normals | NOAA NCEI U.S. Climate Normals 1991-2020 | public domain | "NOAA NCEI U.S. Climate Normals 1991-2020" |
| eccc | Environment and Climate Change Canada climate daily (MSC GeoMet OGC API) | ECCC Data Servers End-use Licence | "Data Source: Environment and Climate Change Canada." No endorsement implied. https://eccc-msc.github.io/open-data/licence/readme_en/ |
| bc_rfc | BC Ministry of Water, Land and Resource Stewardship, River Forecast Centre: automated snow weather stations and manual snow surveys; locations from DataBC | Open Government Licence - British Columbia | "Contains information licensed under the Open Government Licence - British Columbia." |
| canswe | CanSWE v8, Vionnet, V., Mortimer, C., Brady, M., Arnal, L., Brown, R. et al., Canadian historical Snow Water Equivalent dataset (CanSWE, 1928-2025), Zenodo, doi:10.5281/zenodo.19075529; described in Vionnet et al. 2021, ESSD | Open Government Licence - Canada (Zenodo lists "canada-crown"); Hydro-Quebec's records are CC BY-NC-SA 4.0 and are left out | "Contains information licensed under the Open Government Licence - Canada. CanSWE v8 (Vionnet et al. 2021)." |
| ua_swe | University of Arizona daily 4 km SWE and snow depth (UA SWE) | NSIDC: citation required; NASA-funded, no use restrictions stated for the archived NSIDC-0719 | "Broxton, P., X. Zeng, and N. Dawson. 2019. Daily 4 km Gridded SWE and Snow Depth from Assimilated In-Situ and Modeled Data over the Conterminous US, Version 1. NSIDC-0719. doi:10.5067/0GGPB220EX6A" and Zeng et al. 2018, GRL |
| nohrsc | NOAA NWS National Operational Hydrologic Remote Sensing Center, National Snowfall Analysis v2 | public domain (https://www.weather.gov/disclaimer) | "NOAA NWS NOHRSC National Snowfall Analysis" |

Licence doubts to settle before anything is published:
1. UA SWE: the archived product (NSIDC-0719, WY1982-2023) asks only for citation. The WY2024-2025 files and the
   daily "provisional" and "early" files on climate.arizona.edu state no licence at all; ask the authors before
   republishing tables derived from them.
2. OGL-BC: the River Forecast Centre download pages do not carry the licence text themselves; the OGL-BC comes from
   the Open Canada and DataBC catalogue entries. Confirm the exact wording on the DataBC page.
3. CanSWE: the file's own `redistribution` attribute says OGL-Canada, Zenodo says "canada-crown", and Hydro-Quebec's
   part is non-commercial (left out here). Read ReadMe_CanSWE_v8.pdf (saved in data-local/raw/canswe) for the
   exact terms.
4. ECCC: the licence forbids implying endorsement; keep the attribution line plain.

## Sizes and dates

Built 2026-12-03 (late evening, US Pacific time).

| table | rows | span | data runs through |
|---|---|---|---|
| stations/na | 8,605 (932 snotel, 2,116 ghcnd, 321 eccc, 175 bc_pillow, 2,239 canswe, 2,822 course) | | |
| station_daily/snotel | 12.5 M | 1937-10-01 (most sites 1978-86) | 2026-12-03 |
| station_daily/ghcnd | 61.1 M | 1840 | 2026-11-30 (COOP stations can lag weeks; CoCoRaHS and first-order fill in over days) |
| station_daily/eccc | 3.4 M | 1866 | 2026-12-02 |
| station_daily/bc_pillow | 0.86 M | 1967-10-01 | 2026-12-03 |
| station_daily/canswe | 0.47 M | 1937 | 2025-07-31 (v8 ends with the 2024-25 season) |
| station_season/na | 272 K | seasons 1839-2026 | |
| station_climatology/na | 1.6 M (3,369 stations) | | |
| station_now/na | 2,123 | as_of 2026-11-19 to 2026-12-03 | |
| station_weekly_odds/na | 174 K (3,279 stations) | | |
| records/na | 32,198 | 1891-2026 | |
| april1_courses | 154,514 (4,782 courses) | 1910-2026 | last survey 2026-04-17 |
| noaa_normals | 5,749 (1,296 in stations/na) | 1991-2020 | static (NOAA, 2021, rev. 2023) |
| region_early_vs_april | 36 | seasons 1963-2025 | |
| ua_swe_area_daily | 11.4 M (688 points, 558 US areas) | 1981-10-01 | 2026-12-02 ("early" run) |
| nohrsc_area_daily | 3.24 M | 2008-10-01 | 2026-12-02 |

Disk: data-local is about 3.0 GB in total for all builders at the time of writing (na raw about 1.3 GB, na tables
about 330 MB). UA water-year files (3 GB transfer) and NOHRSC grids (1.4 GB) were streamed and discarded.
