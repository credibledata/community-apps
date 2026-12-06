-- needs: area_card stations station_now station_climatology ua_swe_area_points cells cell_now cell_climatology
-- Which snow belongs to a ski area. Reads every builder's station files by glob (stations/*.parquet), so new
-- builders' stations join in on the next build.
-- station_main (work): one row per station with daily data: its main measure (the one station_now reports with a
-- normal, else the measure with the longest 1991-2020 record, snow water first on a tie) and how many complete
-- 1991-2020 seasons stand behind its normal.
CREATE TEMP TABLE now_all AS SELECT * FROM read_parquet('data-local/tables/station_now/*.parquet', union_by_name=true);
CREATE TEMP TABLE clim_n AS
SELECT station_id, measure, max(n_seasons) AS n_norm, max(n_seasons_all) AS n_all
FROM read_parquet('data-local/tables/station_climatology/*.parquet', union_by_name=true) GROUP BY ALL;
COPY (
  WITH s AS (
    SELECT station_id, source, name, lat, lon, elev_m, country, coalesce(is_hero, false) AS is_hero, credit, first_date, last_date,
      CASE WHEN lat < 0 THEN 'south' ELSE 'north' END AS hemisphere
    FROM read_parquet('data-local/tables/stations/*.parquet', union_by_name=true)
    WHERE source NOT IN ('course')
  ), best_clim AS (
    SELECT station_id, arg_max(measure, n_norm * 10 + (measure = 'swe')::INT) AS measure FROM clim_n WHERE n_norm >= 10 GROUP BY 1
  )
  SELECT s.*, coalesce(CASE WHEN n.median IS NOT NULL THEN n.measure END, b.measure, n.measure) AS measure,
    c.n_norm, c.n_all,
    n.as_of IS NOT NULL AND n.as_of >= (current_date - 15) AS has_now
  FROM s LEFT JOIN now_all n USING (station_id) LEFT JOIN best_clim b USING (station_id)
  LEFT JOIN clim_n c ON c.station_id = s.station_id AND c.measure = coalesce(CASE WHEN n.median IS NOT NULL THEN n.measure END, b.measure, n.measure)
) TO 'data-local/work/app/station_main.parquet' (FORMAT parquet);

-- area_station: each operating area's stations within 30 km (50 km where the terrain is flat: under 300 m of
-- vertical, or the US Midwest) and inside its base-to-summit range plus or minus 300 m, up to 3. GeoSphere's
-- SNOWGRID points sit on the area itself (no elevation): kept when within 3 km.
-- Tier, so a valley station below the lifts never wins over one on the mountain:
--   1  a snow pillow (SNOTEL, BC) or any station in the mid or summit band
--   2  a base-band station at least 100 m above the base (one nearer the base sits in the valley the lifts start from)
--   3  a SNOWGRID model point on the area
--   4  any other station: below the base or less than 100 m above it (used only when nothing else exists; the
--      page says "measured below the lifts")
-- Within a tier: reporting now with a 1991-2020 normal first, then with a normal, then nearest in distance and
-- height (50 m of height counts as 1 km).
CREATE TEMP TABLE a AS
SELECT area_id, lat, lon, base_m, summit_m, coalesce(mid_m, (base_m + summit_m) / 2) AS mid_m, vertical_m, ski_region
FROM 'data-local/tables/area_card.parquet' WHERE NOT is_lost AND base_m IS NOT NULL AND lat IS NOT NULL;
CREATE TEMP TABLE sm AS SELECT * FROM 'data-local/work/app/station_main.parquet';
CREATE TEMP TABLE pairs AS
SELECT a.area_id, s.station_id, s.source, s.elev_m, s.has_now, s.n_norm,
  2 * 6371 * asin(sqrt(pow(sin(radians(s.lat - a.lat) / 2), 2) + cos(radians(a.lat)) * cos(radians(s.lat)) * pow(sin(radians(s.lon - a.lon) / 2), 2))) AS distance_km,
  s.elev_m - a.base_m AS delta_elev_m, a.base_m, a.summit_m, a.mid_m, a.vertical_m, a.ski_region,
  CASE WHEN s.elev_m IS NULL THEN 'area' WHEN s.elev_m < a.base_m + a.vertical_m / 3 THEN 'base' WHEN s.elev_m > a.summit_m - a.vertical_m / 3 THEN 'summit' ELSE 'mid' END AS band
