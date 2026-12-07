-- needs: area_driver area_card station_card station_fan station_climatology station_season cell_climatology cells
-- What the daily refresh (pipeline/daily) reads back besides the app's own tables. Built after the gate's overlay
-- (tooling/refresh.sh), so the relative-only areas are the gated ones.
-- daily_stations: every station whose today the daily refresh computes: the stations a page can open (station_card)
-- and every station elev_now can show (within 50 km of an operating area in a named region, with a height). measure
-- is the series' main measure over its whole record (swe where it ever measured snow water, else depth), the measure
-- station_now reports.
CREATE TEMP TABLE sm AS SELECT * FROM 'data-local/work/app/station_main.parquet';
CREATE TEMP TABLE prim AS
SELECT station_id, CASE any_value(cover_measure) WHEN 'swe_mm' THEN 'swe' WHEN 'depth_cm' THEN 'depth' END AS measure
FROM read_parquet('data-local/tables/station_season/*.parquet', union_by_name=true) GROUP BY 1;
COPY (
  SELECT s.station_id, s.source, s.name, s.lat, s.lon, s.elev_m, r.ski_region, p.measure,
    s.station_id IN (SELECT station_id FROM 'data-local/tables/station_card.parquet') AS on_card,
    r.station_id IS NOT NULL AND s.elev_m IS NOT NULL AS in_elev
  FROM sm s LEFT JOIN 'data-local/work/app/station_region.parquet' r USING (station_id) LEFT JOIN prim p USING (station_id)
  WHERE s.station_id IN (SELECT station_id FROM 'data-local/tables/station_card.parquet')
     OR (r.station_id IS NOT NULL AND s.elev_m IS NOT NULL)
  ORDER BY 1
) TO 'data-local/tables/daily_stations.parquet' (FORMAT parquet);
-- daily_normals: the normals (1991-2020 percentiles, record low and high, seasons) the daily refresh needs that no app
-- table carries: each daily_stations station's main measure where station_fan lacks it, and the ERA5-Land cell of
-- every relative-only area (area_climatology leaves those out: they show no depths). hemisphere names the calendar
-- of dos (N from 1 Aug, S from 1 Feb).
COPY (
  SELECT c.station_id, c.measure, c.dos::INT AS dos, c.p10, c.p25, c.p50, c.p75, c.p90, c.min, c.max, c.n_seasons, 'N' AS hemisphere
  FROM read_parquet('data-local/tables/station_climatology/*.parquet', union_by_name=true) c
  JOIN 'data-local/tables/daily_stations.parquet' d ON d.station_id = c.station_id AND d.measure = c.measure
  ANTI JOIN (SELECT DISTINCT station_id, measure FROM 'data-local/tables/station_fan.parquet') f
    ON f.station_id = c.station_id AND f.measure = c.measure
  UNION ALL
  SELECT c.station_id, c.measure, c.dos::INT, c.p10, c.p25, c.p50, c.p75, c.p90, c.min, c.max, c.n_seasons,
    CASE WHEN x.hemisphere = 'south' THEN 'S' ELSE 'N' END
  FROM 'data-local/tables/cell_climatology.parquet' c JOIN 'data-local/tables/cells.parquet' x USING (era5_cell)
  WHERE c.measure = 'depth'
    AND c.station_id IN (SELECT DISTINCT station_id FROM 'data-local/tables/area_driver.parquet' WHERE snow_source = 'relative_only')
  ORDER BY 1, 3
) TO 'data-local/tables/daily_normals.parquet' (FORMAT parquet, ROW_GROUP_SIZE 50000);
