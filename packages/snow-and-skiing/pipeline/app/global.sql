-- needs: region_year_clock ims_area area_card
-- year_clock: per hemisphere and day of the calendar year (0 = 1 Jan, on a 365-day year), the share of its
-- operating ski areas whose ERA5-Land normal that day is 30 cm or more (regions weighted by their areas), and the
-- same for this season so far.
COPY (
  SELECT hemisphere, (dayofyear(make_date(2001, month(calendar_date), least(day(calendar_date), 28 + (month(calendar_date) <> 2)::INT * 3))) - 1)::INT AS doy,
    sum(share_areas_ge_30cm * n_areas) / sum(n_areas) AS share_ge_30,
    sum(this_season_share_ge_30cm * n_areas) / nullif(sum(n_areas) FILTER (WHERE this_season_share_ge_30cm IS NOT NULL), 0) AS this_share_ge_30,
    sum(n_areas) AS n_areas
  FROM 'data-local/tables/region_year_clock.parquet'
  GROUP BY ALL ORDER BY 1, 2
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
