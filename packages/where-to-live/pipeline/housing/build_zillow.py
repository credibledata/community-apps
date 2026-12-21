"""Zillow county monthly series: home values (ZHVI) and rents (ZORI), full history, one row per county and month.

    python -I pipeline/housing/build_zillow.py
writes data-local/tables/home_values.parquet and data-local/tables/rents.parquet

Files (cached in data-local/raw/zillow):
  ZHVI all homes (single-family + condo), middle tier (33rd-67th percentile), smoothed, seasonally adjusted:
    https://files.zillowstatic.com/research/public_csvs/zhvi/County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv
  ZORI all homes plus multifamily, smoothed:
    https://files.zillowstatic.com/research/public_csvs/zori/County_zori_uc_sfrcondomfr_sm_month.csv
The key is StateCodeFIPS + MunicipalCodeFIPS, padded to 2 + 3 digits. Zillow labels each month by its last day;
`month` here is the first day of that month. Empty cells stay missing: no row is written for them.
Connecticut: both files use the 8 old counties (09001-09015), which do not nest in the master's 9 planning regions.
Those rows are dropped, not split, so Connecticut has no Zillow values.
"""
import pathlib, sys, time, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/zillow"
TABLES = PKG / "data-local/tables"
MASTER = TABLES / "counties.parquet"
BASE = "https://files.zillowstatic.com/research/public_csvs"
SERIES = [
    ("home_values", "zhvi_usd", f"{BASE}/zhvi/County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv", 3000),
    ("rents", "zori_usd", f"{BASE}/zori/County_zori_uc_sfrcondomfr_sm_month.csv", 1200),
]

RAW.mkdir(parents=True, exist_ok=True)
con = duckdb.connect()
con.execute(f"CREATE TABLE master AS SELECT fips FROM '{MASTER}'")
n_master = con.execute("SELECT count(*) FROM master").fetchone()[0]
ok = True
for table, col, url, floor in SERIES:
    path = RAW / url.rsplit("/", 1)[1]
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "community-apps-where-to-live"})
        path.write_bytes(urllib.request.urlopen(req, timeout=300).read())
        time.sleep(1)
    con.execute(f"""
    CREATE OR REPLACE TABLE long AS
    SELECT lpad(StateCodeFIPS::VARCHAR, 2, '0') || lpad(MunicipalCodeFIPS::VARCHAR, 3, '0') AS fips,
           date_trunc('month', month_end::DATE)::DATE AS month, value
    FROM (UNPIVOT (SELECT * EXCLUDE (RegionID, SizeRank, RegionName, RegionType, StateName, State, Metro)
                   FROM read_csv('{path}', header=true, all_varchar=false,
                                 types={{'StateCodeFIPS': 'VARCHAR', 'MunicipalCodeFIPS': 'VARCHAR'}}))
          ON COLUMNS(* EXCLUDE (StateCodeFIPS, MunicipalCodeFIPS)) INTO NAME month_end VALUE value)
    WHERE value IS NOT NULL
    """)
    dropped = con.execute("""
    SELECT count(DISTINCT fips), list(DISTINCT fips ORDER BY fips) FROM long WHERE fips NOT IN (SELECT fips FROM master)
    """).fetchone()
    dup = con.execute("SELECT count(*) FROM (SELECT fips, month FROM long GROUP BY ALL HAVING count(*) > 1)").fetchone()[0]
    if dup:
        sys.exit(f"{table}: {dup} county-months appear twice")
    out = TABLES / f"{table}.parquet"
    con.execute(f"""
    COPY (SELECT fips, month, round(value, 2) AS {col} FROM long
          WHERE fips IN (SELECT fips FROM master) ORDER BY fips, month) TO '{out}' (FORMAT parquet)""")

    rows, first, last, counties = con.execute(
        f"SELECT count(*), min(month), max(month), count(DISTINCT fips) FROM '{out}'").fetchone()
    at_last = con.execute(f"SELECT count(*) FROM '{out}' WHERE month = '{last}'").fetchone()[0]
    print(f"{table}: {rows} rows, months {first} to {last}; {counties} of {n_master} master counties have some "
          f"{col}, {at_last} have a value for {last}; dropped {dropped[0]} source counties outside the master "
          f"list: {', '.join(dropped[1] or [])}")
    ok &= at_last >= floor
if not ok:
    sys.exit("coverage below what the Zillow files should give")
