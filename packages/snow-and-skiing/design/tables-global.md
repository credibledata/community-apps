# Gridded, global and European/Japanese station tables (builder: global)

Rebuild everything: `pipeline/global/run.sh` (needs `ski_areas.parquet` from the ski builder). Downloads are cached
under `data-local/raw/<source>/` where that saves a refetch; ERA5 and IMS files are streamed and deleted. A full
rebuild from nothing moves about 115 GB from the Open-Meteo bucket and 3.7 GB from NSIDC and takes about 2 hours;
JMA's one-request-a-second limit makes its first fetch about 80 minutes. Shared season rules live in
`pipeline/shared/seasons.py` (also used by the na builder). All tables are in `data-local/tables/`.

Built 2026-12-03/04 (UTC). Row counts and the date each source runs through are in the last two sections.

## Rules that apply to every table here

- **Season and day of season.** A season runs 1 Aug to 31 Jul in the north and 1 Feb to 31 Jan in the south,
  labelled by its start year (2026 = 2026-27). `dos` 0 is 1 Aug (or 1 Feb) on a fixed 365-day calendar: 29 Feb
  shares 28 Feb's dos. `week_of_season` is `dos // 7`.
- **Normal** is the 1991-2020 median for the same dos over complete seasons only, and is null when fewer than 10
  complete 1991-2020 seasons exist (`n_seasons` says how many).
- **Complete** means at least 90% of the days from 1 Nov to 30 Apr (1 May to 31 Oct in the south) have a value.
  The current season is never complete. ERA5-Land cells are complete in every past season.
- **Missing stays null.** A gap is never a zero. Implausible values (depth over 1,500 cm, a day's snowfall over
  250 cm, negative values) are set to null.
- **Units.** cm for snow depth and snowfall, mm for snow water and precipitation, m for elevation, degrees C.

## Credits (exact attribution and licence per source)

| Key (`credit`) | Source | Gives | Licence | Attribution text | Link |
|---|---|---|---|---|---|
| rutgers | Rutgers University Global Snow Lab, NOAA CDR of NH snow cover extent | `nh_snow_week`, `nh_snow_month` | NOAA CDR open data policy: "no restrictions are placed upon their use"; citation requested | "Snow cover extent: Rutgers University Global Snow Lab. Robinson, D. A., Estilow, T. W., and NOAA CDR Program (2012): NOAA Climate Data Record (CDR) of Northern Hemisphere Snow Cover Extent, Version 1. doi:10.7289/V5N014G9" | https://climate.rutgers.edu/snowcover/ |
| era5_land | ERA5-Land (ECMWF, Copernicus Climate Change Service) via Open-Meteo's open data bucket | `cell_*` snow depth | CC BY 4.0 (Copernicus licence replaced by CC BY 4.0 on 2 Jul 2025; the AWS bucket is listed CC BY 4.0) | "Contains modified Copernicus Climate Change Service information 2026. ERA5-Land: Muñoz Sabater, J. (2019), doi:10.24381/cds.e2161bac. Data via Open-Meteo.com (open data on AWS)." | https://registry.opendata.aws/open-meteo/ |
| era5 | ERA5 (0.25 degree) via the same bucket | `cell_daily.snowfall_cm` | CC BY 4.0 | "Contains modified Copernicus Climate Change Service information 2026. ERA5: Hersbach, H. et al. (2023), doi:10.24381/cds.adbb2d47. Data via Open-Meteo.com." | https://registry.opendata.aws/open-meteo/ |
| ims | NOAA IMS (U.S. National Ice Center) via NSIDC | `ims_area`, `ims_area_season` | US government work; citation required as a condition of use | "U.S. National Ice Center (2008). IMS Daily Northern Hemisphere Snow and Ice Analysis at 1 km, 4 km, and 24 km Resolutions, Version 1. Boulder, Colorado USA. NSIDC. doi:10.7265/N52R3PMC" | https://nsidc.org/data/g02156 |
| meteoswiss | MeteoSwiss open data | stations `meteoswiss:*` | CC BY 4.0 | "Source: MeteoSwiss" | https://opendatadocs.meteoswiss.ch/general/terms-of-use |
| slf | WSL Institute for Snow and Avalanche Research SLF | stations `slf:*` | CC BY 4.0, with a clearly visible reference and a link to www.slf.ch | "Data: WSL Institute for Snow and Avalanche Research SLF (www.slf.ch)" | https://www.slf.ch/en/services-and-products/slf-data-service/ |
| meteofrance | Météo-France, daily climatological data | stations `meteofrance:*` | Licence Ouverte / Open Licence 2.0 (Etalab) | "Source: Météo-France, données climatologiques de base quotidiennes, last updated <data runs through date>" | https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes/ |
| geosphere | GeoSphere Austria, daily station data | stations `geosphere:*` | CC BY 4.0 | "Data: GeoSphere Austria, klima-v2-1d, doi:10.60669/gs6w-jd70" | https://data.hub.geosphere.at/ |
| geosphere_snowgrid | GeoSphere Austria, SNOWGRID-CL | stations `snowgrid:*` | CC BY 4.0 | "Data: GeoSphere Austria, SNOWGRID-CL, doi:10.60669/fsxx-6977" | https://data.hub.geosphere.at/ |
| dwd | Deutscher Wetterdienst | station `dwd:05792` (Zugspitze) | CC BY 4.0 | "Source: Deutscher Wetterdienst" | https://opendata.dwd.de/ |
| jma | Japan Meteorological Agency | stations `jma:*` | Public Data License v1.0 (compatible with CC BY 4.0) | "Source: Japan Meteorological Agency website (https://www.data.jma.go.jp/stats/etrn/), processed by Credible for Snowline" | https://www.jma.go.jp/jma/kishou/info/coment.html |

