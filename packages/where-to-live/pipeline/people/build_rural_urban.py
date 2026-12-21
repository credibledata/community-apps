"""How metro or rural each county is: USDA ERS Rural-Urban Continuum Codes 2023.

    python -I pipeline/people/build_rural_urban.py
downloads the long-format CSV into data-local/raw/rucc/ (cached) and writes data-local/tables/rural_urban.parquet,
one row per master fips. See TABLES.md.
"""
import pathlib, sys, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/rucc"
MASTER = PKG / "data-local/tables/counties.parquet"
OUT = PKG / "data-local/tables/rural_urban.parquet"
URL = "https://www.ers.usda.gov/media/5768/2023-rural-urban-continuum-codes.csv"

# Reader labels we derive from the code. ERS's own wording is kept in rucc_2023_description.
LABELS = {
    1: "Big metro",                      # metro area of 1 million or more
    2: "Mid-size metro",                 # metro area of 250,000 to 1 million
    3: "Small metro",                    # metro area under 250,000
    4: "Small city next to a metro",     # nonmetro, urban population 20,000+, adjacent to a metro
    5: "Small city, far from a metro",   # nonmetro, urban population 20,000+, not adjacent
    6: "Small town next to a metro",     # nonmetro, urban population 5,000 to 20,000, adjacent
    7: "Small town, far from a metro",   # nonmetro, urban population 5,000 to 20,000, not adjacent
    8: "Rural, next to a metro",         # nonmetro, urban population under 5,000, adjacent
    9: "Rural, far from a metro",        # nonmetro, urban population under 5,000, not adjacent
}

RAW.mkdir(parents=True, exist_ok=True)
csv = RAW / "2023-rural-urban-continuum-codes.csv"
if not csv.exists():
    req = urllib.request.Request(URL, headers={"User-Agent": "community-apps-where-to-live"})
    csv.write_bytes(urllib.request.urlopen(req, timeout=120).read())

con = duckdb.connect()
con.execute(f"CREATE TABLE master AS SELECT fips FROM '{MASTER}'")
# Long format, one row per county per attribute; Latin-1, not UTF-8 (Doña Ana NM).
con.execute(f"""
CREATE TABLE r AS
SELECT FIPS AS fips,
       max(Value) FILTER (WHERE Attribute = 'RUCC_2023')   AS rucc,
       max(Value) FILTER (WHERE Attribute = 'Description') AS description
FROM read_csv('{csv}', encoding='latin-1', header=true, all_varchar=true)
GROUP BY FIPS
""")
con.execute("CREATE TABLE labels (code INTEGER, label VARCHAR)")
con.executemany("INSERT INTO labels VALUES (?, ?)", list(LABELS.items()))
con.execute(f"""
COPY (
  SELECT m.fips,
         CAST(r.rucc AS INTEGER)          AS rucc_2023,
         r.description                    AS rucc_2023_description,
         l.label                          AS rucc_label,
         CAST(r.rucc AS INTEGER) <= 3     AS metro
  FROM master m
  LEFT JOIN r USING (fips)
  LEFT JOIN labels l ON l.code = CAST(r.rucc AS INTEGER)
  ORDER BY m.fips
) TO '{OUT}' (FORMAT parquet)
""")

n = con.execute(f"SELECT count(*) FROM '{OUT}'").fetchone()[0]
n_master = con.execute("SELECT count(*) FROM master").fetchone()[0]
extra = con.execute("SELECT count(*) FROM r WHERE fips NOT IN (SELECT fips FROM master)").fetchone()[0]
print(f"rural_urban.parquet: {n} rows (master {n_master}); {extra} source rows outside the master (PR, territories) dropped")
bad = n != n_master
for c in ("rucc_2023", "rucc_2023_description", "rucc_label", "metro"):
    have = con.execute(f"SELECT count({c}) FROM '{OUT}'").fetchone()[0]
    missing = con.execute(f"SELECT string_agg(fips, ' ') FROM '{OUT}' WHERE {c} IS NULL").fetchone()[0]
    print(f"  {c:24s} {have:5d} / {n}" + (f"   missing: {missing}" if missing else ""))
    bad |= have != n
print("  by code: " + ", ".join(f"{c}: {k}" for c, k in con.execute(
    f"SELECT rucc_2023, count(*) FROM '{OUT}' GROUP BY 1 ORDER BY 1").fetchall()))
if bad:
    sys.exit("RUCC 2023 should cover every master county")
