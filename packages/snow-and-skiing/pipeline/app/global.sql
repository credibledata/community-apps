-- needs: ims_area area_card area_driver area_climatology area_curve
-- year_clock: per hemisphere and day of the calendar year (0 = 1 Jan, on a 365-day year), the share of its operating
-- ski areas whose normal that day (the 1991-2020 median of the area's own gated series: a station, the UA model, the
-- mountain model or the checked raw cell) is 30 cm or more (100 mm of snow water), and the same for this season so far
-- (days with 20 or more areas reporting). Areas read only against their own normal have no depth and are left out,
-- so a hemisphere with no checked area has no rows. Built after the gate's overlay (tooling/refresh.sh).
CREATE OR REPLACE TEMP MACRO cur_season() AS (year(current_date) - (month(current_date) < 8)::INT);
CREATE TEMP TABLE yc AS
  SELECT d.area_id, a.hemisphere, d.measure, CASE WHEN a.hemisphere = 'south' THEN 31 ELSE 212 END AS start_doy,
    CASE WHEN d.measure = 'swe' THEN 100 ELSE 30 END AS thr,
    CASE WHEN a.hemisphere = 'south' THEN year(current_date) - (month(current_date) < 2)::INT ELSE cur_season() END AS cur
  FROM 'data-local/tables/area_driver.parquet' d JOIN 'data-local/tables/area_card.parquet' a USING (area_id)
  WHERE NOT a.is_lost AND d.snow_source <> 'relative_only';
COPY (
  WITH n AS (
    SELECT y.hemisphere, ((y.start_doy + c.dos) % 365)::INT AS doy, avg((c.p50 >= y.thr)::INT) AS share_ge_30, count(*) AS n_areas
    FROM yc y JOIN 'data-local/tables/area_climatology.parquet' c ON c.area_id = y.area_id AND c.measure = y.measure
    WHERE c.dos < 365 AND c.p50 IS NOT NULL GROUP BY ALL),
  t AS (
    SELECT y.hemisphere, ((y.start_doy + v.dos) % 365)::INT AS doy, avg((v.value >= y.thr)::INT) AS this_share_ge_30
    FROM yc y JOIN 'data-local/tables/area_curve.parquet' v ON v.area_id = y.area_id AND v.season = y.cur
    WHERE v.dos < 365 AND v.value IS NOT NULL GROUP BY ALL HAVING count(*) >= 20)
  SELECT n.hemisphere, n.doy, n.share_ge_30, t.this_share_ge_30, n.n_areas
  FROM n LEFT JOIN t USING (hemisphere, doy) ORDER BY 1, 2
) TO 'data-local/tables/year_clock.parquet' (FORMAT parquet);
-- ims_now: what the satellites see at each northern area: snow or not on the latest analysed day, and how many
-- days since 1 October showed snow (NOAA IMS 4 km)
COPY (
  SELECT area_id, max(date) AS as_of, arg_max(snow, date) AS snow_today,
    count(*) FILTER (WHERE snow AND date >= make_date(year(current_date) - (month(current_date) < 8)::INT, 10, 1)) AS days_snow,
    count(snow) FILTER (WHERE date >= make_date(year(current_date) - (month(current_date) < 8)::INT, 10, 1)) AS days_seen,
    min(date) FILTER (WHERE snow AND date >= make_date(year(current_date) - (month(current_date) < 8)::INT, 10, 1)) AS first_snow
  FROM 'data-local/tables/ims_area.parquet' GROUP BY 1
) TO 'data-local/tables/ims_now.parquet' (FORMAT parquet);
