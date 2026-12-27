"""Shape the Consolidated Screening List and the BIS Federal Register documents into the app's refreshed tables.

Reads  <raw>/csl.csv and <raw>/fr_*.json (from pipeline/fetch.sh).
Writes <out>/listings.parquet, listing_countries.parquet, listing_notices.parquet, notices.parquet.

    python3 -I pipeline/shape_lists.py /tmp/raw /tmp/shaped

What it keeps:
- Organisations only. Entries typed Individual are dropped, and on the lists with no type column (Entity List,
  Denied Persons, ITAR Debarred, Unverified, Military End User, Nonproliferation) a name with no organisation marker
  (Co., Ltd, Institute, GmbH, Technology, ...) is dropped as a person's. A few companies with bare names go with them.
- No addresses: only the ISO 3166 alpha-2 country code at the end of each address, one row per entry and country.
- No dates of birth, nationalities, ids or free-text remarks.
"""
import glob
import json
import os
import re
import sys

import duckdb

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

ORG = (r"(\bco\b|co\.|compan|ltd|limited|\binc\b|inc\.|corp|llc|gmbh|group|institut|universit|academy|bureau|"
       r"cent(er|re)|factory|plant|s\.a\.|\bsa\b|technolog|tech\b|electr|industr|trad|research|laborator|enterprise|"
       r"bhd|pte|ministry|department|organi[sz]ation|\bjsc\b|\booo\b|\bao\b|\bpao\b|\bzao\b|\bllp\b|holding|import|"
       r"export|system|service|solution|engineer|aviation|aero|force|army|navy|school|international|works|bank|"
       r"logistic|shipping|\bfze\b|\bfzco\b|\bfzc\b|\bdmcc\b|\bltda\b|\bs\.?r\.?l\b|\bb\.?v\.?|\bag\b|\bkg\b|\bsas\b|"
       r"\boy\b|\bou\b|\bab\b|\bas\b|\bplc\b|\bpvt\b|\bnv\b|\bspa\b|sp\. ?z|foundation|"
       r"computer|zone|store|shop|network|marine|energy|power|semiconductor|micro|device|software|digital|data|cloud|"
       r"intelligen|instrument|machine|metal|chemical|pharma|\bbio|nuclear|missile|defen[cs]e|space|satellite|optic|"
       r"photon|laser|radar|communicat|telecom|mobile|wireless|vision|robot|\bauto|motor|equipment|suppl|global|asia|"
       r"pacific|euro|china|hong kong|russia|iran|partner|associat|agency|office|committee|commission|council|"
       r"authority|administration|regiment|brigade|division|\bunit\b|\bbase\b|\bport\b|airline|airways|petro|\boil\b|"
       r"\bgas\b|steel|construction|develop|invest|capital|fund|management|consult|venture|studio|media|press|"
       r"\blabs?\b|\(|&)")

con = duckdb.connect()
con.execute("SET memory_limit='1GB'")
con.execute(f"create table csl as select * from read_csv('{raw}/csl.csv', all_varchar=true)")
n_in = con.execute("select count(*) from csl").fetchone()[0]

con.execute(f"""
create table l as
select
  regexp_extract(source, '\\(([^)]*)\\)', 1).replace(' List', '') as list_code,
  split_part(source, ' - ', 1).regexp_replace('\\s*\\([^)]*\\)\\s*$', '') as list_name,
  trim(split_part(source, ' - ', 2)) as agency,
  _id as entry_id,
  coalesce(type, 'Entity') as entry_type,
  trim(name) as name,
  nullif(trim(alt_names), '') as alt_names,
  case when start_date ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}$' then start_date::date
       when start_date ~ '^\\d{{1,2}}/\\d{{1,2}}/\\d{{4}}$' then strptime(start_date, '%m/%d/%Y')::date end as start_date,
  case when end_date ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}$' then end_date::date end as end_date,
  nullif(trim(license_policy), '') as license_policy,
  nullif(trim(programs), '') as programs,
  nullif(trim(federal_register_notice), '') as federal_register_notice,
  nullif(trim(source_list_url), '') as source_list_url,
  addresses
from csl
where coalesce(type, '') <> 'Individual'
  and (type is not null or regexp_matches(name, '(?i){ORG}'))
""")
n_kept = con.execute("select count(*) from l").fetchone()[0]

# Countries: the trailing two-letter code of each ';'-separated address.
rows = []
for list_code, entry_id, addresses in con.execute("select list_code, entry_id, addresses from l").fetchall():
    seen = []
    for part in (addresses or "").split(";"):
        m = re.search(r"(?:^|,)\s*([A-Z]{2})\s*$", part.strip())
        code = m and {"UK": "GB"}.get(m.group(1), m.group(1))  # a few entries write the UK as UK
        if code and code not in seen:
            seen.append(code)
    for i, c in enumerate(seen):
        rows.append((list_code, entry_id, c, i == 0))
