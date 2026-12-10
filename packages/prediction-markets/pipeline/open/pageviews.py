"""pm_pageviews_daily: Wikimedia daily pageviews (en.wikipedia, all access, human users) for each tracked
question's articles, from the question's first market open (or 2015-07-01, the API's start) to yesterday.

Source: Wikimedia REST API per-article pageviews, CC0. One request per article; redirects are not followed by
the API, so each title was chosen as the article's current name. A 404 means the article does not exist (or has
no views) and is recorded in data-local/work/open/pageviews_missing.json.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, WORK, RateLimiter, db, get, write_table  # noqa: E402

D = RAW / "wikimedia"
D.mkdir(parents=True, exist_ok=True)
API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{a}/daily/{s}/{e}"
lim = RateLimiter(100, min_gap=0.2)


def main():
    con = db()
    qs = con.execute(f"select slug, first_open_ts, wikipedia_articles from '{TABLES}/pm_tracked_questions.parquet'").fetchall()
    end = (datetime.now(timezone.utc).date() - timedelta(days=1)).strftime("%Y%m%d")
    rows, missing = [], []
    for slug, first, arts in qs:
        start = max(first.date() if first else date(2015, 7, 1), date(2015, 7, 1)).strftime("%Y%m%d")
        for a in arts:
            p = D / f"{a.replace('/', '_')}.json"
            if not p.exists():
                r = get(API.format(a=quote(a, safe=""), s="20150701", e=end), limiter=lim, ok404=True)
                p.write_text(json.dumps(r or {"items": []}))
            items = json.loads(p.read_text()).get("items", [])
            if not items:
                missing.append({"slug": slug, "article": a})
            for it in items:
                d = it["timestamp"][:8]
                if d >= start:
                    rows.append(dict(slug=slug, article=a, day_utc=datetime.strptime(d, "%Y%m%d").date(), views=it["views"]))
    (WORK / "pageviews_missing.json").write_text(json.dumps(missing, indent=1))
    print("missing articles:", missing)
    con.register("v", pa.Table.from_pylist(rows))
    write_table(con, """select slug, article, day_utc, views::BIGINT views, 'en.wikipedia' project, 'user' agent,
        'Wikimedia Foundation pageviews API (CC0)' source from v""", "pm_pageviews_daily", ["slug", "article", "day_utc"])


if __name__ == "__main__":
    main()
