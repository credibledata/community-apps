-- needs: area_card area_station station_now station_climatology station_daily region_early_vs_april
-- This season's page tables: the snowpack map, each shown station's fan and curve, the hero list, stations by
-- ski region, and the slow-start correlations.
CREATE TEMP TABLE sm AS SELECT * FROM 'data-local/work/app/station_main.parquet';
CREATE TEMP TABLE now_all AS SELECT * FROM read_parquet('data-local/tables/station_now/*.parquet', union_by_name=true);
-- station_region: each station's ski region, from the nearest operating ski area within 50 km in a named region
COPY (
  SELECT s.station_id, arg_min(a.ski_region, 2 * 6371 * asin(sqrt(pow(sin(radians(s.lat - a.lat) / 2), 2) + cos(radians(a.lat)) * cos(radians(s.lat)) * pow(sin(radians(s.lon - a.lon) / 2), 2)))) AS ski_region
  FROM sm s JOIN 'data-local/tables/area_card.parquet' a
    ON abs(s.lat - a.lat) < 0.5 AND abs(s.lon - a.lon) < 0.7 AND NOT a.is_lost AND a.ski_region NOT LIKE 'other%'
  WHERE 2 * 6371 * asin(sqrt(pow(sin(radians(s.lat - a.lat) / 2), 2) + cos(radians(a.lat)) * cos(radians(s.lat)) * pow(sin(radians(s.lon - a.lon) / 2), 2))) <= 50
  GROUP BY 1
) TO 'data-local/work/app/station_region.parquet' (FORMAT parquet);
-- the hero order: the long-record stars the page draws, in the brief's order
CREATE TEMP TABLE hero_order AS SELECT * FROM (VALUES ('Weissfluhjoch', 1), ('Säntis', 2), ('Sonnblick', 3), ('Kutchan', 4), ('Hakuba', 5),
  ('Col De Porte', 6), ('Alta', 7), ('Tahoe City', 8), ('Mt Washington', 9), ('Whistler Roundhouse', 10), ('Zugspitze', 11), ('Rainier Paradise Rs', 12)) t(name, ord);
-- the stations a page can open: every snow pillow reporting now, every hero, every station an area lists
CREATE TEMP TABLE shown AS
SELECT DISTINCT station_id FROM (
  SELECT station_id FROM sm WHERE has_now AND source IN ('snotel', 'bc_pillow')
  UNION ALL SELECT station_id FROM sm WHERE is_hero
  UNION ALL SELECT station_id FROM 'data-local/tables/area_station.parquet'
);
COPY (
  SELECT c.station_id, c.measure, c.dos::INT AS dos, c.p10, c.p25, c.p50, c.p75, c.p90, c.n_seasons, c.min, c.min_season, c.max, c.max_season
  FROM read_parquet('data-local/tables/station_climatology/*.parquet', union_by_name=true) c
  JOIN sm USING (station_id) JOIN shown USING (station_id)
  WHERE c.measure = sm.measure
  ORDER BY 1, 3
) TO 'data-local/tables/station_fan.parquet' (FORMAT parquet, ROW_GROUP_SIZE 50000);
COPY (
  SELECT d.station_id, d.season::INT AS season, d.dos::INT AS dos, CASE sm.measure WHEN 'swe' THEN d.swe_mm ELSE d.depth_cm END::DOUBLE AS value
  FROM read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true) d
  JOIN sm USING (station_id) JOIN shown USING (station_id)
  WHERE d.season >= year(current_date) - (month(current_date) < 8)::INT - 1 AND CASE sm.measure WHEN 'swe' THEN d.swe_mm ELSE d.depth_cm END IS NOT NULL
  -- one row per dos: a leap year's 29 Feb shares 28 Feb's dos and stays only when 28 Feb has no value (seasons.one_per_dos)
  QUALIFY row_number() OVER (PARTITION BY d.station_id, d.season, d.dos ORDER BY month(d.date) = 2 AND day(d.date) = 29) = 1
  ORDER BY 1, 2, 3
) TO 'data-local/tables/station_curve.parquet' (FORMAT parquet, ROW_GROUP_SIZE 50000);
-- station_card: what a page says about a station (name, height, network, its measure, today's value against normal)
COPY (
  SELECT sm.station_id, sm.source, sm.name, sm.lat, sm.lon, sm.elev_m, sm.country, sm.is_hero, sm.hemisphere, sm.measure,
    sm.first_date, sm.n_norm, r.ski_region, h.ord AS hero_order,
    n.as_of, n.swe_mm::DOUBLE AS swe_mm, n.depth_cm, n.pct_of_median, n.percentile, n.median, n.measure AS now_measure
  FROM sm JOIN shown USING (station_id)
  LEFT JOIN now_all n ON n.station_id = sm.station_id AND n.as_of >= (current_date - 15)
  LEFT JOIN 'data-local/work/app/station_region.parquet' r ON r.station_id = sm.station_id
  LEFT JOIN hero_order h ON (h.name = sm.name OR starts_with(sm.name, h.name || ' (')) AND sm.is_hero
) TO 'data-local/tables/station_card.parquet' (FORMAT parquet);
-- elev_now: every station reporting snow depth now, with its ski region, for "How high do you need to go?"
COPY (
  SELECT n.station_id, s.name, s.source, s.elev_m, s.lat, s.lon, r.ski_region, n.as_of, n.depth_cm, n.swe_mm::DOUBLE AS swe_mm,
    n.pct_of_median, n.percentile, n.median, n.n_seasons, n.measure
  FROM now_all n JOIN sm s USING (station_id) JOIN 'data-local/work/app/station_region.parquet' r USING (station_id)
  WHERE n.as_of >= (current_date - 8) AND n.depth_cm IS NOT NULL AND s.elev_m IS NOT NULL
) TO 'data-local/tables/elev_now.parquet' (FORMAT parquet);
COPY (SELECT * FROM 'data-local/tables/region_early_vs_april.parquet') TO 'data-local/tables/slow_start.parquet' (FORMAT parquet);
