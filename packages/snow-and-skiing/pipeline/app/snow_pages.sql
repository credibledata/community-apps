-- needs: area_driver area_station station_now station_climatology station_season station_weekly_odds station_daily ua_swe_area_daily ua_swe_area_points nohrsc_area_daily cell_now cell_climatology cell_season cell_weekly_odds cell_daily
-- ERA5-Land cells (station_id 'era5:<cell>') read like stations: their tables share the station columns.
-- The area snow page tables, each from the area's driver (area_driver): a station's own tables, or the UA SWE cell.
-- the current (northern) season, by its start year: 2026 from 1 Aug 2026 to 31 Jul 2027; the last complete one is cur_season() - 1
CREATE OR REPLACE TEMP MACRO cur_season() AS (year(current_date) - (month(current_date) < 8)::INT);
CREATE TEMP TABLE drv AS SELECT * FROM 'data-local/tables/area_driver.parquet';
CREATE TEMP TABLE sm AS SELECT * FROM 'data-local/work/app/station_main.parquet';
CREATE TEMP TABLE now_all AS SELECT * FROM read_parquet(['data-local/tables/station_now/*.parquet', 'data-local/tables/cell_now.parquet'], union_by_name=true);
CREATE TEMP VIEW clim_all AS SELECT * FROM read_parquet(['data-local/tables/station_climatology/*.parquet', 'data-local/tables/cell_climatology.parquet'], union_by_name=true);
CREATE TEMP VIEW season_all AS SELECT * FROM read_parquet(['data-local/tables/station_season/*.parquet', 'data-local/tables/cell_season.parquet'], union_by_name=true);
CREATE TEMP VIEW odds_all AS SELECT * FROM read_parquet(['data-local/tables/station_weekly_odds/*.parquet', 'data-local/tables/cell_weekly_odds.parquet'], union_by_name=true);
-- the UA cell series for areas that use it (snow water, mm)
CREATE TEMP TABLE ua AS
SELECT u.area_id, u.season::INT AS season, u.dos::INT AS dos, u.date, u.swe_mm::DOUBLE AS v
FROM 'data-local/tables/ua_swe_area_daily.parquet' u JOIN drv d ON d.area_id = u.area_id AND d.ua_point = u.point
WHERE d.snow_source = 'ua_swe';
CREATE TEMP TABLE ua_clim AS
WITH norm AS (
  SELECT area_id, dos, quantile_cont(v, 0.1) AS p10, quantile_cont(v, 0.25) AS p25, quantile_cont(v, 0.5) AS p50,
    quantile_cont(v, 0.75) AS p75, quantile_cont(v, 0.9) AS p90, count(*) AS n_seasons
  FROM ua WHERE season BETWEEN 1991 AND 2020 GROUP BY ALL
), ext AS (
  SELECT area_id, dos, min(v) AS min, arg_min(season, v) AS min_season, max(v) AS max, arg_max(season, v) AS max_season, count(*) AS n_seasons_all
  FROM ua WHERE season BETWEEN 1981 AND cur_season() - 1 GROUP BY ALL
)
SELECT * FROM norm JOIN ext USING (area_id, dos);

-- area_climatology: the history fan for each area's driver series
COPY (
  SELECT d.area_id, d.measure, c.dos::INT AS dos, c.p10, c.p25, c.p50, c.p75, c.p90, c.n_seasons, c.min, c.min_season, c.max, c.max_season
  FROM drv d JOIN clim_all c
    ON c.station_id = d.station_id AND c.measure = d.measure
  WHERE d.snow_source IN ('station', 'era5')
  UNION ALL
  SELECT area_id, 'swe', dos, p10, p25, p50, p75, p90, n_seasons, min, min_season, max, max_season FROM ua_clim
  ORDER BY 1, 3
) TO 'data-local/tables/area_climatology.parquet' (FORMAT parquet, ROW_GROUP_SIZE 50000);

