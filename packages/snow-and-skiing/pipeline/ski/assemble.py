"""Stage 3: the full ski_areas table. Joins the stage 1 rows, the run and lift statistics, the 3D points and
the DEM fill, then replaces data-local/tables/ski_areas.parquet atomically."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only
from common import TABLES, WORK, duck, write_parquet  # noqa: E402


def main():
    con = duck()
    W, T = str(WORK), str(TABLES)
    # Lift-linked groups: an area that holds 80% or more of another kept area's runs (Dolomiti Superski holds
    # Alta Badia, Paradiski holds La Plagne). Rankings should not count both.
    con.execute(f"""
    CREATE TABLE ra AS SELECT DISTINCT run_id, unnest(area_ids) AS area_id FROM '{T}/runs.parquet'
      WHERE is_downhill AND area_ids IS NOT NULL;
    CREATE TABLE n AS SELECT area_id, count(*) AS n FROM ra GROUP BY 1;
    CREATE TABLE contains AS
      SELECT a.area_id AS big, b.area_id AS small, count(*) AS shared
      FROM ra a JOIN ra b ON a.run_id = b.run_id AND a.area_id <> b.area_id
      GROUP BY 1, 2;
    CREATE TABLE grp AS
      SELECT c.big, c.small FROM contains c JOIN n nb ON nb.area_id = c.big JOIN n ns ON ns.area_id = c.small
      WHERE c.shared >= 0.8 * ns.n AND nb.n > ns.n;
    """)
    df = con.execute(f"""
    WITH a AS (SELECT * FROM '{W}/areas_base.parquet'),
    s AS (SELECT * FROM '{W}/area_stats.parquet'),
    d AS (SELECT * FROM '{W}/dem.parquet'),
    g1 AS (SELECT big AS area_id, count(*) AS n_member_areas FROM grp
           WHERE small IN (SELECT area_id FROM a) GROUP BY 1),
    g2 AS (SELECT small AS area_id, arg_max(big, n.n) AS part_of_area_id FROM grp JOIN n ON n.area_id = grp.big
           WHERE big IN (SELECT area_id FROM a) GROUP BY 1)
    SELECT
      a.area_id, a.name, a.status, a.is_lost, a.country, a.country_name, a.admin_region, a.admin_code, a.locality,
      a.countries_all, a.ski_region, a.hemisphere, a.lat, a.lon,
      coalesce(a.base_m, d.dem_min_m) AS base_m,
      coalesce(a.summit_m, d.dem_max_m) AS summit_m,
      round(coalesce(a.summit_m, d.dem_max_m) - coalesce(a.base_m, d.dem_min_m), 1) AS vertical_m,
      CASE WHEN a.base_m IS NOT NULL THEN 'osm' WHEN d.dem_min_m IS NOT NULL THEN 'dem' END AS elevation_source,
      d.dem_point_m,
      a.convention,
      s.run_km, s.n_runs,
      s.km_novice, s.km_easy, s.km_intermediate, s.km_advanced, s.km_expert, s.km_freeride, s.km_extreme, s.km_unknown,
      s.n_novice, s.n_easy, s.n_intermediate, s.n_advanced, s.n_expert, s.n_freeride, s.n_extreme, s.n_unknown,
      s.n_park, s.lit_km, s.n_lit, s.n_snowmaking,
      s.longest_run_id, s.longest_run_m, s.steepest_run_id, s.steepest_run_pitch_pct,
      s.biggest_descent_run_id, s.biggest_descent_m,
      s.aspect_km, s.aspect_n, s.aspect_ne, s.aspect_e, s.aspect_se, s.aspect_s, s.aspect_sw, s.aspect_w, s.aspect_nw,
      s.n_lifts, s.lifts_chair, s.lifts_gondola, s.lifts_cable_car, s.lifts_surface, s.lifts_carpet, s.lifts_train,
      s.lifts_other, s.lift_km, s.longest_lift_id, s.longest_lift_m, s.capacity_per_hour_tagged, s.lifts_with_capacity,
      coalesce(g1.n_member_areas, 0) AS n_member_areas, g2.part_of_area_id,
      a.wikidata, a.website, a.era5_cell,
      CASE WHEN a.base_m IS NOT NULL THEN coalesce(s.base_lon, a.lon) ELSE coalesce(d.dem_min_lon, a.lon) END AS base_lon,
      CASE WHEN a.base_m IS NOT NULL THEN coalesce(s.base_lat, a.lat) ELSE coalesce(d.dem_min_lat, a.lat) END AS base_lat,
      CASE WHEN a.base_m IS NOT NULL AND s.mid_lon IS NOT NULL THEN s.mid_lon ELSE a.lon END AS mid_lon,
      CASE WHEN a.base_m IS NOT NULL AND s.mid_lat IS NOT NULL THEN s.mid_lat ELSE a.lat END AS mid_lat,
      round(coalesce(a.base_m, d.dem_min_m) / 2 + coalesce(a.summit_m, d.dem_max_m) / 2, 1) AS mid_m,
      CASE WHEN a.base_m IS NOT NULL THEN coalesce(s.summit_lon, a.lon) ELSE coalesce(d.dem_max_lon, a.lon) END AS summit_lon,
      CASE WHEN a.base_m IS NOT NULL THEN coalesce(s.summit_lat, a.lat) ELSE coalesce(d.dem_max_lat, a.lat) END AS summit_lat,
      a.geometry_type, a.source_osm, a.source_skimap, a.skimap_only, a.openskimap_url, a.osm_data_as_of
    FROM a LEFT JOIN s USING (area_id) LEFT JOIN d USING (area_id)
      LEFT JOIN g1 USING (area_id) LEFT JOIN g2 USING (area_id)
    ORDER BY a.area_id
    """).df()
    for c in [c for c in df.columns if c.startswith(("n_", "lifts_"))] + ["capacity_per_hour_tagged"]:
        df[c] = df[c].round().astype("Int64")
    write_parquet(df, "ski_areas")


if __name__ == "__main__":
    main()