FROM a JOIN sm s ON abs(s.lat - a.lat) < 0.5 AND abs(s.lon - a.lon) < 0.5 / greatest(cos(radians(a.lat)), 0.2);
COPY (
  SELECT area_id, station_id, round(distance_km, 1) AS distance_km, round(delta_elev_m) AS delta_elev_m, band, tier,
    row_number() OVER (PARTITION BY area_id ORDER BY tier, (has_now AND n_norm >= 10) DESC, n_norm >= 10 DESC, distance_km + coalesce(abs(elev_m - mid_m), 0) / 50) AS rank
  FROM (
    SELECT *, CASE WHEN source = 'snowgrid' THEN 3
      WHEN source IN ('snotel', 'bc_pillow') OR band IN ('mid', 'summit') THEN 1
      WHEN elev_m >= base_m + 100 THEN 2 ELSE 4 END AS tier
    FROM pairs
    WHERE (source = 'snowgrid' AND distance_km <= 3)
       OR (source <> 'snowgrid' AND elev_m BETWEEN base_m - 300 AND summit_m + 300
           AND distance_km <= CASE WHEN vertical_m < 300 OR ski_region = 'Midwest US' THEN 50 ELSE 30 END)
  )
  QUALIFY rank <= 3
) TO 'data-local/tables/area_station.parquet' (FORMAT parquet);

-- area_driver: the one series each area's snow pages draw, in this order: the best-ranked station of tier 1 to 3
-- with a 1991-2020 normal (10 or more complete seasons) for its main measure; else, in the US, the University of
-- Arizona 4 km cell at the area's mid point (else its base); else the area's ERA5-Land 9 km cell (snow depth),
-- unless the cell is glacier-like; else a station below the base with a normal (below_lifts = true).
COPY (
  WITH good AS (
    SELECT p.area_id, p.station_id, p.distance_km, p.tier, p.rank, s.measure, s.name, s.source, s.elev_m
    FROM 'data-local/tables/area_station.parquet' p JOIN sm s USING (station_id) WHERE s.n_norm >= 10
  ), st AS (SELECT * FROM good WHERE tier <= 3 QUALIFY row_number() OVER (PARTITION BY area_id ORDER BY rank) = 1),
  low AS (SELECT * FROM good WHERE tier = 4 QUALIFY row_number() OVER (PARTITION BY area_id ORDER BY rank) = 1),
  ua AS (
    SELECT area_id, arg_min(point, CASE point WHEN 'mid' THEN 0 WHEN 'base' THEN 1 ELSE 2 END) AS point
    FROM 'data-local/tables/ua_swe_area_points.parquet' GROUP BY 1
  ), cell AS (
    SELECT ac.area_id, 'era5:' || c.era5_cell AS station_id, c.cell_elev_m
    FROM 'data-local/tables/area_card.parquet' ac JOIN 'data-local/tables/cells.parquet' c USING (era5_cell)
    JOIN (SELECT DISTINCT station_id FROM 'data-local/tables/cell_climatology.parquet' WHERE n_seasons >= 10) cc ON cc.station_id = 'era5:' || c.era5_cell
    WHERE NOT ac.is_lost AND NOT c.glacier_like
  ), pick AS (
    SELECT ids.area_id,
      CASE WHEN st.station_id IS NOT NULL THEN 'station' WHEN ua.point IS NOT NULL THEN 'ua_swe' WHEN cell.station_id IS NOT NULL THEN 'era5' ELSE 'station' END AS snow_source,
      st, ua.point AS ua_point, cell, low
    FROM (SELECT area_id FROM a UNION SELECT area_id FROM cell) ids
    LEFT JOIN st USING (area_id) LEFT JOIN ua USING (area_id) LEFT JOIN cell USING (area_id) LEFT JOIN low USING (area_id)
    WHERE st.station_id IS NOT NULL OR ua.point IS NOT NULL OR cell.station_id IS NOT NULL OR low.station_id IS NOT NULL
  )
  SELECT area_id, snow_source,
    CASE WHEN st.station_id IS NOT NULL THEN st.station_id WHEN snow_source = 'era5' THEN cell.station_id WHEN snow_source = 'station' THEN low.station_id END AS station_id,
    CASE WHEN st.station_id IS NOT NULL THEN st.name WHEN snow_source = 'era5' THEN 'ERA5-Land cell' WHEN snow_source = 'station' THEN low.name END AS station_name,
    CASE WHEN st.station_id IS NOT NULL THEN st.source WHEN snow_source = 'era5' THEN 'era5_land' WHEN snow_source = 'station' THEN low.source END AS station_source,
    CASE WHEN st.station_id IS NOT NULL THEN st.elev_m WHEN snow_source = 'era5' THEN cell.cell_elev_m WHEN snow_source = 'station' THEN low.elev_m END AS station_elev_m,
    CASE WHEN st.station_id IS NOT NULL THEN st.distance_km WHEN snow_source = 'station' THEN low.distance_km END AS distance_km,
    CASE WHEN st.station_id IS NOT NULL THEN st.measure WHEN snow_source = 'ua_swe' THEN 'swe' WHEN snow_source = 'era5' THEN 'depth' ELSE low.measure END AS measure,
    CASE WHEN snow_source = 'ua_swe' THEN ua_point END AS ua_point,
    st.station_id IS NULL AND snow_source = 'station' AS below_lifts
  FROM pick
) TO 'data-local/tables/area_driver.parquet' (FORMAT parquet);
