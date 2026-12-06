-- needs: ski_areas runs wikidata_links run_profiles
-- area_card: one row per ski area, the fingerprint the area page and the atlas read: the builder's ski_areas with a
-- display name (the first part of OpenSkiMap's name in Latin script; names can list several languages), the
-- Wikipedia link, and the aspect shares under the names the page uses.
CREATE OR REPLACE MACRO latin_name(n) AS coalesce(
  list_filter(list_transform(string_split(n, ','), lambda x: trim(x)), lambda x: regexp_matches(x, '[A-Za-z]{2}'))[1],
  trim(string_split(n, ',')[1]));
COPY (
  SELECT a.* EXCLUDE (name, aspect_n, aspect_ne, aspect_e, aspect_se, aspect_s, aspect_sw, aspect_w, aspect_nw, km_unknown),
    latin_name(a.name) AS name, a.name AS full_name,
    a.km_unknown AS km_unrated,
    a.aspect_n AS share_n, a.aspect_ne AS share_ne, a.aspect_e AS share_e, a.aspect_se AS share_se,
    a.aspect_s AS share_s, a.aspect_sw AS share_sw, a.aspect_w AS share_w, a.aspect_nw AS share_nw,
    g.name AS part_of_name,
    w.wikipedia_en, coalesce(w.opening_year, w.inception_year) AS opened_year
  FROM 'data-local/tables/ski_areas.parquet' a
  LEFT JOIN 'data-local/tables/ski_areas.parquet' g ON g.area_id = a.part_of_area_id
  LEFT JOIN (SELECT * FROM 'data-local/tables/wikidata_links.parquet' QUALIFY row_number() OVER (PARTITION BY area_id ORDER BY wikidata) = 1) w ON w.area_id = a.area_id
) TO 'data-local/tables/area_card.parquet' (FORMAT parquet, COMPRESSION zstd);
-- the runs worth naming on a page: each area's notable runs and the hall of fame, without the rest; area_id here is
-- the area that names the run as its own (biggest descent, steepest), else the run's first area
COPY (
  WITH own AS (
    SELECT biggest_descent_run_id AS run_id, area_id, 'biggest descent' AS role FROM 'data-local/tables/ski_areas.parquet' WHERE biggest_descent_run_id IS NOT NULL
    UNION ALL SELECT steepest_run_id, area_id, 'steepest' FROM 'data-local/tables/ski_areas.parquet' WHERE steepest_run_id IS NOT NULL
    UNION ALL SELECT longest_run_id, area_id, 'longest' FROM 'data-local/tables/ski_areas.parquet' WHERE longest_run_id IS NOT NULL
  )
  , o2 AS (SELECT run_id, area_id, string_agg(role, ';' ORDER BY role) AS role FROM own GROUP BY ALL)
  SELECT r.run_id, latin_name(coalesce(r.name, '')) AS name, coalesce(o.area_id, r.area_id) AS area_id, o.role,
    row_number() OVER (PARTITION BY r.run_id ORDER BY (coalesce(o.area_id, r.area_id) = r.area_id) DESC, o.area_id) = 1 AS is_primary,
    r.difficulty, r.convention, r.local_colour, r.local_name, r.length_m, r.descent_m, r.avg_pitch_deg,
    r.avg_pitch_pct, r.max_pitch_pct, r.top_m, r.bottom_m, r.lit, r.profile_reason
  FROM 'data-local/tables/runs.parquet' r LEFT JOIN o2 o USING (run_id)
  WHERE r.profile_reason IS NOT NULL OR o.run_id IS NOT NULL
) TO 'data-local/tables/notable_runs.parquet' (FORMAT parquet, COMPRESSION zstd);
COPY (SELECT run_id, seq, distance_m, elev_m FROM 'data-local/tables/run_profiles.parquet' ORDER BY run_id, seq)
TO 'data-local/tables/area_profiles.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 20000);
