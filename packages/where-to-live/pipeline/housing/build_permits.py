"""Census Building Permits Survey, county level: new privately-owned housing units authorized, monthly from
January 2023 to the latest month posted, and annual totals 2015-2025.

    python -I pipeline/housing/build_permits.py
writes data-local/tables/permits.parquet and data-local/tables/permits_annual.parquet

Files (cached in data-local/raw/permits), layout per https://www2.census.gov/econ/bps/Documentation/cntyasc.pdf:
  monthly  https://www2.census.gov/econ/bps/County/co<YYMM>c.txt   (that month only, as first published)
  annual   https://www2.census.gov/econ/bps/County/co<YYYY>a.txt
Every number is from the "Estimates with Imputation" columns (reported data plus imputed data for nonrespondents),
not the "Reported Only" columns. A county the file does not list has no permit-issuing office in the survey; it is
missing (no row), never zero.

The monthly series starts in January 2023, the month the survey moved to a universe updated every January; all
monthly files from then on already use Connecticut's planning regions and Alaska's 02063.

Annual files 2015-2022 use Connecticut's 8 old counties and Alaska's 02261 Valdez-Cordova. Permits are issued by
towns, and every Connecticut town lies wholly inside one planning region, so those years are rebuilt for the
planning regions by summing the permit offices from the BPS place files (Place/Northeast Region/ne<YYYY>a.txt),
each placed in the planning region its town (FIPS MCD code) carries in the 2023 place file; a borough that issued
its own permits in earlier years, such as Stonington borough, follows its town. Likewise the Valdez-Cordova permit offices (Cordova,
Valdez, Whittier, from Place/West Region/we<YYYY>a.txt) all carry 02063 Chugach in 2023, so 02261 becomes 02063.
The script checks, year by year, that the towns add up exactly to the old county totals before using them.
"""
import pathlib, re, sys, time, urllib.parse, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/permits"
TABLES = PKG / "data-local/tables"
MASTER = TABLES / "counties.parquet"
BASE = "https://www2.census.gov/econ/bps"
UA = {"User-Agent": "community-apps-where-to-live"}
FIRST_MONTH = "2301"
YEARS = range(2015, 2026)
OLD_CODE_YEARS = range(2015, 2023)


def get(url):
    req = urllib.request.Request(url, headers=UA)
    data = urllib.request.urlopen(req, timeout=120).read()
    time.sleep(0.5)
    return data


def fetch(rel_path):
    path = RAW / rel_path.replace(" ", "_")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(f"{BASE}/{urllib.parse.quote(rel_path)}"))
    return path


RAW.mkdir(parents=True, exist_ok=True)
listing = get(f"{BASE}/County/").decode("utf-8", "replace")
months = sorted({m for m in re.findall(r'href="co(\d{4})c\.txt"', listing) if m >= FIRST_MONTH})
print(f"monthly files from {FIRST_MONTH} on: {len(months)}, latest co{months[-1]}c.txt")

con = duckdb.connect()
con.execute(f"CREATE TABLE master AS SELECT fips FROM '{MASTER}'")


def county_file(path):
    # columns 0-5: date, state, county, region, division, name; 6-17: estimates with imputation
    # (1 unit, 2 units, 3-4 units, 5+ units; each buildings, units, value)
    return f"""(SELECT column00 AS survey, column01 || column02 AS fips,
        column06::INT AS b1, column07::INT AS u1, column09::INT AS b2, column10::INT AS u2,
        column12::INT AS b34, column13::INT AS u34, column15::INT AS b5, column16::INT AS u5
      FROM read_csv('{path}', header=false, skip=3, all_varchar=true))"""


def place_file(path):
    # place layout: 0 date, 1 state, 2 six-digit ID, 3 county, ... 16 name, 17-28 estimates with imputation
    # match key: a Connecticut office is matched by its town (FIPS MCD code), so a borough inside a town follows the
    # town; an Alaska office (no MCD) by its six-digit ID
    return f"""(SELECT column00 AS survey, column01 AS state,
        CASE WHEN column01 = '09' THEN trim(column06) ELSE column02 END AS match_key, trim(column03) AS county,
        trim(column16) AS name,
        column17::INT AS b1, column18::INT AS u1, column20::INT AS b2, column21::INT AS u2,
        column23::INT AS b34, column24::INT AS u34, column26::INT AS b5, column27::INT AS u5
      FROM read_csv('{path}', header=false, skip=3, all_varchar=true))"""


SUMS = """sum(u1 + u2 + u34 + u5)::BIGINT AS units_total, sum(u1)::BIGINT AS units_single_family,
          sum(u5)::BIGINT AS units_5_plus, sum(b1 + b2 + b34 + b5)::BIGINT AS buildings_total"""

# ---- monthly
parts = [county_file(fetch(f"County/co{m}c.txt")) for m in months]
con.execute("CREATE TABLE monthly AS " + " UNION ALL ".join(f"SELECT * FROM {p}" for p in parts))
# County code 000 rows are a state's "Balance of State" or "Unorganized Territory": permits the survey does not place
# in any county. They are dropped. Any other code outside the master list stops the script.
off = con.execute("""SELECT list(DISTINCT fips ORDER BY fips) FILTER (WHERE fips NOT LIKE '__000'),
    list(DISTINCT fips ORDER BY fips) FILTER (WHERE fips LIKE '__000'), sum(u1 + u2 + u34 + u5) FILTER (WHERE fips LIKE '__000')
    FROM monthly WHERE fips NOT IN (SELECT fips FROM master)""").fetchone()
