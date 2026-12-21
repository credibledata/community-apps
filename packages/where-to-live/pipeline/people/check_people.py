"""Checks people.parquet against the Census Bureau's own published values for three known counties.

    python -I pipeline/people/check_people.py

The published values are the ACS 2020-2024 5-year Data Profiles (DP02 to DP05) and detailed table B25103 as
data.census.gov serves them to its table and profile pages (one request per table per county, cached in
data-local/raw/acs/checks/). The Data Profiles are computed by the Census, not by us, so a match checks both our
table and line choices and our arithmetic. Prints one line per check and exits non-zero on any mismatch.
"""
import json, pathlib, sys, time, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
CHECKS = PKG / "data-local/raw/acs/checks"
PEOPLE = PKG / "data-local/tables/people.parquet"
UA = {"User-Agent": "community-apps-where-to-live"}
COUNTIES = {"06075": "San Francisco CA", "48453": "Travis TX", "30031": "Gallatin MT"}

# our column -> (published table, variable, how to compare). "pct": the profile gives a percent with one decimal;
# our share is compared after rounding to one decimal. "num": compared exactly after rounding ours the same way.
CHECK = {
    "population": ("DP05", ["DP05_0001E"], "num0"),
    "median_age": ("DP05", ["DP05_0018E"], "num1"),
    "share_under_18": ("DP05", ["DP05_0019PE"], "pct"),
    "share_65_plus": ("DP05", ["DP05_0024PE"], "pct"),
    "median_household_income_usd": ("DP03", ["DP03_0062E"], "num0"),
    "mean_commute_min": ("DP03", ["DP03_0025E"], "num1"),
    "share_work_from_home": ("DP03", ["DP03_0024PE"], "pct"),
    "median_gross_rent_usd": ("DP04", ["DP04_0134E"], "num0"),
    "median_home_value_usd": ("DP04", ["DP04_0089E"], "num0"),
    "share_owner_occupied": ("DP04", ["DP04_0046PE"], "pct"),
    "share_broadband": ("DP02", ["DP02_0154PE"], "pct"),
    "share_bachelors_plus": ("DP02", ["DP02_0068PE"], "pct"),
    # "Different house in the U.S.: Different county" (same state + other state; abroad left out), percent of pop 1+
    "share_moved_from_other_county_last_year": ("DP02", ["DP02_0084PE"], "pct"),
    "median_real_estate_tax_usd": ("B25103", ["B25103_001E"], "num0"),
}


def published(table: str, fips: str) -> dict:
    path = CHECKS / f"{table}_{fips}.json"
    if not path.exists():
        prefix = "ACSDT5Y2024" if table.startswith("B") else "ACSDP5Y2024"
        url = f"https://data.census.gov/api/access/data/table?id={prefix}.{table}&g=050XX00US{fips}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
            path.write_bytes(r.read())
        time.sleep(1)
    data = json.loads(path.read_text())["response"]["data"]
    return dict(zip(data[0], data[1]))


CHECKS.mkdir(parents=True, exist_ok=True)
con = duckdb.connect()
ours = {r[0]: r for r in con.execute(f"SELECT * FROM '{PEOPLE}' WHERE fips IN {tuple(COUNTIES)}").fetchall()}
names = [d[0] for d in con.execute(f"DESCRIBE SELECT * FROM '{PEOPLE}'").fetchall()]

fails = 0
for fips, label in COUNTIES.items():
    row = dict(zip(names, ours[fips]))
    print(f"\n{fips} {label}")
    for col, (table, vars_, how) in CHECK.items():
        pub = published(table, fips)
        mine = row[col]
        if how == "pct":
            theirs, mine_cmp = float(pub[vars_[0]]), round(mine * 100, 1)
        elif how == "num1":
            theirs, mine_cmp = float(pub[vars_[0]]), round(mine, 1)
        else:
            theirs, mine_cmp = float(pub[vars_[0]]), round(mine)
        ok = abs(theirs - mine_cmp) < 1e-9
        fails += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {col:42s} ours {mine_cmp:>12} published {theirs:>12}  ({table} {', '.join(vars_)})")

# The open-ended tax medians: the published annotation should match the side we recorded.
for fips, want, bound in (("34003", "at_least", "10,000+"), ("02013", "less_than", "200-")):
    pub = published("B25103", fips)
    row = dict(zip(names, con.execute(f"SELECT * FROM '{PEOPLE}' WHERE fips = ?", [fips]).fetchone()))
    ann = pub.get("B25103_001EA")
    ok = row["real_estate_tax_open_ended"] == want and ann == bound
    fails += not ok
    print(f"\n{fips} open-ended tax: ours {row['real_estate_tax_open_ended']} {row['median_real_estate_tax_usd']}, "
          f"published value {pub.get('B25103_001E')} annotation {ann!r}  {'ok' if ok else 'FAIL'}")

print(f"\n{fails} mismatches")
sys.exit(1 if fails else 0)
