"""People and housing by county, from the Census ACS 2020-2024 5-year table-based Summary File (no API key).

    python -I pipeline/people/build_people.py
downloads one pipe-delimited .dat per table into data-local/raw/acs/ (cached), keeps the county rows
(GEO_ID 0500000USsscccc) and writes data-local/tables/people.parquet, one row per master fips.
Table and line numbers come from the release's own table shells (ACS20245YR_Table_Shells.txt). See TABLES.md.
"""
import pathlib, sys, time, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/acs"
MASTER = PKG / "data-local/tables/counties.parquet"
OUT = PKG / "data-local/tables/people.parquet"
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF"
UA = {"User-Agent": "community-apps-where-to-live"}

# table -> estimate lines used (B<table>_E<line>)
TABLES = {
    "B01003": [1],                                   # total population
    "B01002": [1],                                   # median age, both sexes
    "B01001": [1, 3, 4, 5, 6, 20, 21, 22, 23, 24, 25, 27, 28, 29, 30, 44, 45, 46, 47, 48, 49],  # sex by age
    "B19013": [1],                                   # median household income, 2024 dollars
    "B25064": [1],                                   # median gross rent
    "B25077": [1],                                   # median value, owner-occupied
    "B25103": [1],                                   # median real estate taxes paid, owner-occupied
    "B08013": [1],                                   # aggregate travel time, workers who did not work from home
    "B08303": [1],                                   # workers 16+ who did not work from home
    "B08301": [1, 21],                               # workers 16+; worked from home
    "B28002": [1, 4],                                # households; broadband of any type
    "B07003": [1, 10, 13],                           # pop 1+; moved from other county same state; from other state
    "B25003": [1, 2],                                # occupied units; owner occupied
    "B15003": [1, 22, 23, 24, 25],                   # pop 25+; bachelor's, master's, professional, doctorate
}

# The Summary File writes these in place of an estimate it cannot give (see TABLES.md). They become null.
JAM = (-666666666, -999999999, -888888888, -222222222, -333333333, -555555555)