Licence doubts:
- Open-Meteo's own licence page still describes ERA5 under the old Copernicus licence; the Copernicus switch to CC BY
  4.0 (2 Jul 2025) supersedes it. We read the bucket, never the free API (its terms are non-commercial).
- JMA asks that edited data say they were edited and by whom; the attribution above does that. Do not imply JMA
  endorses the app.
- IMS: NSIDC says the servers should not support operational or safety use. Do not present `ims_area` as an
  avalanche or travel product.
- Météo-France asks for the date of last update next to the credit.
- Spencers Creek (Snowy Hydro, all rights reserved) is not used: cite its 2026 peak (94.5 cm on 13 Aug) in text only.

## nh_snow_week

Grain: region (`nh`, `eurasia`, `north_america`) x season x week_of_season. Source: Rutgers weekly files
(`wkcov.nhland`, `wkcov.eurasia`, `wkcov.namgnld`; North America includes Greenland). The Rutgers files have no dates,
so each row is dated from the NOAA CDR netCDF, whose time stamp is the last day of the 7-day map week (the CDR's NH
land extent equals the Rutgers NH figure to the km2, which is how the rows are matched).

| Column | Unit | Meaning |
|---|---|---|
| region | | nh, eurasia or north_america (with Greenland) |
| season, week_of_season | | season of the map week's middle day; `dos // 7` of that day |
| week_start, week_end | date | the 7-day map week (Tuesday to Monday in recent years) |
| map_year, map_week | | Rutgers' own year and week number |
| extent_km2 | km2 | snow-covered land |
| normal_km2 | km2 | 1991-2020 median for that region and week_of_season |
| anomaly_km2 | km2 | extent minus normal |
| rank_low, rank_high | | rank among all seasons with that week (1 = least snow, or most snow) |
| n_seasons | | seasons with that week (61 for most autumn weeks) |

Caveats: weeks start in Oct 1966; 1968 to 1971 miss some weeks. A 53-week year can put two maps in one
week_of_season; the later map is kept (6 maps dropped). Snow on land only. Before June 1999 the maps were drawn by
hand from satellite images; since then they come from IMS.

## nh_snow_month (added)

Grain: region x year x month (Rutgers `moncov.*`). Columns: region, year, month, season, extent_km2, normal_km2
(1991-2020 median for that month), anomaly_km2, rank_low, rank_high, n_seasons. November 2026 in the NH: 32.19
million km2, 12th lowest of 61.

## cells

Grain: one ERA5-Land 0.1 degree cell holding at least one ski area (key `era5_cell` = `round(lat*10)_round(lon*10)`,
rounding half away from zero, as in `ski_areas.era5_cell`).

