"""The master county table every other table joins to: the Census 2024 Gazetteer's counties and equivalents in the
50 states and DC (Puerto Rico left out), with land area and the internal point (the county's center for distances).

    python -I pipeline/counties/build_counties.py
writes data-local/tables/counties.parquet
"""
import io, pathlib, sys, urllib.request, zipfile
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/gazetteer"
OUT = PKG / "data-local/tables/counties.parquet"
URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip"

RAW.mkdir(parents=True, exist_ok=True)
txt = RAW / "2024_Gaz_counties_national.txt"
if not txt.exists():
    req = urllib.request.Request(URL, headers={"User-Agent": "community-apps-where-to-live"})
    data = urllib.request.urlopen(req, timeout=120).read()
    zipfile.ZipFile(io.BytesIO(data)).extractall(RAW)

con = duckdb.connect()
con.execute(f"""
COPY (
  SELECT lpad(CAST(GEOID AS VARCHAR), 5, '0') AS fips,
         USPS AS state_abbr,
         substr(lpad(CAST(GEOID AS VARCHAR), 5, '0'), 1, 2) AS state_fips,
         NAME AS county_name,
         ALAND_SQMI AS land_sqmi,
         INTPTLAT AS lat,
         trim(CAST(INTPTLONG AS VARCHAR))::DOUBLE AS lon
  FROM read_csv('{txt}', delim='\t', header=true, all_varchar=false)
  WHERE USPS <> 'PR'
  ORDER BY fips
) TO '{OUT}' (FORMAT parquet)
""")
n, states, ct = con.execute(f"SELECT count(*), count(DISTINCT state_abbr), count(*) FILTER (WHERE state_abbr='CT') FROM '{OUT}'").fetchone()
print(f"counties: {n} rows, {states} states+DC, CT units {ct}")
if not (3100 <= n <= 3200 and states == 51 and ct == 9):
    sys.exit("unexpected county set")