def fetch(name: str, url: str) -> pathlib.Path:
    path = RAW / name
    if path.exists() and path.stat().st_size > 0:
        return path
    print(f"fetching {url}", flush=True)
    tmp = path.with_suffix(path.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.rename(path)
    time.sleep(1)
    return path


RAW.mkdir(parents=True, exist_ok=True)
(RAW / "docs").mkdir(exist_ok=True)
fetch("docs/ACS20245YR_Table_Shells.txt", f"{BASE}/documentation/ACS20245YR_Table_Shells.txt")
fetch("docs/Geos20245YR.txt", f"{BASE}/documentation/Geos20245YR.txt")

con = duckdb.connect()
con.execute(f"CREATE TABLE master AS SELECT fips, county_name, state_abbr, land_sqmi FROM '{MASTER}'")
con.execute("CREATE TABLE acs AS SELECT fips FROM master")

for table, lines in TABLES.items():
    dat = fetch(f"acsdt5y2024-{table.lower()}.dat", f"{BASE}/data/5YRData/acsdt5y2024-{table.lower()}.dat")
    cols = [f"{table}_{k}{n:03d}" for n in lines for k in "EM"]
    # County rows only; all columns read as text so a jam value or blank can be seen before casting.
    # A margin of -555555555 means the estimate is controlled to an official count: no sampling error, margin 0.
    sel = ", ".join(
        f"CASE WHEN \"{c}\" = '-555555555' THEN 0 "
        f"WHEN TRY_CAST(\"{c}\" AS DOUBLE) IS NULL OR TRY_CAST(\"{c}\" AS DOUBLE) IN {JAM} THEN NULL "
        f"ELSE CAST(\"{c}\" AS DOUBLE) END AS {c.lower()}"
        for c in cols
    )
    con.execute(f"""
        CREATE TABLE t_{table} AS
        SELECT right(GEO_ID, 5) AS fips, {sel}
        FROM read_csv('{dat}', delim='|', header=true, all_varchar=true)
        WHERE GEO_ID LIKE '0500000US%'
    """)
    n_county, n_master = con.execute(
        f"SELECT count(*), count(*) FILTER (WHERE fips IN (SELECT fips FROM master)) FROM t_{table}"
    ).fetchone()
    print(f"{table}: {n_county} county rows, {n_master} in master")
    con.execute(f"CREATE OR REPLACE TABLE acs AS SELECT * FROM acs LEFT JOIN t_{table} USING (fips)")


def ratio(num: str, den: str) -> str:
    return f"CASE WHEN {den} > 0 THEN ({num}) / {den} END"


def lines(prefix: str, ns) -> list[str]:
    return [f"{prefix}{n:03d}" for n in ns]


under18 = lines("b01001_e", (3, 4, 5, 6, 27, 28, 29, 30))
over65 = lines("b01001_e", (20, 21, 22, 23, 24, 25, 44, 45, 46, 47, 48, 49))
bach = lines("b15003_e", (22, 23, 24, 25))
moved = ["b07003_e010", "b07003_e013"]

# B25103 medians are open-ended at both ends: the file writes 10001 for "$10,000 or more" and 199 for
# "less than $200", with margin -333333333 (median in an open-ended interval). We store the bound (10000, 200)
# and say which side the true median is on in real_estate_tax_open_ended.
tax_open = ("CASE WHEN b25103_m001 IS NULL AND b25103_e001 = 10001 THEN 'at_least' "
            "WHEN b25103_m001 IS NULL AND b25103_e001 = 199 THEN 'less_than' END")
tax = ("CASE WHEN b25103_m001 IS NULL AND b25103_e001 = 10001 THEN 10000 "
       "WHEN b25103_m001 IS NULL AND b25103_e001 = 199 THEN 200 ELSE b25103_e001 END")

con.execute(f"""
COPY (
  SELECT m.fips,
         CAST(b01003_e001 AS BIGINT)                                   AS population,
         {ratio('b01003_e001', 'm.land_sqmi')}                          AS pop_density_per_sqmi,
         b01002_e001                                                   AS median_age,
         {ratio(' + '.join(under18), 'b01001_e001')}                   AS share_under_18,
         {ratio(' + '.join(over65), 'b01001_e001')}                    AS share_65_plus,
         b19013_e001                                                   AS median_household_income_usd,
         b25064_e001                                                   AS median_gross_rent_usd,
         b25077_e001                                                   AS median_home_value_usd,
         {tax}                                                         AS median_real_estate_tax_usd,
         {tax_open}                                                    AS real_estate_tax_open_ended,
         {ratio(tax, 'b25077_e001')}                                   AS effective_property_tax_rate,
         {ratio('b08013_e001', 'b08303_e001')}                          AS mean_commute_min,
         {ratio('b08301_e021', 'b08301_e001')}                          AS share_work_from_home,
         {ratio('b28002_e004', 'b28002_e001')}                          AS share_broadband,
         {ratio(' + '.join(moved), 'b07003_e001')}                     AS share_moved_from_other_county_last_year,
         {ratio('b25003_e002', 'b25003_e001')}                          AS share_owner_occupied,
         {ratio(' + '.join(bach), 'b15003_e001')}                      AS share_bachelors_plus
  FROM master m LEFT JOIN acs USING (fips)
  ORDER BY m.fips
) TO '{OUT}' (FORMAT parquet)
""")

# Reliability: coefficient of variation (standard error / estimate, with SE = MOE / 1.645) per column, from the
# margins in the same files, using the Census's approximation formulas for sums, proportions and ratios.
# Printed for TABLES.md, not stored.
def moe_sum(est_cols):
    return "sqrt(" + " + ".join(f"coalesce({c.replace('_e', '_m')}, 0)^2" for c in est_cols) + ")"


def cv_prop(num, den):  # proportion: sqrt(Mn^2 - p^2 Md^2) / D, falling back to the ratio formula when negative
    n, d = " + ".join(num), den
    mn, md, p = moe_sum(num), moe_sum([den]), f"(({n}) / {d})"
    under = f"({mn}^2 - {p}^2 * {md}^2)"
    moe = f"CASE WHEN {under} >= 0 THEN sqrt({under}) ELSE sqrt({mn}^2 + {p}^2 * {md}^2) END / {d}"
    return f"CASE WHEN ({n}) > 0 AND {d} > 0 THEN ({moe}) / 1.645 / {p} END"


def cv_ratio(num, den):
    mn, md, r = moe_sum([num]), moe_sum([den]), f"({num} / {den})"
    return f"CASE WHEN {num} > 0 AND {den} > 0 THEN sqrt({mn}^2 + {r}^2 * {md}^2) / {den} / 1.645 / {r} END"


def cv_direct(col):
    return f"CASE WHEN {col} > 0 THEN {col.replace('_e', '_m')} / 1.645 / {col} END"


cv = {
    "population": cv_direct("b01003_e001"),
    "median_age": cv_direct("b01002_e001"),
    "share_under_18": cv_prop(under18, "b01001_e001"),
    "share_65_plus": cv_prop(over65, "b01001_e001"),
    "median_household_income_usd": cv_direct("b19013_e001"),
    "median_gross_rent_usd": cv_direct("b25064_e001"),
    "median_home_value_usd": cv_direct("b25077_e001"),
    "median_real_estate_tax_usd": cv_direct("b25103_e001"),
    "effective_property_tax_rate": cv_ratio("b25103_e001", "b25077_e001"),
    "mean_commute_min": cv_ratio("b08013_e001", "b08303_e001"),
    "share_work_from_home": cv_prop(["b08301_e021"], "b08301_e001"),
    "share_broadband": cv_prop(["b28002_e004"], "b28002_e001"),
    "share_moved_from_other_county_last_year": cv_prop(moved, "b07003_e001"),
    "share_owner_occupied": cv_prop(["b25003_e002"], "b25003_e001"),
    "share_bachelors_plus": cv_prop(bach, "b15003_e001"),
}
band = ("CASE WHEN b01003_e001 < 5000 THEN 'a' WHEN b01003_e001 < 20000 THEN 'b' "
        "WHEN b01003_e001 < 100000 THEN 'c' ELSE 'd' END")
con.execute(f"CREATE TABLE cv AS SELECT fips, {band} AS band, "
            + ", ".join(f"{e} AS {k}" for k, e in cv.items()) + " FROM acs")
bands = dict(con.execute(f"SELECT band, count(*) FROM cv GROUP BY 1").fetchall())
print("\nreliability: counties with CV over 30% (CV = MOE/1.645/estimate), by population")
print(f"  {'column':42s} {'all':>6s} {'<5k':>6s} {'5-20k':>6s} {'20-100k':>7s} {'100k+':>6s}   median CV <5k")
print(f"  {'(counties in band)':42s} {len(con.execute('SELECT 1 FROM cv').fetchall()):6d} "
      f"{bands.get('a',0):6d} {bands.get('b',0):6d} {bands.get('c',0):7d} {bands.get('d',0):6d}")
for k in cv:
    r = con.execute(f"""SELECT count(*) FILTER (WHERE {k} > 0.3),
        count(*) FILTER (WHERE {k} > 0.3 AND band='a'), count(*) FILTER (WHERE {k} > 0.3 AND band='b'),
        count(*) FILTER (WHERE {k} > 0.3 AND band='c'), count(*) FILTER (WHERE {k} > 0.3 AND band='d'),
        median({k}) FILTER (WHERE band='a') FROM cv""").fetchone()
    print(f"  {k:42s} {r[0]:6d} {r[1]:6d} {r[2]:6d} {r[3]:7d} {r[4]:6d}   {r[5]:.2f}")

# Coverage check: every master county should have a value except the few the Census cannot estimate.
cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM '{OUT}'").fetchall()
        if r[0] not in ("fips", "real_estate_tax_open_ended")]
