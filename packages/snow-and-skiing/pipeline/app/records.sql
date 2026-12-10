-- needs: records stations station_daily area_card area_station noaa_normals
CREATE TEMP TABLE sm AS SELECT * FROM 'data-local/work/app/station_main.parquet';
-- storms_of_record: each station's own record (rank 1) for the biggest day and three days of new snow and the
-- deepest snow on the ground, the builders' quality checks already applied; the top 12 stations for each. A single
-- day over 150 cm is confirmed only when a station within 30 km recorded at least half as much the same or the next
-- day; otherwise it stays in the list marked unconfirmed (the page says "reported, unconfirmed").
CREATE TEMP TABLE rec AS
SELECT r.*, s.name, s.source, s.elev_m, s.country, s.lat, s.lon
FROM read_parquet('data-local/tables/records/*.parquet', union_by_name=true) r JOIN sm s USING (station_id)
WHERE r.rank = 1 AND r.record_type IN ('snowfall_24h', 'snowfall_3day', 'depth');
CREATE TEMP TABLE big24 AS SELECT * FROM rec WHERE record_type = 'snowfall_24h' AND value > 150;
CREATE TEMP TABLE nb AS
SELECT b.station_id, n.station_id AS nb_id
FROM big24 b JOIN sm n ON n.station_id <> b.station_id AND abs(n.lat - b.lat) < 0.3 AND abs(n.lon - b.lon) < 0.45
WHERE 2 * 6371 * asin(sqrt(pow(sin(radians(n.lat - b.lat) / 2), 2) + cos(radians(b.lat)) * cos(radians(n.lat)) * pow(sin(radians(n.lon - b.lon) / 2), 2))) <= 30;
CREATE TEMP TABLE confirm AS
SELECT b.station_id, max(d.snowfall_cm) AS nb_max, count(DISTINCT nb.nb_id) AS n_neighbours
FROM big24 b LEFT JOIN nb USING (station_id)
LEFT JOIN read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true) d
  ON d.station_id = nb.nb_id AND d.date BETWEEN b.date AND b.date + 1
GROUP BY 1;
COPY (
  SELECT * FROM (
    SELECT CASE r.record_type WHEN 'snowfall_24h' THEN '24h' WHEN 'snowfall_3day' THEN '3day' ELSE 'depth' END AS kind,
      r.station_id, r.name, r.source, r.elev_m, r.country, r.value AS value_cm, r.date, r.end_date, r.season,
      c.station_id IS NULL OR coalesce(c.nb_max, 0) >= r.value / 2 AS confirmed,
      c.nb_max AS neighbour_max_cm, c.n_neighbours,
      row_number() OVER (PARTITION BY r.record_type ORDER BY r.value DESC) AS place
    FROM rec r LEFT JOIN confirm c ON c.station_id = r.station_id AND r.record_type = 'snowfall_24h'
  ) WHERE place <= 12
) TO 'data-local/tables/storms_of_record.parquet' (FORMAT parquet);
-- hero_daily: snow depth on every day at the long-record stations, for "this day in history"
COPY (
  SELECT d.station_id, s.name, year(d.date) AS year, d.dos::INT AS dos, d.depth_cm::DOUBLE AS depth_cm
  FROM read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true) d JOIN sm s USING (station_id)
  WHERE s.is_hero AND d.depth_cm IS NOT NULL AND s.hemisphere = 'north'
  -- one row per dos: a leap year's 29 Feb shares 28 Feb's dos and stays only when 28 Feb has no value (seasons.one_per_dos)
  QUALIFY row_number() OVER (PARTITION BY d.station_id, year(d.date), d.dos ORDER BY month(d.date) = 2 AND day(d.date) = 29) = 1
  ORDER BY d.dos, d.station_id, year
) TO 'data-local/tables/hero_daily.parquet' (FORMAT parquet, ROW_GROUP_SIZE 20000);
-- white_christmas: the chance of 2.5 cm (1 inch) or more on the ground on 25 December, 1991-2020, at the station
-- nearest each of the biggest ski areas: NOAA's own normals in the US; elsewhere counted from the station's daily
-- record (25 or more of the 30 years measured).
CREATE TEMP TABLE big AS
SELECT area_id, name, country, lat, lon, run_km FROM 'data-local/tables/area_card.parquet'
WHERE NOT is_lost AND part_of_area_id IS NULL AND run_km >= 20;
CREATE TEMP TABLE us AS
SELECT b.area_id, b.name AS area_name, b.country, n.station_id, array_to_string(list_transform(string_split(lower(regexp_replace(n.name, ',.*$', '')), ' '), lambda w: upper(w[1]) || w[2:]), ' ') AS station_name, n.elev_m,
  n.white_christmas_pct / 100 AS p_white, n.white_christmas_years AS n_years, b.run_km,
  2 * 6371 * asin(sqrt(pow(sin(radians(n.lat - b.lat) / 2), 2) + cos(radians(b.lat)) * cos(radians(n.lat)) * pow(sin(radians(n.lon - b.lon) / 2), 2))) AS km
FROM big b JOIN 'data-local/tables/noaa_normals.parquet' n ON abs(n.lat - b.lat) < 0.2 AND abs(n.lon - b.lon) < 0.3
WHERE b.country = 'US' AND n.white_christmas_pct IS NOT NULL AND n.white_christmas_years >= 25;
CREATE TEMP TABLE xmas AS
SELECT station_id, count(*) AS n_years, avg((depth_cm >= 2.5)::INT) AS p_white
FROM read_parquet('data-local/tables/station_daily/*.parquet', union_by_name=true)
WHERE month(date) = 12 AND day(date) = 25 AND year(date) BETWEEN 1991 AND 2020 AND depth_cm IS NOT NULL
  AND station_id IN (SELECT station_id FROM 'data-local/tables/area_station.parquet')
GROUP BY 1 HAVING count(*) >= 25;
CREATE TEMP TABLE other AS
SELECT b.area_id, b.name AS area_name, b.country, x.station_id, s.name AS station_name, s.elev_m, x.p_white, x.n_years, b.run_km, p.distance_km AS km
FROM big b JOIN 'data-local/tables/area_station.parquet' p USING (area_id) JOIN xmas x USING (station_id) JOIN sm s USING (station_id)
WHERE b.country <> 'US';
COPY (
  SELECT * EXCLUDE (km) FROM (SELECT * FROM us WHERE km <= 15 UNION ALL SELECT * FROM other)
  QUALIFY row_number() OVER (PARTITION BY area_id ORDER BY km) = 1
) TO 'data-local/tables/white_christmas.parquet' (FORMAT parquet);