-- area_now: today's snow for each area, against its normal
COPY (
  SELECT d.area_id, d.snow_source, d.below_lifts, d.station_id, d.station_name, d.station_source, d.station_elev_m, d.distance_km,
    d.measure, CASE d.measure WHEN 'swe' THEN 'mm' ELSE 'cm' END AS unit, n.as_of, n.dos::INT AS dos,
    CASE d.measure WHEN 'swe' THEN n.swe_mm ELSE n.depth_cm END AS value, n.swe_mm::DOUBLE AS swe_mm, n.depth_cm,
    n.median, n.pct_of_median, n.percentile, n.n_seasons, n.last_season_value
  FROM drv d JOIN now_all n USING (station_id)
  WHERE (d.snow_source = 'station' AND n.measure = d.measure AND n.as_of >= (current_date - 15))
     OR (d.snow_source = 'era5' AND n.measure = d.measure)
  UNION ALL
  -- median, pct_of_median and percentile: pipeline/mountain/gate_apply.py reads the latest day against these
  -- normals with the shared seasons.vs_normal, as for every other series
  SELECT u.area_id, 'ua_swe', false, NULL, NULL, NULL, NULL, NULL, 'swe', 'mm', u.date, u.dos, u.v, u.v, NULL,
    NULL, NULL, NULL, c.n_seasons, l.v
  FROM (SELECT * FROM ua QUALIFY row_number() OVER (PARTITION BY area_id ORDER BY date DESC) = 1) u
  LEFT JOIN ua_clim c ON c.area_id = u.area_id AND c.dos = u.dos
  LEFT JOIN ua l ON l.area_id = u.area_id AND l.season = u.season - 1 AND l.dos = u.dos
) TO 'data-local/tables/area_now.parquet' (FORMAT parquet);

-- area_curve: this season and last, day by day, for the fan chart
CREATE TEMP TABLE daily AS
SELECT station_id, date, season::INT AS season, dos::INT AS dos, swe_mm::DOUBLE AS swe_mm, depth_cm::DOUBLE AS depth_cm
FROM read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true)
WHERE season >= cur_season() - 1
UNION ALL
SELECT 'era5:' || era5_cell, date, season::INT, dos::INT, NULL, depth_cm::DOUBLE
FROM 'data-local/tables/cell_daily/2020s.parquet'
WHERE season >= cur_season() - 1 AND 'era5:' || era5_cell IN (SELECT station_id FROM drv WHERE snow_source = 'era5');
COPY (
  SELECT area_id, season, dos, value FROM (
    SELECT d.area_id, x.date, x.season, x.dos, CASE d.measure WHEN 'swe' THEN x.swe_mm ELSE x.depth_cm END AS value
    FROM drv d JOIN daily x USING (station_id) WHERE d.snow_source IN ('station', 'era5')
      AND CASE d.measure WHEN 'swe' THEN x.swe_mm ELSE x.depth_cm END IS NOT NULL
    UNION ALL
    SELECT area_id, date, season, dos, v FROM ua WHERE season >= cur_season() - 1
  )
  -- one row per dos: a leap year's 29 Feb shares 28 Feb's dos and stays only when 28 Feb has no value (seasons.one_per_dos)
  QUALIFY row_number() OVER (PARTITION BY area_id, season, dos ORDER BY value IS NULL, month(date) = 2 AND day(date) = 29) = 1
  ORDER BY 1, 2, 3
) TO 'data-local/tables/area_curve.parquet' (FORMAT parquet);

