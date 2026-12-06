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


# 1. NH November 2026: 12th lowest of 61
m = q(f"SELECT * FROM '{T}/nh_snow_month.parquet' WHERE region='nh' AND year=2026 AND month=11")
if len(m):
    r = m.iloc[0]
    check("NH Nov 2026 rank", int(r.rank_low) == 12 and int(r.n_seasons) == 61,
          f"{r.extent_km2/1e6:.2f} million km2, rank {r.rank_low} lowest of {r.n_seasons}")

# 2. Weissfluhjoch ERA5-Land cell (46.8 N, 9.8 E) on 28 Nov 2026: about 0.46 m against a median of 0.53 m
c = q(f"""SELECT d.depth_cm, c.p50 FROM read_parquet('{T}/cell_daily/*.parquet') d
          JOIN '{T}/cell_climatology.parquet' c ON c.era5_cell = d.era5_cell AND c.dos = d.dos AND c.measure = 'depth'
          WHERE d.era5_cell = '468_98' AND d.date = DATE '2026-11-28'""")
if len(c):
    check("Weissfluhjoch cell 28 Nov", abs(c.depth_cm[0] - 46) <= 3 and abs(c.p50[0] - 53) <= 6,
          f"{c.depth_cm[0]:.1f} cm against a 1991-2020 median of {c.p50[0]:.1f} cm (research: 46 vs 53)")
n = q(f"SELECT * FROM '{T}/cell_now.parquet' WHERE era5_cell = '468_98'")
if len(n):
    r = n.iloc[0]
    print(f"     Weissfluhjoch cell now: {r.as_of} {r.depth_cm:.0f} cm, median {r['median']:.0f}, "
          f"percentile {r.percentile:.0f}, analogs {[a['season'] for a in r.analogs]}")

# 3. Stations: SLF Weissfluhjoch, Kutchan, Sonnblick, Hakuba now
s = q(f"""SELECT s.name, n.as_of, n.depth_cm, n.median, n.percentile, n.n_seasons
          FROM '{T}/station_now/global.parquet' n JOIN '{T}/stations/global.parquet' s USING (station_id)
          WHERE n.station_id IN ('slf:5WJ0', 'jma:47433', 'jma:0396', 'geosphere:213', 'meteoswiss:SAE', 'meteoswiss:DAV')""")
for _, r in s.iterrows():
    print(f"     {r['name']}: {r.as_of} {r.depth_cm} cm, median {r['median']}, percentile {r.percentile}, n {r.n_seasons}")
w = s[s["name"] == "Weissfluhjoch"]
check("SLF Weissfluhjoch present", len(w) == 1 and 40 <= w.depth_cm.iloc[0] <= 80, "58 cm on 29 Nov per research")
k = s[s["name"].str.startswith("Kutchan")]
check("Kutchan present", len(k) == 1, "JMA Kutchan in station_now")
so = s[s["name"] == "Sonnblick"]
check("Sonnblick 3 Dec", len(so) == 1 and abs(so.depth_cm.iloc[0] - 38) <= 2, "38 cm on 3 Dec per research")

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

sys.exit(1 if fails else 0)
