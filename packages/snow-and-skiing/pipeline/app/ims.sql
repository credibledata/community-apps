-- needs: ims_area
-- ims_now: what the satellites see at each northern area: snow or not on the latest analysed day, and how many
-- days since 1 October showed snow (NOAA IMS 4 km)
COPY (
  SELECT area_id, max(date) AS as_of, arg_max(snow, date) AS snow_today,
    count(*) FILTER (WHERE snow AND date >= make_date(year(current_date) - (month(current_date) < 8)::INT, 10, 1)) AS days_snow,
    count(snow) FILTER (WHERE date >= make_date(year(current_date) - (month(current_date) < 8)::INT, 10, 1)) AS days_seen,
    min(date) FILTER (WHERE snow AND date >= make_date(year(current_date) - (month(current_date) < 8)::INT, 10, 1)) AS first_snow
  FROM 'data-local/tables/ims_area.parquet' GROUP BY 1
) TO 'data-local/tables/ims_now.parquet' (FORMAT parquet);
