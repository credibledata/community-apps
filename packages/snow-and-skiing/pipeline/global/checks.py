"""Sanity checks for the global builder's tables. Prints, and exits non-zero on a failed check."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck  # noqa: E402

con = duck()
T = str(TABLES)
fails = []


def q(sql):
    return con.execute(sql).df()


def check(name, ok, detail):
    print(("ok   " if ok else "FAIL ") + name + ": " + detail)
    if not ok:
        fails.append(name)


# Checks of structure and plausible ranges, never of one day's value: live readings move with every storm, so a check
# pinned to a researched day would fail the refresh within days. Dated values are checked only against fixed history.
import datetime as _dt
TODAY = _dt.date.today()

# 1. Rutgers snow cover: every month ranked within its seasons
m = q(f"SELECT count(*) n, min(n_seasons) ns, sum((rank_low < 1 OR rank_low > n_seasons)::INT) bad FROM '{T}/nh_snow_month.parquet' WHERE region = 'nh'")
r = m.iloc[0]
check("NH snow cover months", r.n > 0 and r.ns >= 50 and r.bad == 0, f"{r.n} months, at least {r.ns} seasons each, {r.bad} ranks out of range")

# 2. ERA5-Land cells: the Weissfluhjoch cell (46.8 N, 9.8 E) present with plausible depths and a normal
c = q(f"""SELECT count(*) n, max(d.date) d1, min(d.depth_cm) lo, max(d.depth_cm) hi FROM read_parquet('{T}/cell_daily/*.parquet') d
          WHERE d.era5_cell = '468_98' AND d.date >= DATE '{TODAY - _dt.timedelta(days=60)}'""").iloc[0]
check("Weissfluhjoch cell", c.n >= 30 and 0 <= (c.lo if c.lo == c.lo else 0) and (c.hi if c.hi == c.hi else 0) <= 1000,
      f"{c.n} days in the last 60, latest {c.d1}, depth {c.lo} to {c.hi} cm")
n = q(f"SELECT * FROM '{T}/cell_now.parquet' WHERE era5_cell = '468_98'")
if len(n):
    r = n.iloc[0]
    print(f"     Weissfluhjoch cell now: {r.as_of} {r.depth_cm:.0f} cm, median {r['median']:.0f}, "
          f"percentile {r.percentile:.0f}, analogs {[a['season'] for a in r.analogs]}")

# 3. Stations: the famous ones report, recently, within plausible depths
s = q(f"""SELECT s.name, n.as_of, n.depth_cm, n.median, n.percentile, n.n_seasons
          FROM '{T}/station_now/global.parquet' n JOIN '{T}/stations/global.parquet' s USING (station_id)
          WHERE n.station_id IN ('slf:5WJ0', 'jma:47433', 'jma:0396', 'geosphere:213', 'meteoswiss:SAE', 'meteoswiss:DAV')""")
for _, r in s.iterrows():
    print(f"     {r['name']}: {r.as_of} {r.depth_cm} cm, median {r['median']}, percentile {r.percentile}, n {r.n_seasons}")
for label, match, days in (("SLF Weissfluhjoch", s["name"] == "Weissfluhjoch", 10), ("Kutchan", s["name"].str.startswith("Kutchan"), 10),
                           ("Sonnblick", s["name"] == "Sonnblick", 10)):
    one = s[match]
    ok = len(one) == 1 and (TODAY - one.as_of.iloc[0].date()).days <= days and (one.depth_cm.iloc[0] != one.depth_cm.iloc[0] or 0 <= one.depth_cm.iloc[0] <= 1500)
    check(f"{label} reporting", ok, f"{len(one)} row, as of {one.as_of.iloc[0] if len(one) else None}, depth within 0 to 1,500 cm, reading at most {days} days old")
g = q(f"SELECT count(*) n, sum((depth_cm < 0 OR depth_cm > 1500)::INT) bad, max(as_of) d1 FROM '{T}/station_now/global.parquet'").iloc[0]
check("station_now/global ranges", g.n > 100 and g.bad == 0 and (TODAY - g.d1.date()).days <= 7, f"{g.n} stations, {g.bad} depths out of range, newest {g.d1}")

# 4. Records: Säntis deepest about 800 cm
r = q(f"SELECT value FROM '{T}/records/global.parquet' WHERE station_id='meteoswiss:SAE' AND record_type='depth' AND rank=1")
check("Säntis deepest snow", len(r) == 1 and 780 <= r.value[0] <= 820, f"{r.value[0] if len(r) else None} cm (research: 815 max raw)")

# 5. Completeness and nulls
z = q(f"""SELECT count(*) n, count(depth_cm) nd, min(date) d0, max(date) d1, count(DISTINCT era5_cell) cells
          FROM read_parquet('{T}/cell_daily/*.parquet')""").iloc[0]
check("cell_daily coverage", z.cells >= 4500 and str(z.d0)[:10] == "1950-01-01", f"{z.n:,} rows, {z.cells} cells, {z.d0} to {z.d1}")

# 6. Data runs through
print("data runs through:")
for name, sql in {
    "Rutgers weekly": f"SELECT max(week_end) FROM '{T}/nh_snow_week.parquet'",
    "ERA5-Land depth": f"SELECT max(date) FROM read_parquet('{T}/cell_daily/*.parquet') WHERE depth_cm IS NOT NULL",
    "ERA5 snowfall": f"SELECT max(date) FROM read_parquet('{T}/cell_daily/*.parquet') WHERE snowfall_cm IS NOT NULL",
    "IMS": f"SELECT max(date) FROM '{T}/ims_area.parquet'",
}.items():
    print(f"     {name}: {con.execute(sql).fetchone()[0]}")
for src in ("meteoswiss", "slf", "meteofrance", "geosphere", "snowgrid", "dwd", "jma"):
    p = TABLES / "station_daily" / f"{src}.parquet"
    if p.exists():
        print(f"     {src}: {con.execute(f'SELECT max(date) FROM read_parquet(?)', [str(p)]).fetchone()[0]}")

# 7. The gate: no area page may hold the raw-cell path 'era5' once the gate has run (tooling/refresh.sh sets
# SNOWLINE_UNGATED=1 only for --no-mountain, which never writes). The pages are the model's, built into SNOWLINE_PAGES
# (default data-local/work/pages, the last write's)
import os
P = Path(os.environ.get("SNOWLINE_PAGES", TABLES.parent / "work" / "pages"))
if os.environ.get("SNOWLINE_UNGATED") != "1" and (P / "area_driver.parquet").exists():
    for t in ("area_driver", "area_now"):
        k = con.execute(f"SELECT count(*) FROM '{P}/{t}.parquet' WHERE snow_source = 'era5'").fetchone()[0]
        check(f"{t} gated", k == 0, f"{k} rows on the raw-cell path 'era5'")
a = q(f"SELECT count(*) n, sum((as_of > current_date)::INT) future FROM '{P}/area_now.parquet'").iloc[0] if (P / "area_now.parquet").exists() else None
if a is not None:
    check("area_now dates", a.n >= 4000 and a.future == 0, f"{a.n} areas, {a.future} dated in the future")

sys.exit(1 if fails else 0)
