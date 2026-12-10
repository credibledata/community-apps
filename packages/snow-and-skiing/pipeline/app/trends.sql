-- needs: station_season station_climatology station_daily area_station
CREATE TEMP TABLE sm AS SELECT * FROM 'data-local/work/app/station_main.parquet';
-- melt_trends: at stations with 30 or more complete seasons since 1960 that have both dates, the least-squares
-- trend in melt-out and snow-on, days per decade (negative = earlier)
COPY (
  SELECT s.station_id, m.name, m.source, m.lat, m.lon, m.elev_m, m.country, r.ski_region,
    count(*) AS n_seasons, min(s.season) AS first_season, max(s.season) AS last_season,
    10 * regr_slope(s.melt_out_dos, s.season) AS melt_trend, 10 * regr_slope(s.snow_on_dos, s.season) AS on_trend,
    avg(s.melt_out_dos) AS melt_mean_dos
  FROM read_parquet('data-local/tables/station_season/*.parquet', union_by_name=true) s JOIN sm m USING (station_id)
  LEFT JOIN 'data-local/work/app/station_region.parquet' r USING (station_id)
  WHERE s.complete AND s.season >= 1960 AND s.melt_out_dos IS NOT NULL AND s.snow_on_dos IS NOT NULL
  GROUP BY ALL HAVING count(*) >= 30
) TO 'data-local/tables/melt_trends.parquet' (FORMAT parquet);
-- region_january: typical snow depth on 15 January (the 1991-2020 median) by ski region, one number per ski area:
-- the depth normal at the area's best-ranked station at mid-mountain or higher (area_station); the region figure is
-- the median over its areas. Regions with fewer than 5 such areas are left out.
COPY (
  WITH per_area AS (
    SELECT p.area_id, arg_min(c.p50, p.rank) AS jan_cm
    FROM 'data-local/tables/area_station.parquet' p
    JOIN read_parquet('data-local/tables/station_climatology/*.parquet', union_by_name=true) c USING (station_id)
    WHERE p.band IN ('mid', 'summit') AND c.measure = 'depth' AND c.dos = 167 AND c.n_seasons >= 10
    GROUP BY 1
  )
  SELECT a.ski_region, median(jan_cm) AS jan_depth_cm, count(*) AS n_areas
  FROM per_area JOIN 'data-local/tables/area_card.parquet' a USING (area_id)
  WHERE a.ski_region NOT LIKE 'other%' GROUP BY 1 HAVING count(*) >= 5 ORDER BY 2 DESC
) TO 'data-local/tables/region_january.parquet' (FORMAT parquet);
-- region_density: how much water fresh snow holds, by ski region, one number per ski area: at the area's
-- best-ranked station (area_station) that measures both new snow and precipitation, over November to March days
-- with 5 cm or more of new snow, a high at or below 2 C and some precipitation, density = 100 x precipitation (mm) /
-- snowfall (cm), kg per cubic metre. Stations need 100 such days and must not log precipitation as a tenth of
-- snowfall. The region figure is the median over its areas; regions need 5 areas.
COPY (
  WITH st AS (
    SELECT d.station_id, 100 * sum(d.precip_mm) / sum(d.snowfall_cm) AS density, count(*) AS n_days
    FROM read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true) d
    JOIN (SELECT DISTINCT station_id FROM 'data-local/tables/area_station.parquet') USING (station_id)
    WHERE d.snowfall_cm >= 5 AND d.precip_mm > 0 AND d.tmax_c <= 2 AND month(d.date) IN (11, 12, 1, 2, 3)
    GROUP BY 1 HAVING count(*) >= 100
       AND avg((abs(10 * d.precip_mm - d.snowfall_cm * 10) < 0.6)::INT) < 0.5
  ), per_area AS (
    SELECT p.area_id, arg_min(st.density, p.rank) AS density, arg_min(st.n_days, p.rank) AS n_days
    FROM 'data-local/tables/area_station.parquet' p JOIN st USING (station_id) GROUP BY 1
  )
  SELECT a.ski_region, median(density) AS density, count(*) AS n_areas, sum(n_days) AS n_days
  FROM per_area JOIN 'data-local/tables/area_card.parquet' a USING (area_id)
  WHERE a.ski_region NOT LIKE 'other%' GROUP BY 1 HAVING count(*) >= 5 ORDER BY 2
) TO 'data-local/tables/region_density.parquet' (FORMAT parquet);