n = con.execute(f"SELECT count(*) FROM '{OUT}'").fetchone()[0]
n_master = con.execute("SELECT count(*) FROM master").fetchone()[0]
print(f"\npeople.parquet: {n} rows (master {n_master})")
print("  open-ended tax medians: " + ", ".join(
    f"{k} {v}" for k, v in con.execute(f"SELECT real_estate_tax_open_ended, count(*) FROM '{OUT}' "
                                       "WHERE real_estate_tax_open_ended IS NOT NULL GROUP BY 1 ORDER BY 1").fetchall()))
# Expected gaps (2020-2024 release): medians the Census cannot estimate in a handful of tiny counties, and
# Loving TX (48301), whose aggregate travel time row is absent from B08013.
allowed_missing = {"median_gross_rent_usd": 10, "median_home_value_usd": 8, "effective_property_tax_rate": 12,
                   "median_real_estate_tax_usd": 10, "median_household_income_usd": 3, "mean_commute_min": 2}
bad = n != n_master
for c in cols:
    have = con.execute(f"SELECT count({c}) FROM '{OUT}'").fetchone()[0]
    missing = con.execute(f"SELECT string_agg(fips, ' ' ORDER BY fips) FROM '{OUT}' WHERE {c} IS NULL").fetchone()[0]
    print(f"  {c:42s} {have:5d} / {n}" + (f"   missing: {missing}" if missing else ""))
    if n - have > allowed_missing.get(c, 0):
        bad = True
if bad:
    sys.exit("coverage below what the ACS should give")
