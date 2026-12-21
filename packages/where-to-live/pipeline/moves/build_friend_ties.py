"""Meta Social Connectedness Index, US county to county (snapshot 2025-12-26 to 2026-01-25): each county's 50
strongest friendship ties to other counties, and how much stronger each tie is than its distance predicts.

    python -I pipeline/moves/build_friend_ties.py
writes data-local/tables/friend_ties.parquet

The 245 MB pair file is read by DuckDB straight from disk, never loaded whole into pandas. It already uses the
master's codes for Connecticut (the 9 planning regions) and Alaska (02063, 02066), so no county is translated. Rows
whose either end is outside the master list (Puerto Rico 72xxx and island areas 60/66/69/78) are dropped.

relative_to_distance: for each county, one straight line is fitted through all of its ties to every other master
county, log of scaled_sci against log of miles between the two counties' internal points (pairs under 10 mi count as
10 mi). The line is that county's typical tie at each distance. relative_to_distance is the actual tie divided by the
line's value at that pair's distance: 1 is typical for that county at that distance, 10 is ten times stronger. Each
county gets its own line because ties fall off with distance at different rates: a big metro's ties reach far, a
rural county's stay close, and one national line made every big-city neighbour look weak. Because the 50 strongest
ties sit above the line almost by definition, values above 1 are normal here; the unexpected ties are the largest.
Alaska and Hawaii are left out of the lines and their pairs get no value (null): their ties are either a few dozen
or a few thousand miles long, and one straight line through that gap predicted local ties 100 times too strong.
"""
import pathlib, sys, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/sci"
TABLES = PKG / "data-local/tables"
MASTER = TABLES / "counties.parquet"
OUT = TABLES / "friend_ties.parquet"
URL = ("https://data.humdata.org/dataset/e9988552-74e4-4ff4-943f-c782ac8bca87/resource/"
       "97dc352f-c9c5-47d6-a6ef-88709e14006c/download/us_counties.csv")
TOP_N = 50

RAW.mkdir(parents=True, exist_ok=True)
src = RAW / "us_counties.csv"
if not src.exists():
    req = urllib.request.Request(URL, headers={"User-Agent": "community-apps-where-to-live"})
    with urllib.request.urlopen(req, timeout=600) as r, open(src, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)

con = duckdb.connect()
con.execute(f"CREATE TABLE master AS SELECT fips, lat, lon FROM '{MASTER}'")
con.execute(f"""
CREATE TABLE pairs AS
SELECT *, ln(greatest(dist_mi, 10)) AS x, ln(scaled_sci) AS y FROM (
  SELECT s.user_region AS fips, s.friend_region AS friend_fips, s.scaled_sci,
         -- great-circle miles between the two internal points (earth radius 3958.8 mi)
         2 * 3958.8 * asin(sqrt(
             pow(sin(radians(b.lat - a.lat) / 2), 2)
             + cos(radians(a.lat)) * cos(radians(b.lat)) * pow(sin(radians(b.lon - a.lon) / 2), 2))) AS dist_mi
  FROM read_csv('{src}', header=true,
                types={{'user_region': 'VARCHAR', 'friend_region': 'VARCHAR', 'scaled_sci': 'BIGINT'}}) s
  JOIN master a ON a.fips = s.user_region
  JOIN master b ON b.fips = s.friend_region
  WHERE s.user_region <> s.friend_region AND s.user_country = 'US' AND s.friend_country = 'US'
)
""")
con.execute("""
CREATE TABLE line AS
SELECT fips, regr_intercept(y, x) AS a, regr_slope(y, x) AS b, regr_r2(y, x) AS r2, count(*) AS n
FROM pairs
WHERE substr(fips, 1, 2) NOT IN ('02', '15') AND substr(friend_fips, 1, 2) NOT IN ('02', '15')
GROUP BY 1
""")

con.execute(f"""
COPY (
  SELECT fips, friend_fips, scaled_sci, rank, round(dist_mi, 1) AS dist_mi,
         CASE WHEN substr(friend_fips, 1, 2) NOT IN ('02', '15')
              THEN round(scaled_sci / exp(a + b * x), 2) END AS relative_to_distance
  FROM (
    SELECT p.*, l.a, l.b,
           row_number() OVER (PARTITION BY p.fips ORDER BY p.scaled_sci DESC, p.friend_fips) AS rank
    FROM pairs p LEFT JOIN line l USING (fips)
  ) WHERE rank <= {TOP_N}
  ORDER BY fips, rank
) TO '{OUT}' (FORMAT parquet)
""")

src_regions = con.execute(f"SELECT count(DISTINCT user_region) FROM read_csv('{src}', header=true, types={{'user_region': 'VARCHAR'}})").fetchone()[0]
n_pairs = con.execute("SELECT count(*) FROM pairs").fetchone()[0]
print(f"source regions: {src_regions}; master-to-master pairs kept: {n_pairs}")
slope, r2, n = con.execute("""
SELECT quantile_cont(b, [0.05, 0.5, 0.95]), quantile_cont(r2, [0.05, 0.5, 0.95]), min(n) FROM line""").fetchone()
print(f"per-county lines (5th, 50th, 95th percentile): slope {[round(v, 2) for v in slope]}, "
      f"r2 {[round(v, 2) for v in r2]}; fewest pairs behind a line {n}")

n_master = con.execute("SELECT count(*) FROM master").fetchone()[0]
rows, counties, full, rel, lower48 = con.execute(f"""
SELECT count(*), count(DISTINCT fips),
       (SELECT count(*) FROM (SELECT fips FROM '{OUT}' GROUP BY 1 HAVING count(*) = {TOP_N})),
       count(relative_to_distance),
       count(*) FILTER (WHERE substr(fips, 1, 2) NOT IN ('02', '15') AND substr(friend_fips, 1, 2) NOT IN ('02', '15'))
FROM '{OUT}'""").fetchone()
missing = [r[0] for r in con.execute(f"SELECT fips FROM master WHERE fips NOT IN (SELECT fips FROM '{OUT}') ORDER BY 1").fetchall()]
print(f"\nfriend_ties: {rows} rows; {counties} of {n_master} master counties have ties, {full} with all {TOP_N}; "
      f"relative_to_distance filled on {rel} rows of the {lower48} with no Alaska or Hawaii end")
print(f"master counties not in the SCI file ({len(missing)}): {', '.join(missing)}")
if counties < 3100 or full != counties or rel != lower48:
    sys.exit("coverage below what the SCI file should give")
