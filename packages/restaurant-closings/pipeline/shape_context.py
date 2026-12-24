"""Shape the tables that join the QCEW counts: places, population, minimum wages and the 2024 vote.

Reads  <raw>/co-est2020.csv and <raw>/co-est2025.csv (Census county population estimates),
       <raw>/minwage.html (Department of Labor, state minimum wage history),
       <raw>/president-2024-state.csv (MIT Election Data and Science Lab).
Writes <out>/places.parquet      one row per nation, state and county: area_fips, level, name, state_fips, state_name, state_abbr
       <out>/population.parquet  area_fips, year, population (2014 to 2025; the 2010s vintage for 2014 to 2019, the
                                 2020s vintage from 2020; the nation and states are sums of their counties)
       <out>/states.parquet      state_fips, state_abbr, harris_share, trump_share, lean ('blue' or 'red'), votes_total
       <out>/min_wage.parquet    state_fips, year, min_wage (the state rate in force on January 1, the federal $7.25
                                 where a state has none or a lower one; DC included; 2014 to 2024)

Run from the package root:
  uv run --with duckdb python -I pipeline/shape_context.py /tmp/raw /tmp/shaped
"""
import html
import re
import sys
import duckdb

raw, out = (sys.argv[1:] + ["/tmp/raw", "/tmp/shaped"])[:2]
con = duckdb.connect()
con.execute("SET memory_limit='1GB'")

pop = lambda f: f"read_csv('{raw}/{f}', types={{'STATE':'VARCHAR','COUNTY':'VARCHAR','SUMLEV':'VARCHAR'}}, encoding='latin-1')"
con.execute(f"""
create table counties as
select STATE || COUNTY as area_fips, STATE as state_fips, STNAME as state_name, CTYNAME as name,
  right(k, 4)::int as year, pop::int as population
from (
  unpivot (select STATE, COUNTY, STNAME, CTYNAME, POPESTIMATE2014, POPESTIMATE2015, POPESTIMATE2016, POPESTIMATE2017,
                  POPESTIMATE2018, POPESTIMATE2019 from {pop('co-est2020.csv')} where SUMLEV = '050')
  on columns('POPESTIMATE.*') into name k value pop
  union all by name
  unpivot (select STATE, COUNTY, STNAME, CTYNAME, POPESTIMATE2020, POPESTIMATE2021, POPESTIMATE2022, POPESTIMATE2023,
                  POPESTIMATE2024, POPESTIMATE2025 from {pop('co-est2025.csv')} where SUMLEV = '050')
  on columns('POPESTIMATE.*') into name k value pop
)
""")
con.execute("""
create table population as
select area_fips, year, population from counties
union all select state_fips || '000', year, sum(population) from counties group by all
union all select 'US000', year, sum(population) from counties group by all
""")

con.execute(f"""
create table votes as
select state_fips, any_value(state_po) as state_abbr,
  sum(votes) filter (party_simplified = 'DEMOCRAT') / any_value(totalvotes) as harris_share,
  sum(votes) filter (party_simplified = 'REPUBLICAN') / any_value(totalvotes) as trump_share,
  any_value(totalvotes) as votes_total
from read_csv('{raw}/president-2024-state.csv', types={{'state_fips':'VARCHAR'}})
where (mode = 'TOTAL' or mode = 'NA' or mode is null) and writein = false   -- Arizona reports only mode NA
group by 1
""")
con.execute("create table states as select *, case when harris_share > trump_share then 'blue' else 'red' end as lean from votes")

# Department of Labor minimum wage history: six HTML tables of state by year.
page = open(f"{raw}/minwage.html", encoding="utf-8").read()
cell = lambda c: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
names = dict(con.execute("select distinct state_name, state_fips from counties").fetchall())
rows = []
for table in re.findall(r"<table.*?</table>", page, re.S):
    trs = [[cell(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)] for tr in re.findall(r"<tr.*?</tr>", table, re.S)]
    years = [int(h[:4]) for h in trs[0][1:]]
    for tr in trs[1:]:
        if tr and tr[0] in names:
            for year, value in zip(years, tr[1:]):
                m = re.search(r"\d+\.\d+", value.replace("$", ""))
                if year >= 2014:
                    rows.append((names[tr[0]], year, float(m.group()) if m else None))
con.execute("create table mw (state_fips varchar, year int, rate double)")
con.executemany("insert into mw values (?, ?, ?)", rows)
con.execute("create table min_wage as select state_fips, year, greatest(coalesce(rate, 0), 7.25) as min_wage, rate is not null as state_rate from mw")

con.execute("""
create table places as
select 'US000' as area_fips, 'nation' as level, 'United States' as name, null as state_fips, null as state_name, null as state_abbr
union all
select distinct c.state_fips || '000', 'state', c.state_name, c.state_fips, c.state_name, s.state_abbr from counties c left join states s using (state_fips)
union all
select * from (select distinct on (area_fips) area_fips, 'county', name, c.state_fips, c.state_name, s.state_abbr
from counties c left join states s using (state_fips) order by area_fips, year desc)
""")

for t in ["places", "population", "states", "min_wage"]:
    print(t, con.execute(f"select count(*) from {t}").fetchone())
    con.execute(f"copy {t} to '{out}/{t}.parquet'")
print(con.execute("select lean, count(*) from states group by 1").fetchall())
print(con.execute("select year, count(*), count(*) filter (state_rate) from min_wage group by 1 order by 1").fetchall())
