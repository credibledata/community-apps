"""Sanity checks for the na tables: row counts, date ranges, and famous stations. Prints, and exits non-zero on a failed
check (an empty or missing table, a stale feed, a famous station gone)."""
from __future__ import annotations

import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import TABLES, duck  # noqa: E402

CHECK = {
    "Alta (COOP)": "ghcnd:USC00420072",
    "Snowbird (SNOTEL, next to Alta)": "snotel:766:UT:SNTL",
    "Brighton (SNOTEL)": "snotel:366:UT:SNTL",
    "Berthoud Summit (SNOTEL)": "snotel:335:CO:SNTL",
    "Tahoe City (COOP)": "ghcnd:USC00048758",
    "Mount Washington (NWS)": "ghcnd:USW00014755",
    "Whistler Roundhouse (ECCC)": "eccc:1108906",
}


FAILS = []


def check(name, ok, detail):
    print(("ok   " if ok else "FAIL ") + name + ": " + detail)
    if not ok:
        FAILS.append(name)


def main():
    con = duck()
    t = TABLES
    today = dt.date.today()
    print("== tables")
    for name, sql in [
        ("stations/na", f"SELECT count(*), min(first_date), max(last_date) FROM '{t}/stations/na.parquet'"),
        *[(f"station_daily/{s}", f"SELECT count(*), min(date), max(date) FROM '{t}/station_daily/{s}.parquet'")
          for s in ("snotel", "ghcnd", "eccc", "bc_pillow", "canswe")],
        ("station_season/na", f"SELECT count(*), min(season), max(season) FROM '{t}/station_season/na.parquet'"),
        ("station_climatology/na", f"SELECT count(*), count(DISTINCT station_id), NULL FROM '{t}/station_climatology/na.parquet'"),
        ("station_now/na", f"SELECT count(*), min(as_of), max(as_of) FROM '{t}/station_now/na.parquet'"),
        ("station_weekly_odds/na", f"SELECT count(*), count(DISTINCT station_id), NULL FROM '{t}/station_weekly_odds/na.parquet'"),
        ("records/na", f"SELECT count(*), min(date), max(date) FROM '{t}/records/na.parquet'"),
        ("april1_courses", f"SELECT count(*), min(year), max(year) FROM '{t}/april1_courses.parquet'"),
        ("noaa_normals", f"SELECT count(*), NULL, NULL FROM '{t}/noaa_normals.parquet'"),
        ("region_early_vs_april", f"SELECT count(*), NULL, NULL FROM '{t}/region_early_vs_april.parquet'"),
        ("ua_swe_area_daily", f"SELECT count(*), min(date), max(date) FROM '{t}/ua_swe_area_daily.parquet'"),
        ("nohrsc_area_daily", f"SELECT count(*), min(date), max(date) FROM '{t}/nohrsc_area_daily.parquet'"),
    ]:
        try:
            row = con.execute(sql).fetchone()
            check(name, row[0] > 0, f"{row}")
        except Exception as e:  # a table missing
            check(name, False, f"missing ({str(e)[:60]})")
    # the daily feeds are fresh: SNOTEL publishes the next morning, GHCN-Daily within about a week
    for name, sql, days in (("SNOTEL now", f"SELECT max(as_of) FROM '{t}/station_now/na.parquet' WHERE station_id LIKE 'snotel:%'", 4),
                            ("GHCN-Daily", f"SELECT max(date) FROM '{t}/station_daily/ghcnd.parquet'", 14)):
        d = con.execute(sql).fetchone()[0]
        check(f"{name} fresh", d is not None and (today - (d.date() if hasattr(d, "date") else d)).days <= days, f"newest {d}, at most {days} days old")
    snow = con.execute(f"SELECT count(*) FROM '{t}/station_now/na.parquet' WHERE station_id = 'snotel:766:UT:SNTL'").fetchone()[0]
    check("Snowbird reporting", snow == 1, f"{snow} row in station_now")
    print("== famous stations")
    for label, sid in CHECK.items():
        now = con.execute(f"""SELECT as_of, measure, swe_mm, depth_cm, median, pct_of_median, percentile, n_seasons, last_season_value,
                                     list_transform(analogs, lambda a: a.season) FROM '{t}/station_now/na.parquet' WHERE station_id = ?""", [sid]).fetchall()
        sea = con.execute(f"""SELECT season, complete, round(peak_swe_mm), round(peak_depth_cm), melt_out, round(total_snowfall_cm)
                              FROM '{t}/station_season/na.parquet' WHERE station_id = ? ORDER BY season DESC LIMIT 4""", [sid]).fetchall()
        peaks = con.execute(f"""SELECT count(*) FILTER (WHERE complete), round(median(coalesce(peak_swe_mm, peak_depth_cm)) FILTER (WHERE complete AND season BETWEEN 1991 AND 2020)),
                                       arg_max(season, coalesce(peak_swe_mm, peak_depth_cm)) FILTER (WHERE complete), round(max(coalesce(peak_swe_mm, peak_depth_cm)) FILTER (WHERE complete))
                                FROM '{t}/station_season/na.parquet' WHERE station_id = ?""", [sid]).fetchone()
        rec = con.execute(f"""SELECT record_type, value, date FROM '{t}/records/na.parquet' WHERE station_id = ? AND rank = 1""", [sid]).fetchall()
        print(f"\n{label} [{sid}]")
        print("  now:", now)
        print("  complete seasons, median peak 1991-2020, biggest season, its peak:", peaks)
        print("  last seasons:", sea)
        print("  records:", rec)


if __name__ == "__main__":
    main()
    sys.exit(1 if FAILS else 0)
