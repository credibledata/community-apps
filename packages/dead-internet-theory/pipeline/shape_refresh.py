"""Shape one refresh run: the Wikimedia, article-view and Stack Overflow tables, each written whole, every row
stamped with the run's built_at, and manifest.json for the refresh job's check.

Usage: python3 -I pipeline/shape_refresh.py RAW OUT BUILT_AT
"""
import json, os, sys, duckdb
RAW, OUT, BUILT_AT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
con = duckdb.connect()
con.execute("SET memory_limit='1GB'")
B = f"timestamp '{BUILT_AT}' as built_at"
con.execute(f"""copy (
  select project, strptime(month, '%Y%m%d')::date as month, 'views' as metric, agent, views::bigint as value, {B}
  from read_json('{RAW}/wm_pageviews.jsonl', columns={{project:'varchar',agent:'varchar',month:'varchar',views:'bigint'}})
  union all
  select regexp_replace(project, '\\.org$', ''), month::date, 'edits', editor_type, edits::bigint, {B}
  from read_json('{RAW}/wm_edits.jsonl', columns={{project:'varchar',editor_type:'varchar',month:'varchar',edits:'bigint'}})
) to '{OUT}/wikimedia.parquet'""")
con.execute(f"""copy (select month::date as month, questions::bigint as questions, partial as is_partial, {B}
  from read_json('{RAW}/stackoverflow.jsonl')) to '{OUT}/stackoverflow.parquet'""")
con.execute(f"""copy (select strptime(month,'%Y%m%d')::date as month, sum(views)::bigint as views,
  strptime(month,'%Y%m%d')::date >= date_trunc('month', current_date) as is_partial, {B}
  from read_json('{RAW}/wm_article.jsonl', columns={{title:'varchar',month:'varchar',views:'bigint'}})
  group by all order by 1) to '{OUT}/article_views.parquet'""")
last = con.execute(f"select max(month) from '{OUT}/wikimedia.parquet' where metric = 'views' and project = 'all-projects'").fetchone()[0]
manifest = {"built_at": BUILT_AT, "data_through": last.strftime("%B %Y"), "tables": [
  # 55 projects x 3 view agents and 4 edit types; grows by about 385 rows a month
  {"table": "wikimedia", "file": "wikimedia.parquet", "key": ["project", "month", "metric", "agent", "built_at"],
   "min_rows": 62000, "max_rows": 80000},
  {"table": "stackoverflow", "file": "stackoverflow.parquet", "key": ["month", "built_at"], "min_rows": 220, "max_rows": 280},
  {"table": "article_views", "file": "article_views.parquet", "key": ["month", "built_at"], "min_rows": 45, "max_rows": 100}]}
json.dump(manifest, open(f"{OUT}/manifest.json", "w"), indent=1)
for t in manifest["tables"]:
    print(t["table"], con.execute(f"select count(*) from '{OUT}/{t['file']}'").fetchone()[0])
print("data through", manifest["data_through"])
