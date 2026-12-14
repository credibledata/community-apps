"""Fetch every measured source of the dead-internet-theory app into a raw directory.

Usage: python3 -I pipeline/fetch.py /tmp/raw [--skip-stackoverflow] [--only=wikimedia,stackoverflow]
Needs network; no keys. Writes JSON lines per source:
  wm_pageviews.jsonl   Wikimedia pageviews, monthly, by project and agent (user, spider, automated), 2016-01 on
  wm_edits.jsonl       Wikimedia edits, monthly, by project and editor type (user, anonymous, group-bot, name-bot), 2010-01 on
  wm_article.jsonl     Monthly user views of the English "Dead Internet theory" article
  pubmed.jsonl         PubMed records per publication year matching a word in title/abstract, plus all records
  stackoverflow.jsonl  Stack Overflow questions created per month (Stack Exchange API, filter=total)
"""
import json, sys, time, urllib.request, urllib.parse, os, datetime

UA = "credible-community-app/0.1 (https://community.credibledata.com; dead-internet-theory)"
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/raw"
os.makedirs(OUT, exist_ok=True)

PROJECTS = ["all-projects", "wikidata", "commons.wikimedia"] + [f"{c}.wikipedia" for c in (
    "en de ja es ru fr it zh pt pl fa nl ar tr id uk vi he ko sv cs hu fi th ro no da el bn hi "
    "ca sr bg ms hr sk et lt sl simple eo eu uz az ka hy ur ta arz ceb sh tl".split())]

def get(url, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, None
            time.sleep(2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError("failed " + url)

def wikimedia():
    end = datetime.date.today().replace(day=1).strftime("%Y%m%d")  # month in progress left out
    with open(f"{OUT}/wm_pageviews.jsonl", "w") as f:
        for p in PROJECTS:
            for agent in ("user", "spider", "automated"):
                st, d = get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/{p}/all-access/{agent}/monthly/2016010100/{end}00")
                for it in (d or {}).get("items", []):
                    f.write(json.dumps({"project": p, "agent": agent, "month": it["timestamp"][:8], "views": it["views"]}) + "\n")
            print("pageviews", p, flush=True)
    with open(f"{OUT}/wm_edits.jsonl", "w") as f:
        for p in PROJECTS:
            for et in ("user", "anonymous", "group-bot", "name-bot"):
                st, d = get(f"https://wikimedia.org/api/rest_v1/metrics/edits/aggregate/{p}/{et}/all-page-types/monthly/20100101/{end}")
                for it in (d or {}).get("items", []):
                    for r in it["results"]:
                        f.write(json.dumps({"project": p, "editor_type": et, "month": r["timestamp"][:10], "edits": r["edits"]}) + "\n")
            print("edits", p, flush=True)
    with open(f"{OUT}/wm_article.jsonl", "w") as f:
        for title in ("Dead_Internet_theory", "Dead_internet_theory"):
            st, d = get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{title}/monthly/2015070100/{end}00")
            for it in (d or {}).get("items", []):
                f.write(json.dumps({"title": title, "month": it["timestamp"][:8], "views": it["views"]}) + "\n")

PUBMED_TERMS = {"delve": "delve[tiab]", "delves": "delves[tiab]", "delving": "delving[tiab]",
                "delve_any": "(delve[tiab] OR delves[tiab] OR delving[tiab])",
                "control_examine": "examine[tiab]", "control_investigate": "investigate[tiab]",
                "intricate": "intricate[tiab]", "showcasing": "showcasing[tiab]",
                "all_with_abstract": "hasabstract", "all_records": "all[sb]"}

def pubmed():
    with open(f"{OUT}/pubmed.jsonl", "w") as f:
        for year in range(2000, datetime.date.today().year + 1):
            for key, term in PUBMED_TERMS.items():
                q = urllib.parse.quote(f"({term}) AND {year}[dp]")
                st, d = get(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={q}&rettype=count&retmode=json&tool=credible_community_app")
                f.write(json.dumps({"year": year, "term": key, "query": term, "count": int(d["esearchresult"]["count"])}) + "\n")
                time.sleep(0.4)  # NCBI: at most 3 requests a second without a key
            print("pubmed", year, flush=True)

def stackoverflow():
    out = open(f"{OUT}/stackoverflow.jsonl", "w")
    m = datetime.date(2008, 8, 1)
    today = datetime.date.today()
    while m <= today:
        n = (m.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
        a = int(datetime.datetime(m.year, m.month, 1, tzinfo=datetime.timezone.utc).timestamp())
        b = int(datetime.datetime(n.year, n.month, 1, tzinfo=datetime.timezone.utc).timestamp())
        st, d = get(f"https://api.stackexchange.com/2.3/questions?site=stackoverflow&fromdate={a}&todate={b - 1}&filter=total")
        out.write(json.dumps({"month": m.isoformat(), "questions": d["total"], "partial": n > today}) + "\n")
        out.flush()
        m = n
        time.sleep(0.3)
    print("stackoverflow done", flush=True)

if __name__ == "__main__":
    only = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--only=")), None)
    for name, step in (("wikimedia", wikimedia), ("pubmed", pubmed), ("stackoverflow", stackoverflow)):
        if only and name not in only:
            continue
        if name == "stackoverflow" and "--skip-stackoverflow" in sys.argv:
            continue
        step()
    print("ALL DONE", flush=True)