| Column | Unit | Meaning |
|---|---|---|
| era5_cell | | key |
| lat, lon | degrees | cell centre |
| hemisphere | | north or south |
| cell_elev_m | m | ERA5-Land model surface height (Open-Meteo `static/HSURF`) of the cell read. The model's ground, often far below the slopes: "model cell at about N m". |
| data_cell | | the cell actually read: equal to era5_cell, except for 38 coastal cells that ERA5-Land treats as sea, which read the nearest land cell (within 5 cells) |
| sf_lat, sf_lon | degrees | centre of the 0.25 degree ERA5 cell the snowfall comes from |
| n_areas, n_operating | | ski areas in the cell (all, operating) |
| ski_region | | most common ski_region of its areas |
| median_base_m, median_summit_m | m | of its areas |
| glacier_like | bool | the cell's snow never melts out (median of season minimum depth over 10 cm). ERA5-Land keeps a large fixed snow store on glacier cells; leave these out of anomalies and regional sums. |
| median_season_min_cm | cm | the median, over full seasons, of the season's lowest daily depth |
| data_through | date | last day with ERA5-Land depth |

## cell_daily

Files: `cell_daily/1950s.parquet` ... `cell_daily/2020s.parquet`, sorted by era5_cell and date.
Grain: era5_cell x day, 1 Jan 1950 to the last ERA5-Land day (about 5 days behind).

| Column | Unit | Meaning |
|---|---|---|
| era5_cell, date | | key (UTC day) |
| season, dos | | by the cell's hemisphere |
| depth_cm | cm | ERA5-Land snow depth, mean of the 24 hourly values |
| snowfall_cm | cm | ERA5 (0.25 degree) snowfall water equivalent summed over the UTC day, at 1 cm of snow per mm of water (10:1) |

Caveats: a 9 km cell has one elevation and smooths valley and peak; ERA5-Land overestimates depth in some mountain
regions. Use it for "against its own normal", ranks and trends, not as the depth on a piste. The bucket has no
ERA5-Land snowfall, so snowfall is the coarser ERA5 field; the 10:1 ratio is a convention (fresh powder is often
lighter, wet snow heavier), so powder days are approximate. Depth matched Open-Meteo's API exactly (2025 hourly at
Weissfluhjoch, 8,760 hours, largest difference 6e-8 m).

## cell_season, cell_climatology, cell_now, cell_weekly_odds

Same columns and rules as `station_season`, `station_climatology`, `station_now`, `station_weekly_odds` (below), from
the same shared code, with `station_id = 'era5:<era5_cell>'`, plus `era5_cell` and `source = 'era5_land'`. Measures:
depth (no SWE). `cell_now.as_of` is the last ERA5-Land day, so about 5 days behind today. `cell_weekly_odds.p_powder_day`
uses ERA5 snowfall. Glacier-like cells are included; filter with `cells.glacier_like`.

## ims_area

Grain: northern ski area x day, this season (from 1 Aug 2026). Source: NOAA IMS 4 km daily snow cover, sampled at the
4 km cell holding the area's label point (`ski_areas.lat, lon`).

