"""pm_news_daily: GDELT article counts per day for each tracked question's search terms.

Source: GDELT DOC 2.0 API, mode=timelinevolraw (matching articles per day and all monitored articles that day),
from the question's first market open (no earlier than 2017-01-01, the API's start) to yesterday.
GDELT asks for one request every 5 seconds; this waits 8 between requests and 90 after a refusal, for up
to four hours in all. One cached response per
question under data-local/raw/open/gdelt/. Licence: unrestricted use with a citation and link to gdeltproject.org.
"""
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, UA, db, write_table  # noqa: E402

D = RAW / "gdelt"
D.mkdir(parents=True, exist_ok=True)
API = "https://api.gdeltproject.org/api/v2/doc/doc"
GAP = 8
THROTTLED_WAIT = 90
DEADLINE = time.time() + 4 * 3600  # give up after four hours of refusals
CACHED_ONLY = "--cached-only" in sys.argv  # build the table from the responses already cached


def request(query, start, end):
    """GDELT's query parameters: matching articles a day from start to end (dates)."""
    return {"query": query, "mode": "timelinevolraw", "format": "json",
            "startdatetime": start.strftime("%Y%m%d000000"), "enddatetime": end.strftime("%Y%m%d235959")}


def window(first_open):
    """The first day to ask for: the question's first market open, no earlier than GDELT's start."""
    return max(first_open.date() if first_open else date(2017, 1, 1), date(2017, 1, 1))


def rows(slug, query, d):
    """pm_news_daily rows from one GDELT response."""
    tl = d.get("timeline") or []
    if not tl:
        return []
    return [dict(slug=slug, day_utc=datetime.strptime(pt["date"][:8], "%Y%m%d").date(), articles=int(pt["value"]),
                 all_articles=pt.get("norm"), query=query) for pt in tl[0].get("data", [])]


def fetch(slug, query, start, end):
    p = D / f"{slug}.json"
    if p.exists():
        return json.loads(p.read_text())
    if CACHED_ONLY:
        raise RuntimeError(f"{slug}: not fetched yet (run without --cached-only to fetch)")
    params = request(query, start, end)
    global DEADLINE
    txt = ""
    while time.time() < DEADLINE:
        time.sleep(GAP)
        try:
            r = requests.get(API, params=params, headers={"User-Agent": UA}, timeout=120)
        except requests.RequestException as e:
            txt = str(e)
            continue
        txt = r.text.strip()
        if r.status_code == 200 and txt.startswith("{"):
            d = r.json()
            if d.get("timeline"):
                p.write_text(json.dumps(d))
                return d
            # "{}" or an empty body: every query here matches something, so treat it as a refusal and retry
        time.sleep(THROTTLED_WAIT)  # throttled: wait well past GDELT's 5-second rule before the next try
    raise RuntimeError(f"GDELT kept refusing {slug}: {txt[:200]}")


def main():
    con = db()
    qs = con.execute(f"select slug, first_open_ts, gdelt_query from '{TABLES}/pm_tracked_questions.parquet' order by slug").fetchall()
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    out, failed = [], []
    for slug, first, q in qs:
        start = window(first)
        try:
            d = fetch(slug, q, start, end)
        except RuntimeError as e:
            failed.append(slug)
            print(e, flush=True)
            continue
        r = rows(slug, q, d)
        if not r:
            continue
        out += r
        print(slug, len(r), flush=True)
    print("failed:", failed)
    con.register("n", pa.Table.from_pylist(out))
    write_table(con, """select slug, day_utc, articles::BIGINT articles, all_articles::BIGINT all_articles,
        articles / nullif(all_articles, 0) * 1e6 as per_million, query,
        'GDELT Project DOC 2.0 API (https://www.gdeltproject.org/)' source from n""",
                "pm_news_daily", ["slug", "day_utc"])


if __name__ == "__main__":
    main()