con.execute("create table lc (list_code varchar, entry_id varchar, country_code varchar, is_first boolean)")
con.executemany("insert into lc values (?, ?, ?, ?)", rows)

# Notices: the BIS Federal Register documents.
docs = []
for f in sorted(glob.glob(f"{raw}/fr_*.json")):
    for r in json.load(open(f))["results"]:
        docs.append((r["document_number"], r.get("citation"), r.get("volume"), r.get("start_page"), r.get("end_page"),
                     r.get("type"), r.get("title"), r.get("publication_date"), r.get("effective_on"),
                     r.get("html_url"), r.get("abstract")))
con.execute("""create table d (document_number varchar, citation varchar, volume int, start_page int, end_page int,
  doc_type varchar, title varchar, publication_date date, effective_on date, html_url varchar, abstract varchar)""")
con.executemany("insert into d values (?,?,?,?,?,?,?,?,?,?,?)", docs)
con.execute("create table d1 as select * from d qualify row_number() over (partition by document_number) = 1")

# What each notice is about, from its title and abstract, first match wins.
THEMES = [
    ("Russia and Belarus", r"russia|belarus|ukrain|crimea"),
    ("Iran", r"\biran"),
    ("Advanced chips and AI", r"semiconductor|advanced computing|supercomput|artificial intelligence|\bai\b|integrated circuit|chip"),
    ("China's military", r"military[- ]civil fusion|people's liberation army|\bpla\b|military end[- ]use|military modernization"),
    ("Human rights and surveillance", r"human rights|xinjiang|uyghur|uighur|surveillance|repression"),
    ("Pakistan and missiles", r"pakistan|missile|ballistic|unmanned aerial|drone|\buav"),
]
con.execute("create table themes (theme varchar, pat varchar, ord int)")
con.executemany("insert into themes values (?, ?, ?)", [(t, p, i) for i, (t, p) in enumerate(THEMES)])
con.execute("""create table d2 as
select d1.*, coalesce((select theme from themes
  where regexp_matches(lower(coalesce(d1.title,'') || ' ' || coalesce(d1.abstract,'')), pat) order by ord limit 1),
  'Other national security') as theme,
  regexp_matches(lower(d1.title), 'entity list') as is_entity_list_rule
from d1""")

# Listing to notice: each '<vol> FR <page>' citation, matched to the document whose pages hold it
# (the latest-starting one when two share a boundary page).
cites = []
for list_code, entry_id, notice in con.execute(
        "select list_code, entry_id, federal_register_notice from l where federal_register_notice is not null").fetchall():
    seen = set()
    for v, p in re.findall(r"(\d+)\s*FR\s*(\d+)", notice):
        if (v, p) not in seen:
            seen.add((v, p))
            cites.append((list_code, entry_id, f"{int(v)} FR {int(p)}", int(v), int(p), len(seen)))
con.execute("create table c (list_code varchar, entry_id varchar, citation varchar, volume int, page int, seq int)")
con.executemany("insert into c values (?,?,?,?,?,?)", cites)
con.execute("""create table ln as
select c.list_code, c.entry_id, c.citation, c.seq,
  (select document_number from d2 where d2.volume = c.volume and c.page between d2.start_page and d2.end_page
   order by d2.start_page desc limit 1) as document_number
from c""")

con.execute(f"""copy (select list_code, list_name, agency, entry_id, entry_type, name, alt_names, start_date, end_date,
  license_policy, programs, federal_register_notice, source_list_url,
  (select country_code from lc where lc.list_code = l.list_code and lc.entry_id = l.entry_id and is_first) as country_code from l order by list_code, entry_id) to '{out}/listings.parquet'""")
con.execute(f"copy (select list_code, entry_id, country_code from lc order by all) to '{out}/listing_countries.parquet'")
con.execute(f"copy (select list_code, entry_id, citation, seq, document_number from ln order by all) to '{out}/listing_notices.parquet'")
con.execute(f"""copy (select document_number, citation, volume, start_page, end_page, doc_type, title, publication_date,
  effective_on, html_url, abstract, theme, is_entity_list_rule from d2 order by document_number)
  to '{out}/notices.parquet'""")

def count(t):
    return con.execute(f"select count(*) from {t}").fetchone()[0]
print(f"screening list: {n_in} entries in, {n_kept} organisations kept, {n_in - n_kept} individuals dropped")
print(f"listing_countries: {count('lc')} rows; entries with no country: "
      f"{con.execute('select count(*) from l where not exists (select 1 from lc where lc.list_code=l.list_code and lc.entry_id=l.entry_id)').fetchone()[0]}")
print(f"listing_notices: {count('ln')} citations, {con.execute('select count(*) from ln where document_number is null').fetchone()[0]} unmatched")
print(f"notices: {count('d2')} documents ({len(docs)} fetched)")
