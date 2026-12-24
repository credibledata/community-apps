"""Shape the BLS Quarterly Census of Employment and Wages, industry 722 (food services and drinking places).

Reads  <raw>/qcew/<year>q<qtr>.csv, one file per quarter from the QCEW open data API.
Writes <out>/qcew.parquet, one row per
       place and quarter: the nation, each state and each county, private ownership only.

Kept: area_fips, level (nation, state, county), year, qtr, disclosed, establishments, the three monthly job
counts, total quarterly wages and the average weekly wage. Dropped: other ownerships (government-run restaurants,
under 2% of establishments), location quotients, over-the-year changes (the model recomputes them), taxable wages
and contributions. A county row BLS suppresses for confidentiality still counts its establishments but shows 0
jobs and wages: `disclosed` is false there, and jobs and wages are written blank, not 0.

Run from the package root:
  uv run --with duckdb python -I pipeline/shape_qcew.py /tmp/raw /tmp/shaped
"""
import sys
import duckdb

raw, out = (sys.argv[1:] + ["/tmp/raw", "/tmp/shaped"])[:2]
con = duckdb.connect()
con.execute("SET memory_limit='1GB'")
con.execute(f"""
create table q as
select
  area_fips,
  case agglvl_code when 15 then 'nation' when 55 then 'state' else 'county' end as level,
  year::int as year,
  qtr::int as qtr,
  coalesce(disclosure_code, '') <> 'N' as disclosed,
  qtrly_estabs::int as establishments,
  case when coalesce(disclosure_code, '') = 'N' then null else month1_emplvl::int end as jobs_m1,
  case when coalesce(disclosure_code, '') = 'N' then null else month2_emplvl::int end as jobs_m2,
  case when coalesce(disclosure_code, '') = 'N' then null else month3_emplvl::int end as jobs_m3,
  case when coalesce(disclosure_code, '') = 'N' then null else total_qtrly_wages::bigint end as wages,
  case when coalesce(disclosure_code, '') = 'N' then null else avg_wkly_wage::int end as avg_weekly_wage
from read_csv('{raw}/qcew/*.csv', types={{'area_fips': 'VARCHAR', 'disclosure_code': 'VARCHAR'}}, union_by_name=true)
where own_code = 5 and agglvl_code in (15, 55, 75)
  and area_fips not like '%999'   -- 'unknown or undefined' county within a state
""")
print(con.execute("select level, count(*), min(year*10+qtr), max(year*10+qtr), sum(establishments) from q group by 1").fetchall())
con.execute(f"copy (select * from q order by year, qtr, area_fips) to '{out}/qcew.parquet'")
