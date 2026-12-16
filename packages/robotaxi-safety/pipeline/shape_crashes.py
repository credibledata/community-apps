"""Shape NHTSA's Standing General Order crash reports for automated driving systems, one row per report.

Reads  <raw>/sgo_ads.csv (NHTSA), <raw>/w2.csv (Waymo crash list with county), <raw>/place_county.txt and
       <raw>/county_names.txt (US Census 2020 place-by-county and county codes).
Writes <out>/crashes.parquet and <out>/places.parquet.

Keeps the latest version of each Report ID. Drops the narrative, address, latitude/longitude, ZIP code, VIN and
serial number. Each report gets a county FIPS: Waymo's own county for its report IDs, else the Census county of the
city, with a hand lookup (below) for neighbourhoods and for cities that span several counties.

    python3 -I pipeline/shape_crashes.py /tmp/raw /tmp/shaped
"""
import sys
import duckdb

raw, out = sys.argv[1], sys.argv[2]

# City spans several counties, or is a neighbourhood the Census lists under no place: the county it mostly lies in.
HAND = {
    ("Atlanta", "GA"): "13121", ("Dallas", "TX"): "48113", ("Houston", "TX"): "48201", ("Austin", "TX"): "48453",
    ("Phoenix", "AZ"): "04013", ("San Antonio", "TX"): "48029", ("Fort Worth", "TX"): "48439",
    ("Arlington", "TX"): "48439", ("Peachtree Corners", "GA"): "13135", ("Decatur", "GA"): "13089",
    ("Venice", "CA"): "06037", ("Harbor City", "CA"): "06037", ("Marina del Rey", "CA"): "06037",
    ("Kingwood", "TX"): "48201", ("Del Valle", "TX"): "48453", ("Paradise", "NV"): "32003",
    ("Spring Valley", "NV"): "32003", ("Winchester", "NV"): "32003", ("Las Vegas", "NV"): "32003",
    ("Lennox", "CA"): "06037", ("Glendale", "AZ"): "04013", ("Peoria", "AZ"): "04013",
    ("Mesa", "AZ"): "04013", ("Red Oak", "TX"): "48139", ("Hutchins", "TX"): "48113", ("Buda", "TX"): "48209",
    ("Grand Rapids", "MN"): "27061", ("Mount Pleasant", "PA"): "42129", ("Aledo", "TX"): "48367",
    ("Washington", "DC"): "11001", ("Denver", "CO"): "08031", ("New Orleans", "LA"): "22071",
    ("Philadelphia", "PA"): "42101", ("Nashville", "TN"): "47037", ("Jacksonville", "FL"): "12031",
    ("Charlotte", "NC"): "37119", ("Saint Paul", "MN"): "27123", ("Strawn", "TX"): "48363",
    ("Mountain View", "CA"): "06085", ("Edgewood", "NM"): "35049", ("Midland", "TX"): "48329",
}

con = duckdb.connect()
con.execute("SET memory_limit='1GB'")
con.execute(f"create table s as select * from read_csv('{raw}/sgo_ads.csv', all_varchar=true)")
con.execute(f"""create table cn as select STATE st, STATEFP||COUNTYFP fips, COUNTYNAME county_name
                from read_csv('{raw}/county_names.txt', delim='|', all_varchar=true)""")
con.execute(f"""create table pc as select STATE st, STATEFP||COUNTYFP fips,
                  regexp_replace(PLACENAME, ' (city|town|CDP|village|borough|municipality|city and borough|urban county|metropolitan government \\(balance\\)|consolidated government \\(balance\\)|unified government \\(balance\\))$', '') place
                from read_csv('{raw}/place_county.txt', delim='|', all_varchar=true)""")
con.execute("create table hand(city varchar, st varchar, fips varchar)")
con.executemany("insert into hand values (?,?,?)", [(c, s, f) for (c, s), f in HAND.items()])
# Waymo's county by report id
con.execute(f"""create table wc as select distinct w."SGO Report ID" rid, cn.fips
  from read_csv('{raw}/w2.csv', all_varchar=true) w
  join (values ('Arizona','AZ'),('California','CA'),('Colorado','CO'),('Florida','FL'),('Georgia','GA'),
               ('Nevada','NV'),('Tennessee','TN'),('Texas','TX')) st(name, ab) on st.name = w.State
  join cn on cn.st = st.ab and cn.county_name = w.County || ' County'""")

con.execute("""
create table latest as
select * exclude (rn) from (
  select *, row_number() over (partition by "Report ID" order by try_cast("Report Version" as int) desc,
                               "Report Submission Date" desc) rn
  from s) where rn = 1""")

con.execute("""
create table crashes as
with base as (
  select l.*, trim(l.City) city_t, trim(l.State) st_t from latest l
),
census as (
  select place, st, min(fips) fips, count(*) n from pc group by all
)
select
  "Report ID" as report_id,
  "Same Incident ID" as incident_id,
  "Reporting Entity" as company,
  "Operating Entity" as operator,
  strptime("Incident Date", '%b-%Y')::date as incident_month,
  try_cast(substr("Incident Time (24:00)", 1, 2) as int) as incident_hour,
  city_t as city,
  st_t as state,
  coalesce(wc.fips, hand.fips, case when census.n = 1 then census.fips end) as county_fips,
  case when wc.fips is not null then 'waymo' when hand.fips is not null then 'hand'
       when census.n = 1 then 'census' end as county_source,
  "Make" as make, "Model" as model,
  "Driver / Operator Type" as operator_type,
  "Roadway Type" as roadway_type,
  "Crash With" as crash_with,
  "Highest Injury Severity Alleged" as injury_severity,
  "SV Pre-Crash Movement" as av_movement,
  "CP Pre-Crash Movement" as partner_movement,
  try_cast("SV Precrash Speed (MPH)" as int) as av_speed_mph,
  "Any Air Bags Deployed?" as airbags,
  "Was Any Vehicle Towed?" as towed,
  "Within ODD?" as within_odd,
  "Narrative - CBI?" = 'Y' as narrative_redacted,
  "Weather - Rain" = 'Y' as rain,
  "Report Type" as report_type,
  try_cast("Report Version" as int) as report_version,
  wc.rid is not null as in_waymo_hub
from base
left join wc on wc.rid = base."Report ID"
left join hand on hand.city = base.city_t and hand.st = base.st_t
left join census on census.place = base.city_t and census.st = base.st_t
""")
con.execute(f"copy crashes to '{out}/crashes.parquet'")

con.execute("""create table places as
  select cn.fips county_fips, cn.county_name, cn.st state, n.state_name
  from cn join (values ('AZ','Arizona'),('CA','California'),('CO','Colorado'),('FL','Florida'),('GA','Georgia'),
     ('NV','Nevada'),('TN','Tennessee'),('TX','Texas'),('DC','District of Columbia'),('LA','Louisiana'),
     ('PA','Pennsylvania'),('MN','Minnesota'),('NC','North Carolina'),('MI','Michigan'),('NM','New Mexico'),
     ('AR','Arkansas')) n(st, state_name) on n.st = cn.st
  where cn.fips in (select county_fips from crashes)""")
con.execute(f"copy places to '{out}/places.parquet'")

print(con.execute("select count(*), count(distinct report_id), count(county_fips) from crashes").fetchall())
print(con.execute("select county_source, count(*) from crashes group by 1").fetchall())
print(con.execute("select city, state, count(*) from crashes where county_fips is null group by all order by 3 desc").fetchall())
print(con.execute("select count(*) from places").fetchall())
