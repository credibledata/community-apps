-- needs: april1_courses
-- april1_century: a century of 1 April snow water. Courses with 25 or more surveys in 1991-2020 (for their own
-- median) and 60 or more surveys in all. Each survey as a percent of its course's 1991-2020 median; then, per year,
-- the median across the courses surveyed that year, with n. Years with fewer than 20 courses are dropped.
CREATE TEMP TABLE c AS SELECT * FROM 'data-local/tables/april1_courses.parquet' WHERE year BETWEEN 1900 AND 2026 AND swe_mm IS NOT NULL;
CREATE TEMP TABLE med AS
SELECT course_id, median(swe_mm) AS med, count(*) AS n_norm FROM c WHERE year BETWEEN 1991 AND 2020 GROUP BY course_id HAVING count(*) >= 25 AND median(swe_mm) >= 50;
CREATE TEMP TABLE keep AS SELECT course_id FROM c JOIN med USING (course_id) GROUP BY course_id HAVING count(*) >= 60;
COPY (
  SELECT year, median(100 * swe_mm / med) AS pct_of_median, count(*) AS n_courses,
    quantile_cont(100 * swe_mm / med, 0.25) AS p25, quantile_cont(100 * swe_mm / med, 0.75) AS p75,
    count(*) FILTER (WHERE swe_mm / med < 0.5) / count(*) AS share_under_half
  FROM c JOIN med USING (course_id) JOIN keep USING (course_id)
  GROUP BY year HAVING count(*) >= 20 ORDER BY year
) TO 'data-local/tables/april1_century.parquet' (FORMAT parquet);
-- april1_pairs: 2026 against the other thin springs, course by course: only courses with a 1991-2020 median that
-- were surveyed in both years. 2026 rests on fewer courses than usual (NRCS data stay provisional), so a pair
-- compares like with like.
COPY (
  WITH p AS (SELECT course_id, year, 100 * swe_mm / med AS pct FROM c JOIN med USING (course_id))
  SELECT y.year AS other_year, count(*) AS n_courses, median(a.pct) AS pct_2026, median(y.pct) AS pct_other,
    avg((a.pct < y.pct)::INT) AS share_2026_lower
  FROM p a JOIN p y ON y.course_id = a.course_id AND y.year IN (1977, 1981, 2015, 2025)
  WHERE a.year = 2026 GROUP BY 1 ORDER BY 1
) TO 'data-local/tables/april1_pairs.parquet' (FORMAT parquet);
