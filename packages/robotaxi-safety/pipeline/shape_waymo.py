"""Shape Waymo's Safety Impact data hub files (through September 2026).

Reads  <raw>/w1.csv (rider-only miles by location), <raw>/w2.csv (each crash with its NHTSA SGO report ID and its
       outcome groups), <raw>/w3.csv (crash counts and rates against human benchmarks), <raw>/county_names.txt.
Writes <out>/waymo_miles.parquet, <out>/waymo_crashes.parquet, <out>/waymo_benchmarks.parquet.

Locations are counties, or Waymo's groups of them ("Atlanta Area", "San Francisco Bay Area", "All Locations
(mileage blended)"), which get no county FIPS. waymo_benchmarks keeps the dynamic (spatially adjusted) benchmark
rows Waymo shows on its hub, for four outcomes, with the counts and miles behind each rate.

    python3 -I pipeline/shape_waymo.py /tmp/raw /tmp/shaped
"""
import sys
import duckdb

raw, out = sys.argv[1], sys.argv[2]
con = duckdb.connect()
con.execute(f"""create table cn as select STATEFP||COUNTYFP fips, replace(COUNTYNAME, ' County', '') county, STATE st
                from read_csv('{raw}/county_names.txt', delim='|', all_varchar=true)""")
# The counties Waymo names, by state, so a name shared by two states (Orange, Dallas) resolves once.
con.execute("""create table loc as select * from (values
  ('Maricopa','AZ','Phoenix'),('Los Angeles','CA','Los Angeles'),('San Francisco','CA','San Francisco'),
  ('San Mateo','CA','San Francisco Bay Area'),('Santa Clara','CA','San Francisco Bay Area'),
  ('San Diego','CA','San Diego'),('Denver','CO','Denver'),('Hillsborough','FL','Tampa'),('Miami-Dade','FL','Miami'),
  ('Orange','FL','Orlando'),('DeKalb','GA','Atlanta Area'),('Fulton','GA','Atlanta Area'),('Clayton','GA','Atlanta Area'),
  ('Clark','NV','Las Vegas'),('Davidson','TN','Nashville'),('Bexar','TX','San Antonio'),('Dallas','TX','Dallas'),
  ('Harris','TX','Houston'),('Travis','TX','Austin')) t(county, st, metro)""")
con.execute("create table locf as select loc.*, cn.fips from loc join cn using (county, st)")

con.execute(f"""copy (
  select m."County Name" as location, l.fips as county_fips, l.metro,
         m."Waymo RO Miles (Millions)" * 1e6 as rider_only_miles
  from read_csv('{raw}/w1.csv') m left join locf l on l.county = m."County Name"
) to '{out}/waymo_miles.parquet'""")

con.execute(f"""copy (
  select w."SGO Report ID" as report_id, w."SGO Report Version" as report_version,
         strptime(w."Year Month"::varchar, '%Y%m')::date as crash_month,
         l.fips as county_fips, w.County as county, w."Road Type" as road_type, w."Crash Type" as crash_type,
         w."Is Police-Reported" as police_reported, w."Is Any-Injury-Reported" as any_injury,
         w."Is Any Vehicle Airbag Deployment" as any_airbag, w."Is Ego Vehicle Airbag Deployment" as waymo_airbag,
         w."Is Suspected Serious Injury+" as serious_injury, w."Is Any Fatal Injury" as fatal
  from read_csv('{raw}/w2.csv', types={{'Is Suspected Serious Injury+': 'VARCHAR'}}) w
  left join locf l on l.county = w.County
) to '{out}/waymo_crashes.parquet'""")

con.execute(f"""copy (
  select b.Outcome as outcome, b."County Name" as location, l.fips as county_fips,
         b."Grouping Type" = 'All Crashes' as all_crash_types, b."Conflict Partner Type Group" as crash_type,
         b."Waymo Count" as waymo_crashes, b."Predicted Benchmark Count" as benchmark_crashes,
         b."Waymo IPMM" as waymo_per_million, b."Waymo IPMM CI Lower" as waymo_per_million_lo,
         b."Waymo IPMM CI Upper" as waymo_per_million_hi, b."Benchmark IPMM" as benchmark_per_million,
         b."Waymo Percent Reduction" as reduction, b."Waymo Percent Reduction CI Lower" as reduction_lo,
         b."Waymo Percent Reduction CI Upper" as reduction_hi
  from read_csv('{raw}/w3.csv') b left join locf l on l.county = b."County Name"
  where b."Benchmark Comparison" in ('Any-injury-reported', 'Any Airbag Deployment',
                                     'Suspected Serious Injury+', 'Police-reported')
) to '{out}/waymo_benchmarks.parquet'""")

for t in ("waymo_miles", "waymo_crashes", "waymo_benchmarks"):
    print(t, con.execute(f"select count(*) from '{out}/{t}.parquet'").fetchall())
print(con.execute(f"select location from '{out}/waymo_miles.parquet' where county_fips is null").fetchall())
print(con.execute(f"select count(*) from '{out}/waymo_crashes.parquet' where county_fips is null").fetchall())