| Column | Unit | Meaning |
|---|---|---|
| area_id, date | | key. `date` is the day analysed (the header's "data log" day; the file name carries the next day). |
| snow | bool | true: snow-covered land (code 4); false: land without snow (2); null: water, ice or outside (0, 1, 3) |
| code | | the raw IMS code |

Caveats: yes or no only, no depth. A 4 km cell mixes valley and peak; analysts map from satellite and station reports,
so small or forested mountain cells can lag. Not a safety product. About 100 areas sit in a water or ice cell and are
always null. Southern Hemisphere areas are not covered.

## ims_area_season

Grain: northern ski area x season, 2004-05 to now (the first, partial season 2003-04 is left out).

| Column | Unit | Meaning |
|---|---|---|
| area_id, season | | key |
| days_present | days | days with a snow or no-snow value from 1 Nov to 30 Apr |
| complete | bool | 90% of those days present, season finished |
| days_snow | days | days with snow, whole season |
| longest_run_days | days | longest run of snow-covered days (gaps of up to 5 days bridged) |
| snow_on | date | first day of the first run of 30+ snow-covered days |
| snow_off | date | first snow-free day after the longest run; null while the run goes on |

## region_year_clock

Grain: ski_region x dos. From ERA5-Land, over the operating ski areas in the region (each area counts once, through
its cell; glacier-like cells left out). The `other` region is split into `other (north)` and `other (south)`.

| Column | Unit | Meaning |
|---|---|---|
| ski_region, hemisphere, dos | | key; dos runs from 1 Aug (north) or 1 Feb (south) |
| calendar_date | date | that dos in the current season |
| median_depth_cm | cm | median over the region's areas of their cell's 1991-2020 median depth that day |
| share_areas_ge_30cm | 0-1 | share of the region's areas whose normal that day is 30 cm or more |
| season | | the current season for that hemisphere |
| this_season_depth_cm, this_season_share_ge_30cm | | the same for this season; null after the last ERA5-Land day |
| n_areas, n_cells | | areas and cells behind the numbers |

## snowline_decade

Grain: region x decade, with `region_type`:
- `stations`: Switzerland (MeteoSwiss plus SLF, co-located pairs kept once), Austria (GeoSphere), France
  (Météo-France, stations at 800 m or higher).
- `stations_fixed_panel`: the same, restricted to stations with 5+ complete seasons in every decade since the 1970s,
  so a change of station set cannot fake a climb.
- `era5_land`: each named ski region, from the ERA5-Land cells holding its ski areas (glacier-like cells left out).

| Column | Unit | Meaning |
|---|---|---|
| region, region_type, decade | | key (decade 1990 = seasons 1990-91 to 1999-2000) |
| elevation_m | m | where a typical season (the decade median per site) reaches 100 days with 30+ cm on the ground; null unless status is ok |
| elev_p10_m, elev_p90_m | m | 10th and 90th percentile of 200 bootstrap resamples of the sites |
| status | | ok, or why elevation_m is null: too_few_sites (under 12), no_site_reaches, all_sites_reach, too_few_each_side (under 5 sites reach 100 days, or under 5 do not), clean_split (no band where sites of both kinds mix, so the line only lies somewhere in the gap between highest_not_reaching_m and lowest_reaching_m), not_rising, outside_data (the line falls below the 5th or above the 95th percentile of the sites' elevations, or has under 5 sites on a side), unstable (under 70% of bootstrap resamples give a line inside the data, or their p10 to p90 spread is over 450 m) |
| method | | how it was fitted |
| n, n_reaching | | sites with 5+ complete seasons in the decade; those whose typical season reaches 100 days |
| n_site_seasons | | site-seasons behind it |
| min_elev_m, max_elev_m | m | elevation range of the sites |
| highest_not_reaching_m, lowest_reaching_m | m | the overlap band; when the first is below the second the sites split cleanly |

Method: per site and decade, the median of `days_depth_ge_30` over complete seasons (5 or more); then a logistic fit,
across the region's sites, of "the typical season reaches 100 days" against elevation; `elevation_m` is where that
chance is one half. It is reported only when the line sits inside the data (rules in `status`), never extrapolated
to the edge of a region's elevation range. Sites differ in exposure and local climate, so this is a regional
summary, not a line on any one mountain. For ERA5-Land, the elevation is the model cell's elevation, so the line is
in "model metres": compare decades within a region, not regions with each other. 86 of 176 rows are ok. The solid
series are Switzerland (1,163 m in the 1960s to 1,719 m in the 2020s; the same-stations panel 1,249 m to 1,724 m
from the 1970s), the Eastern and Western Alps, Pyrenees, Scandinavia, BC and Alberta, Quebec and Honshu (ERA5-Land).
Austria's stations stop splitting usefully after the 1990s (nearly every station at 900 m or higher reaches 100
days, or the split is clean). Hokkaido and the Rockies have one ok decade each (the 2020s); read them as weak.

## stations (stations/global.parquet)

Same columns as `stations/na.parquet`: source, station_id (`<source>:<id>`), name, lat, lon, elev_m, country,
network, first_date, last_date (first and last day with depth or snowfall), is_hero, credit (key into Credits).

| Source | Stations | What |
|---|---|---|
| meteoswiss | all manual-network stations with snow depth | depth at 06 UTC, new snow, precipitation |
| slf | all SLF study plots | depth (HS) and new snow (HN_1D) at about 06 UTC |
| meteofrance | 20 mountain departments, stations at 800 m or higher with snow data | depth at 06 h (NEIGETOT06), fresh snow (HNEIGEF); quality code 2 (doubtful) dropped |
| geosphere | active combined stations at 900 m or higher | depth by hand, else by gauge, at 06 UTC; new snow by hand; precipitation. -1 (no snow) becomes 0 |
| snowgrid | one point per operating Austrian ski area | SNOWGRID-CL 1 km model snow depth and SWE at the area's label point; elev_m is null |
| dwd | Zugspitze | depth, precipitation, max and min temperature; no depth after 1 Feb 2026 (manual measurement ended) |
| jma | 11 ski-town stations (Kutchan for Niseko, Kimobetsu for Rusutsu, Furano, Asahikawa, Sapporo, Sukayu for Hakkoda, Hakuba, Nozawa Onsen, Sugadaira, Sekiyama for Myoko, Yuzawa) | deepest snow of the day and daily snowfall, Oct to May only |

Heroes (`is_hero`): SLF Weissfluhjoch (from 1936), MeteoSwiss Säntis, Davos, Arosa, GeoSphere Sonnblick, DWD
Zugspitze, Météo-France Avoriaz and Col de Porte (a spliced series: the observatory 1960-2023, then the Nivôse station
at the same site; the observatory value wins where both exist), JMA Kutchan and Hakuba.

Caveats: JMA depth is the deepest of the day, the others a morning reading. JMA history is fetched for October to
May only, so summer is null. Météo-France and Swiss duplicates of the same site exist under different ids (MeteoSwiss
and SLF share some plots).

## station_daily/<source>.parquet

meteoswiss, slf, meteofrance, geosphere, snowgrid, dwd, jma. Columns as the contract: station_id, date, season, dos,
swe_mm, depth_cm, snowfall_cm, precip_mm, tmax_c, tmin_c (null when not measured).

## station_season, station_climatology, station_now, station_weekly_odds, records (<table>/global.parquet)

Same columns as the na builder's `<table>/na.parquet`, from `pipeline/shared/seasons.py` (read its header for every
threshold): snow cover is depth 2.5 cm or more; `snow_on` is the first day of the first run of 30+ days of cover
(gaps up to 5 days bridged); `melt_out` the first measured bare day after the season's peak; a powder day is 15 cm
or more of new snow; a skiable base is 75 cm. `station_now.analogs` lists the 5 complete past seasons closest by
RMSE from 1 Oct (1 Apr in the south) to today, with their peak and melt-out. `station_now` is empty for a station
with nothing in the last 14 days (Zugspitze). `records` keeps the top 3 distinct storms per station and type
(snowfall_24h, snowfall_3day, depth), with the na builder's QC: a snowfall counts only with a same-day rise in
measured depth, a depth only if it is not a spike against the 3 days either side. Stations without depth (none
here) get no snowfall records.

