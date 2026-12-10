-- needs: area_card area_driver area_now area_season area_climatology area_station station_season melt_trends nsaa_season
-- us_area_facts: one row per US ski area, operating and lost, for the US resorts page (filtered in the browser).
-- Unknown is null, never 0. us_region: the ski region, with "other" split into Southeast US, Alaska and Other US.
-- nsaa_region: NSAA's five reporting regions by state (Pacific South and North folded into Pacific West).
CREATE TEMP TABLE nsaa_states AS SELECT * FROM (VALUES
  ('Northeast', ['CT','ME','MA','NH','NY','RI','VT']),
  ('Southeast', ['AL','GA','KY','MD','NC','NJ','PA','TN','VA','WV']),
  ('Midwest', ['IA','IL','IN','MI','MN','MO','ND','NE','OH','SD','WI']),
  ('Rocky Mountain', ['AZ','CO','ID','MT','NM','UT','WY']),
  ('Pacific West', ['CA','NV','OR','WA','AK'])) t(nsaa_region, states);
CREATE TEMP TABLE us AS
SELECT a.*, replace(a.admin_code, 'US-', '') AS state_code
FROM 'data-local/tables/area_card.parquet' a WHERE a.country = 'US';
CREATE TEMP TABLE drv AS SELECT * FROM 'data-local/tables/area_driver.parquet' WHERE area_id IN (SELECT area_id FROM us);
-- normals over complete 1991-2020 seasons of the area's own series
CREATE TEMP TABLE norm AS
SELECT area_id, median(on_dos) AS snow_on_dos, median(off_dos) AS melt_out_dos, median(peak) AS peak_median,
  count(*) AS n_norm_seasons, median(base_days) AS season_days_30cm, count(base_days) AS season_days_n
FROM 'data-local/tables/area_season.parquet' WHERE season BETWEEN 1991 AND 2020 AND complete
GROUP BY 1 HAVING count(*) >= 10;
-- season length (season_days_30cm): the median over complete 1991-2020 seasons of each season's days with a skiable
-- base (30 cm of depth, or 100 mm of snow water at pillows and the UA cell), with n seasons
-- powder days from a station only: the first-ranked area station with 10 or more complete snowfall seasons
CREATE TEMP TABLE pow AS
WITH st AS (
  SELECT station_id, median(powder_days) AS powder_days, count(*) AS n
  FROM read_parquet('data-local/tables/station_season/*.parquet', union_by_name=true)
  WHERE complete_snowfall AND season BETWEEN 1991 AND 2020 GROUP BY 1 HAVING count(*) >= 10
)
SELECT p.area_id, arg_min(st.powder_days, p.rank) AS powder_days, arg_min(st.n, p.rank) AS powder_seasons
FROM 'data-local/tables/area_station.parquet' p JOIN st USING (station_id) GROUP BY 1;
COPY (
  SELECT u.area_id, u.name, u.status, u.is_lost, u.state_code AS state, u.admin_region AS state_name,
    CASE WHEN u.ski_region <> 'other' THEN u.ski_region WHEN u.state_code = 'AK' THEN 'Alaska'
      WHEN list_contains(['AL','GA','KY','MD','NC','TN','VA','WV'], u.state_code) THEN 'Southeast US' ELSE 'Other US' END AS us_region,
    n.nsaa_region, u.lat, u.lon,
    u.base_m, u.summit_m, u.vertical_m, u.elevation_source, nullif(u.run_km, 0) AS run_km, u.n_runs,
    u.km_novice, u.km_easy, u.km_intermediate, u.km_advanced, u.km_expert, u.km_freeride, u.km_extreme, u.km_unrated,
    CASE WHEN u.run_km > 0 THEN (coalesce(u.km_advanced, 0) + coalesce(u.km_expert, 0) + coalesce(u.km_freeride, 0) + coalesce(u.km_extreme, 0)) / u.run_km END AS steep_share,
    nullif(u.n_lifts, 0) AS n_lifts, u.lifts_chair, u.lifts_gondola, u.lifts_cable_car, u.lifts_surface, u.lifts_carpet, u.lifts_train,
    u.lit_km, CASE WHEN u.aspect_km > 0 THEN u.share_n + u.share_ne + u.share_nw END AS north_share,
    CASE d.snow_source WHEN 'ua_swe' THEN 'ua' ELSE d.snow_source END AS snow_source, d.station_name, d.measure,
    nm.snow_on_dos, nm.melt_out_dos, nm.peak_median, nm.n_norm_seasons,
    CASE WHEN nm.season_days_n >= 10 THEN nm.season_days_30cm END AS season_days_30cm, nm.season_days_n, d.below_lifts,
    pw.powder_days, pw.powder_seasons,
    CASE WHEN coalesce(an.n_seasons, 0) >= 10 THEN an.percentile END AS percentile_now, an.as_of AS now_as_of,
    CASE WHEN d.snow_source = 'station' AND mt.n_seasons >= 30 THEN mt.melt_trend END AS melt_trend,
    CASE WHEN d.snow_source = 'station' AND mt.n_seasons >= 30 THEN mt.n_seasons END AS trend_seasons
  FROM us u
  LEFT JOIN nsaa_states n ON list_contains(n.states, u.state_code)
  LEFT JOIN drv d ON d.area_id = u.area_id AND NOT u.is_lost
  LEFT JOIN norm nm ON nm.area_id = u.area_id AND NOT u.is_lost
  LEFT JOIN pow pw ON pw.area_id = u.area_id AND NOT u.is_lost
  LEFT JOIN 'data-local/tables/area_now.parquet' an ON an.area_id = u.area_id AND NOT u.is_lost
  LEFT JOIN 'data-local/tables/melt_trends.parquet' mt ON mt.station_id = d.station_id
) TO 'data-local/tables/us_area_facts.parquet' (FORMAT parquet);
-- us_region_season: per NSAA region and season, skier visits beside a snow index: the median over the region's
-- operating areas of that season's peak as a percent of the area's own 1991-2020 median peak
COPY (
  WITH idx AS (
    SELECT f.nsaa_region, s.season, median(100 * s.peak / f.peak_median) AS snow_index, count(*) AS n_areas
    FROM 'data-local/tables/area_season.parquet' s JOIN 'data-local/tables/us_area_facts.parquet' f USING (area_id)
    WHERE s.complete AND f.peak_median > 0 AND NOT f.is_lost GROUP BY ALL HAVING count(*) >= 5
  )
  SELECT coalesce(v.region, i.nsaa_region) AS nsaa_region, coalesce(v.season, i.season) AS season, v.visits, i.snow_index, i.n_areas
  FROM (SELECT region, season, visits FROM 'data-local/tables/nsaa_season.parquet' WHERE region_level = 'region') v
  FULL JOIN idx i ON i.nsaa_region = v.region AND i.season = v.season
  WHERE coalesce(v.season, i.season) >= 1978
  ORDER BY 1, 2
) TO 'data-local/tables/us_region_season.parquet' (FORMAT parquet);
