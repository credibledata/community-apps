"""Shape the World Bank country list and high-technology exports into the app's countries tables.

Reads  <raw>/wb_countries.json and <raw>/wb_hightech.json (from pipeline/fetch.sh).
Writes <out>/countries.parquet (one row per country: ISO alpha-2 and alpha-3, name, region, income group) and
       <out>/hightech_exports.parquet (one row per country and year: high-technology exports, current US$).

    python3 -I pipeline/shape_countries.py /tmp/raw /tmp/shaped

The World Bank's regional and income aggregates are dropped. Places the screening list names that the World Bank
does not list (Taiwan, Jersey, Guernsey) are added with their ISO codes and no region or exports.
"""
import json
import os
import sys

import duckdb

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

meta, countries = json.load(open(f"{raw}/wb_countries.json"))
assert len(countries) == meta["total"], "World Bank country list came back short"
rows = [(c["iso2Code"], c["id"], c["name"], c["region"]["value"].strip(), c["incomeLevel"]["value"].strip())
        for c in countries if c["region"]["value"].strip() != "Aggregates"]
rows += [("TW", "TWN", "Taiwan", "East Asia & Pacific", None),
         ("JE", "JEY", "Jersey", "Europe & Central Asia", None),
         ("GG", "GGY", "Guernsey", "Europe & Central Asia", None)]
iso3 = {r[1] for r in rows}

meta, series = json.load(open(f"{raw}/wb_hightech.json"))
assert len(series) == meta["total"], "World Bank exports came back short"
exports = [(s["countryiso3code"], int(s["date"]), float(s["value"]))
           for s in series if s["value"] is not None and s["countryiso3code"] in iso3]

con = duckdb.connect()
con.execute("create table c (country_code varchar, iso3 varchar, country varchar, region varchar, income_group varchar)")
con.executemany("insert into c values (?,?,?,?,?)", rows)
con.execute("create table e (iso3 varchar, year int, hightech_exports_usd double)")
con.executemany("insert into e values (?,?,?)", exports)
con.execute(f"copy (select * from c order by country_code) to '{out}/countries.parquet'")
con.execute(f"""copy (select c.country_code, e.year, e.hightech_exports_usd from e join c using (iso3) order by all)
  to '{out}/hightech_exports.parquet'""")
print(f"countries: {len(rows)}; hightech_exports: {len(exports)} country-years, "
      f"{con.execute('select min(year), max(year) from e').fetchone()}")