-- area_season: one row per area per complete season (snow-on, melt-out, peak), for the snow stripes. For the UA cell:
-- snow-on is the first day of the first run of 30 or more days with 5 mm of snow water or more; melt-out is the first
-- day after the season's peak under 5 mm.
CREATE TEMP TABLE ua_runs AS
WITH c AS (SELECT area_id, season, dos, v, v >= 5 AS cov FROM ua WHERE season BETWEEN 1981 AND cur_season() - 1),
g AS (SELECT *, dos - row_number() OVER (PARTITION BY area_id, season, cov ORDER BY dos) AS grp FROM c)
SELECT area_id, season, min(dos) AS start_dos, count(*) AS len FROM g WHERE cov GROUP BY area_id, season, grp;
-- base_days: the season's days with a skiable base: 30 cm of depth, or 100 mm of snow water where the series is
-- snow water (pillows and the UA cell)
CREATE TEMP TABLE swe_days AS
SELECT x.station_id, x.season::INT AS season, count(*) FILTER (WHERE x.swe_mm >= 100) AS base_days
FROM read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true) x
WHERE x.station_id IN (SELECT station_id FROM drv WHERE snow_source = 'station' AND measure = 'swe') AND x.swe_mm IS NOT NULL
GROUP BY ALL;
COPY (
  SELECT d.area_id, s.season::INT AS season, s.complete, s.snow_on_dos::INT AS on_dos, s.melt_out_dos::INT AS off_dos,
    CASE d.measure WHEN 'swe' THEN s.peak_swe_mm ELSE s.peak_depth_cm END AS peak,
    CASE d.measure WHEN 'swe' THEN s.peak_swe_date ELSE s.peak_depth_date END::DATE AS peak_date,
    s.total_snowfall_cm, s.powder_days,
    CASE d.measure WHEN 'swe' THEN sd.base_days ELSE s.days_depth_ge_30 END AS base_days
  FROM drv d JOIN season_all s USING (station_id)
  LEFT JOIN swe_days sd ON sd.station_id = d.station_id AND sd.season = s.season
  WHERE d.snow_source IN ('station', 'era5') AND s.complete
  UNION ALL
  SELECT p.area_id, p.season, true, r.on_dos, (SELECT min(dos) FROM ua x WHERE x.area_id = p.area_id AND x.season = p.season AND x.dos > p.peak_dos AND x.v < 5),
    p.peak, p.peak_date, NULL, NULL, p.base_days
  FROM (SELECT area_id, season, max(v) AS peak, arg_max(dos, v) AS peak_dos, arg_max(date, v) AS peak_date, count(*) FILTER (WHERE v >= 100) AS base_days FROM ua WHERE season BETWEEN 1981 AND cur_season() - 1 GROUP BY ALL) p
  LEFT JOIN (SELECT area_id, season, min(start_dos) AS on_dos FROM ua_runs WHERE len >= 30 GROUP BY ALL) r USING (area_id, season)
  ORDER BY 1, 2
) TO 'data-local/tables/area_season.parquet' (FORMAT parquet);

-- area_analogs: the five past seasons closest to this one so far, and how they ended
COPY (
  SELECT d.area_id, row_number() OVER (PARTITION BY d.area_id ORDER BY a.rmse) AS rank, a.season, a.rmse, a.peak, a.peak_date, a.melt_out
  FROM drv d JOIN (SELECT station_id, unnest(analogs, recursive := true) FROM now_all) a USING (station_id)
  WHERE d.snow_source IN ('station', 'era5')
  UNION ALL
  SELECT * FROM (
    SELECT t.area_id, row_number() OVER (PARTITION BY t.area_id ORDER BY sqrt(avg(pow(t.v - h.v, 2)))) AS rank, h.season,
      sqrt(avg(pow(t.v - h.v, 2))) AS rmse, any_value(s.peak), any_value(s.peak_date), any_value(dosx.melt)
    FROM ua t JOIN ua h ON h.area_id = t.area_id AND h.dos = t.dos AND h.season BETWEEN 1981 AND cur_season() - 1
    JOIN (SELECT area_id, season, max(v) AS peak, arg_max(date, v) AS peak_date FROM ua GROUP BY ALL) s ON s.area_id = h.area_id AND s.season = h.season
    LEFT JOIN (SELECT area_id, season, min(date) AS melt FROM ua x WHERE v < 5 AND dos > 200 GROUP BY ALL) dosx ON dosx.area_id = h.area_id AND dosx.season = h.season
    WHERE t.season = cur_season() AND t.dos >= 61
    GROUP BY t.area_id, h.season
  ) WHERE rank <= 5
) TO 'data-local/tables/area_analogs.parquet' (FORMAT parquet);

