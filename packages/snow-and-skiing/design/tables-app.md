# Join and page tables (builder: app)

Built by `pipeline/app/build.sh` (DuckDB SQL in `pipeline/app/*.sql`; each file names the tables it needs on its
first line and is skipped until they land). Station tables are read by glob (`stations/*.parquet` and so on), so the
global builder's files join in on the next build. Units as the contract: cm depth, mm snow water.

## Ski areas

- `area_card`: `ski_areas` plus `name` (the first part of OpenSkiMap's name in Latin script), `full_name`,
  `km_unrated` (= km_unknown), `share_n` ... `share_nw` (= aspect_n ...), `part_of_name`, `wikipedia_en`,
  `opened_year`.
- `notable_runs`: runs with a profile or named by an area as its longest, steepest or biggest descent. Grain run x
  area; `role` (biggest descent; longest; steepest, joined by ;), `is_primary` (one row per run for hall of fame).
- `area_profiles`: `run_profiles` sorted by run.
- `region_alive_lost`: per ski region, operating and lost areas, median base and summit of each, n with a base.

## Which snow belongs to an area

- `area_station`: area_id, station_id, distance_km, delta_elev_m (station minus base), band (base, mid, summit, or
  area for a SNOWGRID point), tier, rank 1-3. Candidates: within 30 km (50 km under 300 m of vertical or in the US
  Midwest) and inside base-300 m to summit+300 m; SNOWGRID points within 3 km. Tier, so a valley station below the
  lifts never wins: 1 a snow pillow (SNOTEL, BC) or any station in the mid or summit band; 2 a base-band station at
  least 100 m above the base; 3 a SNOWGRID point on the area; 4 any other station (below the base or less than
  100 m above it). Rank: tier, then reporting now with
  a 1991-2020 normal, then with a normal, then distance plus height difference from mid-mountain (50 m = 1 km).
- `area_driver`: the one series each area's snow pages draw, in this order: the best-ranked tier 1-3 station with
  10 or more complete 1991-2020 seasons for its main measure (snow_source station); else, in the US, the UA 4 km
  cell at mid, else base (ua_swe); else the area's ERA5-Land cell, unless glacier-like (era5); else a tier 4
  station with a normal (station, below_lifts = true; the page says "measured below the lifts"). Columns:
  station_id, station_name, station_source, station_elev_m, distance_km, measure (swe or depth), ua_point,
  below_lifts.
- Since round F (gate v3, design/mountain-model.md) `tooling/refresh.sh` lays the gated `area_driver` (and the other
  area_* tables) from pipeline/mountain over this one in its staging copy by default, right after the mountain step,
  then rebuilds the app tables that read them: pipeline/app/global.sql (year_clock), us.sql (us_area_facts,
  us_region_season), credits and daily.sql. Its write step refuses while any area_* table holds `era5`. snow_source takes five
  values: `station` (below_lifts true where the gate sends an area to a tier 4 station, checked_note "measured below
  the lifts"; station_source `snowgrid` marks GeoSphere's model points, which the app treats as a model), `ua_swe`,
  `mountain_model` (station_id `mtn:<area_id>`, station_elev_m = model_height_m, the area's mid height),
  `era5_checked` (the raw cell's own snow, where it checked better: Quebec and Eastern Canada) and `relative_only`
  (the raw cell, read only against its own normal; checked_note "no station nearby to check it" where unchecked).
  New columns: model_height_m, cell_elev_m, climate_class, gate_region, gate_basis (region, region_failed,
  unchecked), checked_note, check_stations (the region's held-out stations within 200 km of the area).
- `mountain_gate` (data-local/work/mountain/gate_regions.parquet, laid over with the area tables): one row per gate
  region: n held-out check stations, n_depth, checked, model_ok, raw_ok, choice (model, raw or null), p_base_model,
  p_base_raw (0-1), peak_bias_model, peak_bias_raw (cm), rank_model, rank_raw, areas_model, areas_checked_raw; and on
  every row the rule (rule_version, min_held_out_stations, max_abs_median_peak_bias_cm, max_p_base_error,
  rank_tolerance, max_station_distance_km, min_nearby_stations), the scores over all stations (all_n,
  all_p_base_model, all_p_base_raw), the model's tuned parameters (lapse_c_per_km, tsnow_c, pgrad_per_km, pcap,
  pmult, ddf_max, ddf_winter_share, rho_max, settle_per_day), era5_end and gap_end. The About page reads it; the daily
  refresh runs the model with these parameters.
- `year_clock` (global.sql, after the overlay): per hemisphere and calendar day, the share of operating areas whose
  own gated normal is 30 cm or more (100 mm of snow water), and this season's share; relative-only areas are left
  out, so a hemisphere with no checked area (the south, today) has no rows.
- Work file `data-local/work/app/station_main.parquet`: each station's main measure (station_now's, else the one
  with the longest normal, SWE first) and n_norm.

## Area snow pages (from the driver)

- `area_now`: area_id, snow_source, station fields, measure, unit, as_of, dos, value, swe_mm, depth_cm, median,
  pct_of_median, percentile, n_seasons, last_season_value, model_height_m, checked_note, provisional. Stations:
  station_now within the last 14 days. UA: the latest day, against medians computed here over 1991-2020 (pct null
  under 2.5 mm). Every area keeps its own as_of. mountain_model: the model's own series and normal, provisional true
  when the day came from the ECMWF IFS gap fill. relative_only: percentile, pct_of_median and n_seasons from the raw
  cell, value, depth, median and last season null.
- `area_climatology`: area_id, measure, dos, p10-p90, n_seasons, min, min_season, max, max_season.
- `area_curve`: area_id, season (2025, 2026), dos, value, provisional (gap-filled days of the mountain model).
  relative_only areas have no rows here, in area_climatology or in area_season; their area_analogs keep season and
  rank only, and their area_weekly_odds p_base is null (the powder columns are unchanged).
- `area_season`: area_id, season, complete, on_dos, off_dos, peak, peak_date, total_snowfall_cm, powder_days,
  base_days (days with 30 cm of depth, or 100 mm of snow water for pillow and UA series)
  (complete seasons; UA: snow-on is the first run of 30+ days at 5 mm or more, melt-out the first day after the
  peak under 5 mm).
- `area_analogs`: area_id, rank 1-5, season, rmse, peak, peak_date, melt_out (stations: station_now.analogs; UA:
  RMSE from 1 Oct to the latest day, computed here).
- `area_weekly_odds`: area_id, week_of_season, p_base, n_seasons, base_measure; p_powder, n_seasons_powder,
  powder_source (station: the first-ranked area station with 10+ snowfall seasons; nohrsc: share of 2008-2025
  seasons with a day of 15-75 cm at the area's UA point), powder_station.

## This season, records, trends

- `station_card`, `station_fan`, `station_curve`: for every snow pillow reporting now, every hero and every area
  station: meta and today's value; the climatology for its main measure; daily values for seasons 2025-2026.
  `hero_order` follows the brief's list. `ski_region` from the nearest operating area within 50 km.
- `elev_now`: stations reporting depth in the last 8 days with a ski region.
- `ims_now` (ims.sql): per northern area, snow or not on IMS's latest day, days with snow and days seen since 1 Oct,
  the first day with snow.
- `slow_start`: copy of `region_early_vs_april`.
- `storms_of_record`: kind (24h, 3day, depth), place 1-12, each station's rank-1 record with name, source, height.
- `hero_daily`: depth every day at northern hero stations (this day in history).
- `white_christmas`: the station nearest each operating area with 20+ run km: NOAA normals (US, within 15 km, 25+
  years) or counted from daily depth on 25 Dec 1991-2020 at an area station (25+ years).
- `melt_trends`: stations with 30+ complete seasons since 1960: least-squares melt-out and snow-on trend, days per
  decade.
- `region_january`: median 15 Jan depth normal at mid and summit area stations by region (3+ stations).
- `region_density`: median new-snow density by region, kg/m3, from Nov-Mar days with 5+ cm of new snow, a high of
  2 C or less and precipitation; stations need 100 such days and must not log precipitation as snowfall/10.
- `april1_century`: per year, the median course's 1 April SWE as a percent of its own 1991-2020 median (courses
  with 25+ normal years, a median of 50 mm or more and 60+ years), p25, p75, share under half, n (years with 20+).
- `april1_pairs`: 2026 against 1977, 1981, 2015 and 2025 over courses surveyed in both years.
- `credits`: from `pipeline/app/credits.csv` (filled from the builders' credits) with the date each source's table
  runs through.

## The daily refresh's read-back (daily.sql, after the overlay)

- `daily_stations`: every station whose today the daily refresh computes (station_card's, and every station elev_now
  can show): station_id, source, name, lat, lon, elev_m, ski_region, measure (the series' main measure over its whole
  record), on_card, in_elev.
- `daily_normals`: the normals the daily refresh needs that no app table carries: station_id, measure, dos, p10-p90,
  min, max, n_seasons, hemisphere (the calendar of dos), for each daily_stations station's main measure missing from
  station_fan, and for the ERA5-Land cell of every relative-only area.

## The daily tables

pipeline/daily (run.py) rebuilds this winter's rows of these tables each day, from this season's readings and the
published tables read back through the package's daily_* named queries, compares them with the newest stored version
of each key (daily_stored_*) and appends only the rows that are new or changed, and a row with removed true for a key
that left the table, each stamped with the run's built_at and carrying every column. A stored table is keyed by its
key plus built_at, and the pages read the newest version of each key that is not removed (tables.malloy's <name>_t).
Keys: area_now (area_id), area_curve
(area_id, season, dos), station_curve (station_id, season, dos), station_card (station_id), elev_now (station_id),
hero_daily (station_id, year, dos), ims_now (area_id), year_clock (hemisphere, doy), us_area_facts (area_id),
nh_snow_week (region, season, week_of_season), nh_snow_month (region, year, month), credits (key). A run never
changes a stored row; a person's full refresh replaces each table with one version per key. area_season, us_region_season and area_analogs change only with a person's full refresh.

## US resorts page

- `us_area_facts`: one row per US area, operating and lost (null when unknown). Identity (state, us_region,
  nsaa_region by state, status), terrain from area_card (steep_share = advanced, expert, freeride and extreme over
  run km; north_share = N + NE + NW aspect shares), snow normals from area_season over complete 1991-2020 seasons
  (median snow_on_dos, melt_out_dos, peak; season_days_30cm = median of base_days with season_days_n, 10 or more
  seasons), powder_days (median over 10+ complete snowfall seasons at the first-ranked area station that measures
  new snow; stations only), percentile_now (10+ seasons), melt_trend (driver station with 30+ complete seasons),
  snow_source (station, ua, mountain_model, era5_checked, relative_only), below_lifts.
- `us_region_season`: NSAA region x season: visits, snow_index (median area's season peak as a percent of its
  own 1991-2020 median peak), n_areas.
