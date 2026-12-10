"""Stage 2b: clean runs and lifts tables (no geometry), per-area statistics, helper tables.

Reads the OpenSkiMap CSVs plus the geometry digests from geometry.py. Writes:
  tables: runs, lifts, difficulty_colors, pitch_by_difficulty, pitch_hist, lift_mix_country, run_profiles
  work:   area_stats.parquet (joined into ski_areas by assemble.py)
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only
from common import OSM, WORK, duck, write_parquet  # noqa: E402

DIFFS = ["novice", "easy", "intermediate", "advanced", "expert", "freeride", "extreme"]

# Local colour and name a skier sees, by run convention. Colours checked against the most common `color`
# OpenSkiMap gives each convention and difficulty.
LOCAL = {
    "north_america": {"novice": ("green", "Green circle (beginner area)"), "easy": ("green", "Green circle"),
                      "intermediate": ("blue", "Blue square"), "advanced": ("black", "Black diamond"),
                      "expert": ("black", "Double black diamond"), "freeride": ("orange", "Off-piste"),
                      "extreme": ("orange", "Extreme")},
    "europe": {"novice": ("green", "Green"), "easy": ("blue", "Blue"), "intermediate": ("red", "Red"),
               "advanced": ("black", "Black"), "expert": ("black", "Black (expert)"),
               "freeride": ("orange", "Ski route or freeride"), "extreme": ("orange", "Extreme")},
    "japan": {"novice": ("green", "Green (beginner)"), "easy": ("green", "Green"), "intermediate": ("red", "Red"),
              "advanced": ("black", "Black"), "expert": ("black", "Black (expert)"),
              "freeride": ("orange", "Off-piste"), "extreme": ("orange", "Extreme")},
}
LIFT_GROUP = {
    "chair_lift": "chair", "gondola": "gondola", "mixed_lift": "gondola", "cable_car": "cable_car",
    "funicular": "train", "railway": "train",
    "t-bar": "surface", "j-bar": "surface", "platter": "surface", "drag_lift": "surface", "rope_tow": "surface",
    "magic_carpet": "carpet",
}
LIFT_GROUPS = ["chair", "gondola", "cable_car", "surface", "carpet", "train"]


def main():
    con = duck()
    W = str(WORK)
    con.execute(f"CREATE VIEW areas AS SELECT * FROM '{W}/areas_base.parquet'")
    # country names in the run and lift CSVs -> ISO2, from the ski area places
    con.execute(f"""
        CREATE TABLE cname AS SELECT DISTINCT country_name, country FROM '{W}/areas_base.parquet'
        WHERE country_name IS NOT NULL QUALIFY row_number() OVER (PARTITION BY country_name ORDER BY country) = 1""")
    con.register("dc", pd.DataFrame(
        [(c, d, *LOCAL[c][d]) for c in LOCAL for d in DIFFS],
        columns=["convention", "difficulty", "local_colour", "local_name"]))
    con.execute("CREATE TABLE difficulty_colors AS SELECT * FROM dc")
    con.register("lg", pd.DataFrame(list(LIFT_GROUP.items()), columns=["lift_type", "lift_group"]))
    con.execute("CREATE TABLE lift_group AS SELECT * FROM lg")

    con.execute(f"""
    CREATE TABLE runs AS
    WITH c AS (SELECT * FROM read_csv('{OSM}/runs.csv', all_varchar=true))
    SELECT
      c.id AS run_id, nullif(c.name, '') AS name, nullif(c.ref, '') AS ref,
      string_split(c.ski_area_ids, ';') AS area_ids,
      string_split(c.ski_area_ids, ';')[1] AS area_id,
      c.ski_area_names AS area_names,
      cn.country, c.regions AS admin_region,
      c.difficulty, c.difficulty_convention AS convention, d.local_colour, d.local_name,
      c.color AS osm_colour, string_split(c.uses, ';') AS uses,
      c.uses LIKE '%downhill%' AS is_downhill, c.uses LIKE '%snow_park%' AS is_park,
      c.lit = 'yes' AS lit, c.gladed = 'yes' AS gladed, c.patrolled = 'yes' AS patrolled,
      nullif(c.grooming, '') AS grooming, c.oneway = 'yes' AS oneway,
      g.status, g.snowmaking,
      c.geometry AS geom_type,
      try_cast(c.inclined_length_m AS DOUBLE) AS length_m,
      g.horizontal_m,
      try_cast(c.descent_m AS DOUBLE) AS descent_m,
      try_cast(c.ascent_m AS DOUBLE) AS ascent_m,
      round(try_cast(c."average_pitch_%" AS DOUBLE) * 100, 1) AS avg_pitch_pct,
      round(try_cast(c."max_pitch_%" AS DOUBLE) * 100, 1) AS max_pitch_pct,
      round(degrees(atan(try_cast(c."average_pitch_%" AS DOUBLE))), 1) AS avg_pitch_deg,
      try_cast(c.min_elevation_m AS DOUBLE) AS bottom_m, try_cast(c.max_elevation_m AS DOUBLE) AS top_m,
      g.top_lon, g.top_lat, g.bottom_lon, g.bottom_lat,
      try_cast(c.lat AS DOUBLE) AS lat, try_cast(c.lng AS DOUBLE) AS lon,
      g.aspect_n_m, g.aspect_ne_m, g.aspect_e_m, g.aspect_se_m, g.aspect_s_m, g.aspect_sw_m, g.aspect_w_m, g.aspect_nw_m,
      c.wikidata_id AS wikidata
    FROM c
    LEFT JOIN cname cn ON cn.country_name = c.countries
    LEFT JOIN difficulty_colors d ON d.convention = c.difficulty_convention AND d.difficulty = c.difficulty
    LEFT JOIN '{W}/run_geom.parquet' g ON g.run_id = c.id
    WHERE c.uses LIKE '%downhill%' OR c.uses LIKE '%snow_park%'
    """)
    con.execute("""
    ALTER TABLE runs ADD COLUMN real_descent BOOLEAN;
    -- a run you ski down: not a connection or uphill track, at least 50 m of descent, more down than up
    UPDATE runs SET real_descent = is_downhill AND NOT list_contains(uses, 'connection')
        AND coalesce(name, '') NOT ILIKE '%uphill%' AND descent_m >= 50 AND descent_m >= coalesce(ascent_m, 0);
    ALTER TABLE runs ADD COLUMN pitch_ok BOOLEAN;
    -- the run's own descent has to back up its average pitch (catches DEM spikes such as 67% on a 2 m descent)
    UPDATE runs SET pitch_ok = descent_m >= 0.5 * length_m * sin(atan(avg_pitch_pct / 100));
    ALTER TABLE runs ADD COLUMN aspect VARCHAR;
    UPDATE runs SET aspect = CASE greatest(aspect_n_m, aspect_ne_m, aspect_e_m, aspect_se_m, aspect_s_m, aspect_sw_m, aspect_w_m, aspect_nw_m)
        WHEN 0 THEN NULL WHEN aspect_n_m THEN 'N' WHEN aspect_ne_m THEN 'NE' WHEN aspect_e_m THEN 'E' WHEN aspect_se_m THEN 'SE'
        WHEN aspect_s_m THEN 'S' WHEN aspect_sw_m THEN 'SW' WHEN aspect_w_m THEN 'W' ELSE 'NW' END;
    """)

    con.execute(f"""
    CREATE TABLE lifts AS
    WITH c AS (SELECT * FROM read_csv('{OSM}/lifts.csv', all_varchar=true))
    SELECT c.id AS lift_id, nullif(c.name, '') AS name, nullif(c.ref, '') AS ref, c.lift_type,
      coalesce(lg.lift_group, 'other') AS lift_group, c.status,
      string_split(c.ski_area_ids, ';') AS area_ids, string_split(c.ski_area_ids, ';')[1] AS area_id,
      c.ski_area_names AS area_names, cn.country, c.regions AS admin_region,
      try_cast(c.inclined_length_m AS DOUBLE) AS length_m, try_cast(c.vertical_m AS DOUBLE) AS vertical_m,
      try_cast(c.capacity AS DOUBLE) AS capacity_per_hour, try_cast(c.occupancy AS INT) AS occupancy,
      c.detachable = 'yes' AS detachable, c.bubble = 'yes' AS bubble, c.heating = 'yes' AS heating,
      try_cast(c.duration_sec AS DOUBLE) AS duration_sec, try_cast(c.speed_m_per_s AS DOUBLE) AS speed_m_per_s,
      round(try_cast(c."overall_pitch_%" AS DOUBLE) * 100, 1) AS pitch_pct,
      g.bottom_lon, g.bottom_lat, g.bottom_m, g.top_lon, g.top_lat, g.top_m,
      try_cast(c.lat AS DOUBLE) AS lat, try_cast(c.lng AS DOUBLE) AS lon
    FROM c
    LEFT JOIN cname cn ON cn.country_name = c.countries
    LEFT JOIN lift_group lg ON lg.lift_type = c.lift_type
    LEFT JOIN '{W}/lift_geom.parquet' g ON g.lift_id = c.id
    """)

    # ---- per-area statistics (a run or lift that belongs to several areas counts in each) ----
    con.execute("""
    CREATE TABLE ra AS SELECT r.*, unnest(r.area_ids) AS aid FROM runs r
    WHERE r.area_ids IS NOT NULL AND coalesce(r.status, 'operating') = 'operating';
    CREATE TABLE la AS SELECT l.*, unnest(l.area_ids) AS aid FROM lifts l
    WHERE l.area_ids IS NOT NULL AND l.status = 'operating';
    """)
    kmcols = ",\n".join(
        f"round(sum(length_m) FILTER (WHERE is_downhill AND difficulty = '{d}') / 1000, 2) AS km_{d},"
        f" count(*) FILTER (WHERE is_downhill AND difficulty = '{d}') AS n_{d}" for d in DIFFS)
    aspects = ["n", "ne", "e", "se", "s", "sw", "w", "nw"]
    asum = " + ".join(f"coalesce(sum(aspect_{a}_m) FILTER (WHERE is_downhill), 0)" for a in aspects)
    acols = ",\n".join(
        f"round(sum(aspect_{a}_m) FILTER (WHERE is_downhill) / nullif({asum}, 0), 3) AS aspect_{a}" for a in aspects)
    con.execute(f"""
    CREATE TABLE run_stats AS SELECT aid AS area_id,
      round(sum(length_m) FILTER (WHERE is_downhill) / 1000, 2) AS run_km,
      count(*) FILTER (WHERE is_downhill) AS n_runs,
      round(sum(length_m) FILTER (WHERE is_downhill AND difficulty IS NULL) / 1000, 2) AS km_unknown,
      count(*) FILTER (WHERE is_downhill AND difficulty IS NULL) AS n_unknown,
      {kmcols},
      count(*) FILTER (WHERE is_park) AS n_park,
      round(coalesce(sum(length_m) FILTER (WHERE is_downhill AND lit), 0) / 1000, 2) AS lit_km,
      count(*) FILTER (WHERE is_downhill AND lit) AS n_lit,
      count(*) FILTER (WHERE is_downhill AND snowmaking) AS n_snowmaking,
      arg_max(run_id, length_m) FILTER (WHERE real_descent) AS longest_run_id,
      max(length_m) FILTER (WHERE real_descent) AS longest_run_m,
      arg_max(run_id, descent_m) FILTER (WHERE is_downhill) AS biggest_descent_run_id,
      max(descent_m) FILTER (WHERE is_downhill) AS biggest_descent_m,
      arg_max(run_id, avg_pitch_pct) FILTER (WHERE is_downhill AND length_m >= 300 AND pitch_ok) AS steepest_run_id,
      max(avg_pitch_pct) FILTER (WHERE is_downhill AND length_m >= 300 AND pitch_ok) AS steepest_run_pitch_pct,
      round(({asum}) / 1000, 2) AS aspect_km,
      {acols}
    FROM ra GROUP BY aid
    """)
    gcols = ",\n".join(f"count(*) FILTER (WHERE lift_group = '{g}') AS lifts_{g}" for g in LIFT_GROUPS)
    con.execute(f"""
    CREATE TABLE lift_stats AS SELECT aid AS area_id, count(*) AS n_lifts, {gcols},
      count(*) FILTER (WHERE lift_group = 'other') AS lifts_other,
      round(sum(length_m) / 1000, 2) AS lift_km,
      arg_max(lift_id, length_m) AS longest_lift_id, max(length_m) AS longest_lift_m,
      sum(capacity_per_hour) AS capacity_per_hour_tagged, count(capacity_per_hour) AS lifts_with_capacity
    FROM la GROUP BY aid
    """)

    # base, mid and summit points from the 3D geometry of each area's operating downhill runs and lifts
    con.execute(f"""
    CREATE TABLE pts AS
      SELECT aid AS area_id, bottom_lon AS lon, bottom_lat AS lat, bottom_m AS elev_m FROM ra WHERE is_downhill AND bottom_m IS NOT NULL AND bottom_lon IS NOT NULL
      UNION ALL SELECT aid, top_lon, top_lat, top_m FROM ra WHERE is_downhill AND top_m IS NOT NULL AND top_lon IS NOT NULL
      UNION ALL SELECT aid, bottom_lon, bottom_lat, bottom_m FROM la WHERE bottom_m IS NOT NULL
      UNION ALL SELECT aid, top_lon, top_lat, top_m FROM la WHERE top_m IS NOT NULL
      UNION ALL SELECT ra.aid, p.lon, p.lat, p.elev_m FROM ra JOIN '{W}/run_points.parquet' p USING (run_id)
        WHERE ra.is_downhill AND p.elev_m IS NOT NULL;
    CREATE TABLE points AS
    WITH b AS (
      SELECT area_id, min(elev_m) AS base_m, max(elev_m) AS summit_m,
        arg_min(lon, elev_m) AS base_lon, arg_min(lat, elev_m) AS base_lat,
        arg_max(lon, elev_m) AS summit_lon, arg_max(lat, elev_m) AS summit_lat
      FROM pts GROUP BY area_id)
    SELECT b.*, (b.base_m + b.summit_m) / 2 AS mid_target,
      arg_min(p.lon, abs(p.elev_m - (b.base_m + b.summit_m) / 2)) AS mid_lon,
      arg_min(p.lat, abs(p.elev_m - (b.base_m + b.summit_m) / 2)) AS mid_lat,
      arg_min(p.elev_m, abs(p.elev_m - (b.base_m + b.summit_m) / 2)) AS mid_m
    FROM b JOIN pts p USING (area_id) GROUP BY ALL
    """)
    con.execute(f"""
    COPY (SELECT a.area_id, rs.* EXCLUDE (area_id), ls.* EXCLUDE (area_id),
            round(p.base_m, 1) AS geo_base_m, round(p.summit_m, 1) AS geo_summit_m,
            p.base_lon, p.base_lat, p.mid_lon, p.mid_lat, round(p.mid_m, 1) AS mid_m, p.summit_lon, p.summit_lat
          FROM areas a LEFT JOIN run_stats rs USING (area_id) LEFT JOIN lift_stats ls USING (area_id)
          LEFT JOIN points p USING (area_id))
    TO '{W}/area_stats.parquet' (FORMAT parquet)
    """)

    # ---- helper tables ----
    kept = "SELECT area_id FROM areas WHERE NOT is_lost"
    con.execute(f"""
    CREATE TABLE lift_mix_country AS
    WITH l AS (SELECT DISTINCT la.lift_id, la.lift_group, la.length_m, a.country
               FROM la JOIN areas a ON a.area_id = la.aid WHERE NOT a.is_lost)
    SELECT country, lift_group, count(*) AS n_lifts, round(sum(length_m) / 1000, 1) AS lift_km,
      round(count(*) / sum(count(*)) OVER (PARTITION BY country), 4) AS share_of_lifts,
      (sum(count(*)) OVER (PARTITION BY country))::BIGINT AS country_lifts
    FROM l GROUP BY country, lift_group ORDER BY country, n_lifts DESC
    """)
    con.execute(f"""
    CREATE TABLE pr AS SELECT DISTINCT r.run_id, r.convention, r.difficulty, r.avg_pitch_pct, r.avg_pitch_deg
    FROM runs r WHERE r.is_downhill AND r.length_m >= 300 AND r.avg_pitch_pct IS NOT NULL AND r.pitch_ok
      AND r.difficulty IS NOT NULL AND coalesce(r.status, 'operating') = 'operating'
      AND r.area_id IN ({kept});
    CREATE TABLE pitch_by_difficulty AS
    SELECT pr.convention, pr.difficulty, d.local_colour, d.local_name, count(*) AS n_runs,
      round(quantile_cont(avg_pitch_pct, 0.10), 1) AS p10_pct, round(quantile_cont(avg_pitch_pct, 0.25), 1) AS p25_pct,
      round(median(avg_pitch_pct), 1) AS median_pct, round(quantile_cont(avg_pitch_pct, 0.75), 1) AS p75_pct,
      round(quantile_cont(avg_pitch_pct, 0.90), 1) AS p90_pct, round(avg(avg_pitch_pct), 1) AS mean_pct,
      round(median(avg_pitch_deg), 1) AS median_deg,
      list_position({DIFFS}, pr.difficulty) AS difficulty_rank
    FROM pr LEFT JOIN difficulty_colors d USING (convention, difficulty)
    GROUP BY pr.convention, pr.difficulty, d.local_colour, d.local_name ORDER BY convention, difficulty_rank;
    CREATE TABLE pitch_hist AS
    SELECT convention, difficulty, floor(least(avg_pitch_pct, 99.9) / 2.5) * 2.5 AS bin_lo_pct, count(*) AS n_runs,
      round(count(*) / sum(count(*)) OVER (PARTITION BY convention, difficulty), 4) AS share
    FROM pr GROUP BY convention, difficulty, bin_lo_pct ORDER BY 1, 2, 3;
    """)

    # ---- run profiles: each area's longest and steepest run, plus hall of fame runs ----
    con.execute(f"""
    CREATE TABLE notable AS
    WITH s AS (SELECT area_id, longest_run_id, steepest_run_id, biggest_descent_run_id
               FROM '{W}/area_stats.parquet' JOIN areas USING (area_id) WHERE NOT is_lost),
    live AS (SELECT * FROM runs WHERE is_downhill AND coalesce(status, 'operating') = 'operating'
             AND area_id IN ({kept}))
    SELECT run_id, string_agg(DISTINCT why, ';' ORDER BY why) AS profile_reason FROM (
      SELECT longest_run_id AS run_id, 'area longest' AS why FROM s
      UNION ALL SELECT steepest_run_id, 'area steepest' FROM s
      UNION ALL SELECT biggest_descent_run_id, 'area biggest descent' FROM s
      UNION ALL (SELECT run_id, 'hall of fame longest' FROM live WHERE real_descent ORDER BY length_m DESC NULLS LAST LIMIT 50)
      UNION ALL (SELECT run_id, 'hall of fame descent' FROM live WHERE real_descent ORDER BY descent_m DESC NULLS LAST LIMIT 50)
      UNION ALL (SELECT run_id, 'hall of fame steepest long run' FROM live WHERE length_m >= 500 AND pitch_ok
                 ORDER BY avg_pitch_pct DESC NULLS LAST LIMIT 50)
    ) WHERE run_id IS NOT NULL GROUP BY run_id
    """)
    con.execute("ALTER TABLE runs ADD COLUMN profile_reason VARCHAR")
    con.execute("UPDATE runs SET profile_reason = n.profile_reason FROM notable n WHERE n.run_id = runs.run_id")
    con.execute(f"""
    CREATE TABLE run_profiles AS
    WITH g AS (SELECT run_id, profile_heights AS h, profile_step_m AS step
               FROM '{W}/run_geom.parquet' JOIN notable USING (run_id) WHERE len(profile_heights) >= 2),
    o AS (SELECT run_id, step, CASE WHEN h[1] < h[-1] THEN list_reverse(h) ELSE h END AS h FROM g)
    SELECT run_id, i - 1 AS seq, round((i - 1) * step, 1) AS distance_m, h[i] AS elev_m
    FROM o, range(1, len(h) + 1) t(i) ORDER BY run_id, seq
    """)

    for name in ["runs", "lifts", "difficulty_colors", "pitch_by_difficulty", "pitch_hist", "lift_mix_country",
                 "run_profiles"]:
        df = con.execute(f"SELECT * FROM {name}").df()
        write_parquet(df, name)


if __name__ == "__main__":
    main()