-- area_weekly_odds: the chance of a skiable base on a day of each week (the driver; for the UA cell, 200 mm of
-- snow water, about a 75 cm base), and of at least one powder day (15 cm of new snow) that week: from the
-- first-ranked station that measures snowfall with 10 or more complete seasons, else, in the US, NOAA's snowfall
-- analysis at the area since 2008 (days over 75 cm treated as doubtful and left out).
CREATE TEMP TABLE base_odds AS
SELECT d.area_id, o.week_of_season::INT AS week_of_season, o.p_base_ge_75cm AS p_base, o.n_seasons_base AS n_seasons, o.base_measure
FROM drv d JOIN odds_all o USING (station_id)
WHERE d.snow_source IN ('station', 'era5')
UNION ALL
SELECT area_id, dos // 7, avg((v >= 200)::INT), count(DISTINCT season), 'swe_mm>=200'
FROM ua WHERE season BETWEEN 1991 AND cur_season() - 1 GROUP BY ALL;
CREATE TEMP TABLE pow_station AS
SELECT p.area_id, arg_min(p.station_id, p.rank) AS station_id
FROM 'data-local/tables/area_station.parquet' p
JOIN read_parquet('data-local/tables/station_weekly_odds/*.parquet', union_by_name=true) o USING (station_id)
WHERE o.n_seasons_powder >= 10 GROUP BY 1;
CREATE TEMP TABLE pow AS
SELECT ps.area_id, o.week_of_season::INT AS week_of_season, o.p_powder_day AS p_powder, o.n_seasons_powder AS n_seasons_powder, 'station' AS powder_source, s.name AS powder_station
FROM pow_station ps JOIN read_parquet('data-local/tables/station_weekly_odds/*.parquet', union_by_name=true) o USING (station_id) JOIN sm s USING (station_id)
UNION ALL
SELECT area_id, week, avg(any_powder::INT), count(*), 'nohrsc', NULL FROM (
  SELECT n.area_id, n.season, n.dos // 7 AS week, bool_or(n.snowfall_cm BETWEEN 15 AND 75) AS any_powder, count(n.snowfall_cm) AS days
  FROM 'data-local/tables/nohrsc_area_daily.parquet' n
  JOIN (SELECT area_id, arg_min(point, CASE point WHEN 'mid' THEN 0 WHEN 'base' THEN 1 ELSE 2 END) AS point FROM 'data-local/tables/ua_swe_area_points.parquet' GROUP BY 1) pt USING (area_id, point)
  WHERE n.season BETWEEN 2008 AND cur_season() - 1 AND n.area_id NOT IN (SELECT area_id FROM pow_station)
  GROUP BY ALL HAVING count(n.snowfall_cm) >= 5
) GROUP BY area_id, week;
-- ERA5 snowfall (0.25 degree) badly understates heavy-snow places, so the model never gives powder odds
COPY (
  SELECT coalesce(b.area_id, p.area_id) AS area_id, coalesce(b.week_of_season, p.week_of_season) AS week_of_season,
    b.p_base, b.n_seasons, b.base_measure, p.p_powder, p.n_seasons_powder, p.powder_source, p.powder_station
  FROM base_odds b FULL JOIN pow p USING (area_id, week_of_season)
  WHERE coalesce(b.area_id, p.area_id) IN (SELECT area_id FROM drv)
  ORDER BY 1, 2
) TO 'data-local/tables/area_weekly_odds.parquet' (FORMAT parquet);