if off[0]:
    sys.exit(f"monthly rows with codes outside the master list: {off[0]}")
print(f"monthly: dropped statewide rows not placed in a county ({', '.join(off[1] or [])}), {off[2]} units in all")
con.execute(f"""
COPY (SELECT fips, strptime(survey, '%Y%m')::DATE AS month, {SUMS}
      FROM monthly WHERE fips IN (SELECT fips FROM master) GROUP BY ALL ORDER BY fips, month) TO '{TABLES / "permits.parquet"}' (FORMAT parquet)""")

# ---- annual
# The town-to-planning-region and Valdez-Cordova map, from the 2023 place files.
ne23, we23 = fetch("Place/Northeast Region/ne2023a.txt"), fetch("Place/West Region/we2023a.txt")
con.execute(f"""
CREATE TABLE place_map AS
SELECT DISTINCT state, match_key, state || county AS fips_2023 FROM {place_file(ne23)} WHERE state = '09'
UNION ALL
SELECT state, match_key, state || county FROM {place_file(we23)} WHERE state = '02' AND county = '063'
""")
annual = []
for y in YEARS:
    cf = county_file(fetch(f"County/co{y}a.txt"))
    if y not in OLD_CODE_YEARS:
        annual.append(f"SELECT {y} AS year, fips, {SUMS} FROM {cf} GROUP BY ALL")
        continue
    # pure renames with unchanged boundaries, both in 2015: Wade Hampton became Kusilvak (02270 -> 02158) and
    # Shannon became Oglala Lakota (46113 -> 46102)
    cf = cf.replace("column01 || column02 AS fips",
                    "CASE column01 || column02 WHEN '02270' THEN '02158' WHEN '46113' THEN '46102' "
                    "ELSE column01 || column02 END AS fips")
    ne, we = fetch(f"Place/Northeast Region/ne{y}a.txt"), fetch(f"Place/West Region/we{y}a.txt")
    con.execute(f"""
    CREATE OR REPLACE TABLE towns AS
    SELECT * FROM {place_file(ne)} WHERE state = '09'
    UNION ALL SELECT * FROM {place_file(we)} WHERE state = '02' AND county = '261'
    """)
    unmapped = con.execute("SELECT list(name) FROM towns t ANTI JOIN place_map m USING (state, match_key)").fetchone()[0]
    if unmapped:
        sys.exit(f"{y}: permit offices with no 2023 county: {unmapped}")
    mismatch = con.execute(f"""
    SELECT list(c.fips) FROM (SELECT fips, {SUMS} FROM {cf} WHERE fips LIKE '09%' OR fips = '02261' GROUP BY ALL) c
    FULL JOIN (SELECT state || county AS fips, {SUMS} FROM towns GROUP BY ALL) t USING (fips)
    WHERE c.units_total IS DISTINCT FROM t.units_total OR c.buildings_total IS DISTINCT FROM t.buildings_total
       OR c.units_single_family IS DISTINCT FROM t.units_single_family OR c.units_5_plus IS DISTINCT FROM t.units_5_plus
    """).fetchone()[0]
    if mismatch:
        sys.exit(f"{y}: towns do not add up to the county file for {mismatch}")
    n_towns = con.execute("SELECT count(*) FROM towns").fetchone()[0]
    print(f"annual {y}: CT and Valdez-Cordova rebuilt from {n_towns} permit offices; they add up to the county file")
    con.execute(f"CREATE OR REPLACE TABLE towns_{y} AS SELECT * FROM towns")
    annual.append(f"""
      SELECT {y} AS year, fips, {SUMS} FROM {cf} WHERE NOT (fips LIKE '09%' OR fips = '02261') GROUP BY ALL
      UNION ALL
      SELECT {y}, m.fips_2023, {SUMS} FROM towns_{y} t JOIN place_map m USING (state, match_key) GROUP BY ALL""")
con.execute("CREATE TABLE annual AS " + " UNION ALL ".join(f"({a})" for a in annual))
for y, codes, units in con.execute("""
    SELECT year, list(DISTINCT fips ORDER BY fips), sum(units_total) FROM annual
    WHERE fips NOT IN (SELECT fips FROM master) GROUP BY 1 ORDER BY 1""").fetchall():
    print(f"annual {y}: dropped codes outside the master list: {', '.join(codes)} ({units} units)")
con.execute(f"""
COPY (SELECT fips, year, * EXCLUDE (fips, year) FROM annual WHERE fips IN (SELECT fips FROM master) ORDER BY fips, year)
TO '{TABLES / "permits_annual.parquet"}' (FORMAT parquet)""")

# ---- coverage
n_master = con.execute("SELECT count(*) FROM master").fetchone()[0]
ok = True
print()
for label, table, period in (("permits", "permits", "month"), ("permits_annual", "permits_annual", "year")):
    path = TABLES / f"{table}.parquet"
    rows, first, last, nper = con.execute(f"SELECT count(*), min({period}), max({period}), count(DISTINCT {period}) FROM '{path}'").fetchone()
    per = con.execute(f"SELECT {period}, count(units_total) FROM '{path}' GROUP BY 1 ORDER BY 1").fetchall()
    lo = min(n for _, n in per)
    print(f"{label}: {rows} rows, {nper} {period}s from {first} to {last}; master counties with units_total: "
          f"fewest {lo} in any {period}, {per[-1][1]} in {last} (of {n_master})")
    ok &= lo >= 2950
months_n = con.execute(f"SELECT count(DISTINCT month) FROM '{TABLES / 'permits.parquet'}'").fetchone()[0]
if not ok or months_n < 36:
    sys.exit("coverage below what the permit files should give")
