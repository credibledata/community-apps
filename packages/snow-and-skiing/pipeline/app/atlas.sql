-- needs: area_card
-- region_alive_lost: per ski region, living and lost areas and the median base and summit of each (lost areas
-- often lack mapped lifts, so the count with a base is kept beside the median).
COPY (
  SELECT ski_region, any_value(hemisphere) AS hemisphere,
    count(*) FILTER (WHERE NOT is_lost) AS living,
    count(*) FILTER (WHERE is_lost) AS lost,
    median(base_m) FILTER (WHERE NOT is_lost) AS living_base,
    median(base_m) FILTER (WHERE is_lost) AS lost_base,
    count(base_m) FILTER (WHERE is_lost) AS lost_with_base,
    count(base_m) FILTER (WHERE NOT is_lost) AS living_with_base,
    median(summit_m) FILTER (WHERE NOT is_lost) AS living_summit,
    median(summit_m) FILTER (WHERE is_lost) AS lost_summit
  FROM 'data-local/tables/area_card.parquet' WHERE ski_region != 'other'
  GROUP BY ski_region
) TO 'data-local/tables/region_alive_lost.parquet' (FORMAT parquet);