## Row counts (build of 2026-12-04 UTC)

| Table | Rows | Range |
|---|---|---|
| nh_snow_week | 9,300 | Oct 1966 to the map week ending 30 Nov 2026 |
| nh_snow_month | 2,136 | Nov 1966 to Nov 2026 |
| cells | 4,555 | 20 glacier-like, 38 read from a neighbouring land cell |
| cell_daily (8 files, 125 MB) | 127,954,505 | 1 Jan 1950 to 28 Nov 2026 |
| cell_season / cell_climatology / cell_now / cell_weekly_odds | 355,290 / 1,662,575 / 4,555 / 241,415 | |
| ims_area | 720,316 | 5,809 northern areas, 1 Aug to 2 Dec 2026 |
| ims_area_season | 133,607 | seasons 2004-05 to 2026-27 |
| region_year_clock | 6,205 | 17 regions x 365 days |
| snowline_decade | 176 | 86 ok |
| stations/global | 1,305 | meteoswiss 262, slf 135, meteofrance 532, geosphere 51, snowgrid 313, dwd 1, jma 11 |
| station_season / climatology / now / weekly_odds / records (global) | 58,860 / 524,140 / 832 / 58,565 / 9,030 | |

## Data runs through

Rutgers weekly 30 Nov 2026 (monthly Nov 2026); ERA5-Land depth and ERA5 snowfall 28 Nov 2026; IMS 2 Dec 2026;
MeteoSwiss 3 Dec; SLF 30 Nov; Météo-France 1 Dec; GeoSphere stations 4 Dec (06 UTC reading); SNOWGRID 2 Dec;
JMA 2 Dec; DWD Zugspitze 1 Feb 2026 (snow depth stopped). ERA5-Land in the Open-Meteo bucket runs about 5 to 6 days
behind; at the build the bucket's own end time was 29 Nov 00 UTC. cell_* tables move forward only when
`era5_fetch.py` (re-reads the last 3 chunks) and `era5_derive.py` are rerun.
