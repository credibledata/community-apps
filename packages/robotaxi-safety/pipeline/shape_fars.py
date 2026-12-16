"""Shape NHTSA's Fatality Analysis Reporting System (FARS), 2019-2024, to fatal crashes by county and year.

Reads  <raw>/fars/FARS<year>.zip (accident.csv in each), <raw>/county_names.txt.
Writes <out>/fars_county_year.parquet: one row per county and year, every US county with a fatal crash, with
       fatal crashes and deaths in all, and on roads other than interstates and other freeways (FUNC_SYS 1 and 2),
       which is closer to the streets robotaxis drive.

    python3 -I pipeline/shape_fars.py /tmp/raw /tmp/shaped
"""
import sys
import zipfile
import duckdb

raw, out = sys.argv[1], sys.argv[2]
con = duckdb.connect()
con.execute("SET memory_limit='1GB'")
parts = []
for y in range(2019, 2025):
    z = zipfile.ZipFile(f"{raw}/fars/FARS{y}.zip")
    name = next(n for n in z.namelist() if n.lower().endswith("/accident.csv") or n.lower() == "accident.csv")
    path = f"/tmp/fars_accident_{y}.csv"
    with open(path, "wb") as f:
        f.write(z.read(name))
    parts.append(f"""select {y} as year, lpad(STATE::varchar, 2, '0') || lpad(COUNTY::varchar, 3, '0') as county_fips,
                       FATALS::int as fatals, FUNC_SYS::int in (1, 2) as freeway
                     from read_csv('{path}', all_varchar=false, ignore_errors=true)""")
con.execute("create table a as " + " union all ".join(parts))
con.execute(f"""create table cn as select STATEFP||COUNTYFP fips, COUNTYNAME county_name, STATE st
                from read_csv('{raw}/county_names.txt', delim='|', all_varchar=true)""")
con.execute(f"""copy (
  select a.year, a.county_fips, cn.county_name, cn.st as state,
         count(*) as fatal_crashes, sum(fatals) as deaths,
         count(*) filter (where not freeway) as fatal_crashes_non_freeway,
         sum(fatals) filter (where not freeway) as deaths_non_freeway
  from a left join cn on cn.fips = a.county_fips
  group by all
) to '{out}/fars_county_year.parquet'""")
print(con.execute(f"""select year, count(*), sum(fatal_crashes), sum(deaths), count(*) filter (where county_name is null)
                     from '{out}/fars_county_year.parquet' group by 1 order by 1""").fetchall())
