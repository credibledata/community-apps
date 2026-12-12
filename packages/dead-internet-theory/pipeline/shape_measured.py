"""Shape the measured sources fetched by pipeline/fetch.py and pipeline/fetch_gharchive.py.

Usage: python3 -I pipeline/shape_measured.py /tmp/raw /tmp/shaped
Writes Parquet, one file per managed table:
  wikimedia.parquet      project, month (date), metric ('views' or 'edits'), agent, value
                         views agents: user, spider, automated (automated exists only from 2020-04);
                         edits agents: user, anonymous, group-bot, name-bot.
  projects.parquet       project, project_name, language, kind
  pubmed.parquet         year, term, query, records
  stackoverflow.parquet  month, questions, is_partial
  gharchive.parquet      month, sample_hour, events, app_bot_events, named_bot_events, actors, app_bot_actors
  article_views.parquet  month, views (both spellings of the English "Dead Internet theory" title summed)
Months still in progress on the fetch date are flagged is_partial (Stack Overflow, article views) or dropped
(Wikimedia, which the fetch already stops at the last whole month).
"""
import sys, os, duckdb
RAW, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
con = duckdb.connect()
LANG = dict(en="English", de="German", ja="Japanese", es="Spanish", ru="Russian", fr="French", it="Italian",
    zh="Chinese", pt="Portuguese", pl="Polish", fa="Persian", nl="Dutch", ar="Arabic", tr="Turkish",
    id="Indonesian", uk="Ukrainian", vi="Vietnamese", he="Hebrew", ko="Korean", sv="Swedish", cs="Czech",
    hu="Hungarian", fi="Finnish", th="Thai", ro="Romanian", no="Norwegian (Bokmål)", da="Danish", el="Greek",
    bn="Bengali", hi="Hindi", ca="Catalan", sr="Serbian", bg="Bulgarian", ms="Malay", hr="Croatian",
    sk="Slovak", et="Estonian", lt="Lithuanian", sl="Slovenian", simple="Simple English", eo="Esperanto",
    eu="Basque", uz="Uzbek", az="Azerbaijani", ka="Georgian", hy="Armenian", ur="Urdu", ta="Tamil",
    arz="Egyptian Arabic", ceb="Cebuano", sh="Serbo-Croatian", tl="Tagalog")
rows = [("all-projects", "All Wikimedia projects", None, "all")]
rows += [("wikidata", "Wikidata", None, "other"), ("commons.wikimedia", "Wikimedia Commons", None, "other")]
rows += [(f"{k}.wikipedia", f"{v} Wikipedia", v, "wikipedia") for k, v in LANG.items()]
con.execute("create table projects(project varchar, project_name varchar, language varchar, kind varchar)")
con.executemany("insert into projects values (?,?,?,?)", rows)
con.execute(f"copy projects to '{OUT}/projects.parquet'")

con.execute(f"""copy (
  select project, strptime(month, '%Y%m%d')::date as month, 'views' as metric, agent, views::bigint as value
  from read_json('{RAW}/wm_pageviews.jsonl', columns={{project:'varchar',agent:'varchar',month:'varchar',views:'bigint'}})
  union all
  -- the edits API names projects with their domain; map back to the pageviews name
  select regexp_replace(regexp_replace(project, '\\.org$', ''), '^commons\\.wikimedia$', 'commons.wikimedia') ,
         month::date, 'edits', editor_type, edits::bigint
  from read_json('{RAW}/wm_edits.jsonl', columns={{project:'varchar',editor_type:'varchar',month:'varchar',edits:'bigint'}})
) to '{OUT}/wikimedia.parquet'""")
con.execute(f"""copy (select year::int as year, term, query, count::bigint as records
  from read_json('{RAW}/pubmed.jsonl')) to '{OUT}/pubmed.parquet'""")
con.execute(f"""copy (select month::date as month, questions::bigint as questions, partial as is_partial
  from read_json('{RAW}/stackoverflow.jsonl')) to '{OUT}/stackoverflow.parquet'""")
con.execute(f"""copy (select month::date as month, hour as sample_hour, events, app_bot_events, named_bot_events,
  actors, app_bot_actors from read_json('{RAW}/gharchive.jsonl') qualify row_number() over (partition by hour) = 1
  ) to '{OUT}/gharchive.parquet'""")
con.execute(f"""copy (select strptime(month,'%Y%m%d')::date as month, sum(views)::bigint as views,
  strptime(month,'%Y%m%d')::date >= date_trunc('month', current_date) as is_partial
  from read_json('{RAW}/wm_article.jsonl', columns={{title:'varchar',month:'varchar',views:'bigint'}})
  group by all order by 1) to '{OUT}/article_views.parquet'""")
for t in ["projects", "wikimedia", "pubmed", "stackoverflow", "gharchive", "article_views"]:
    print(t, con.execute(f"select count(*) from '{OUT}/{t}.parquet'").fetchone()[0])
