"""Count GitHub public events by bot accounts in one sampled hour a month, from GH Archive.

Usage: python3 -I pipeline/fetch_gharchive.py /tmp/raw
Streams https://data.gharchive.org/YYYY-MM-15-12.json.gz (the 15th of each month, 12:00-12:59 UTC), counts
events in total, by accounts whose login ends in "[bot]" (GitHub App bots), and by logins ending in "bot" or "-bot"
(conventional bot names), without keeping the file. Writes gharchive.jsonl, one row per sampled hour.
"""
import gzip, json, sys, urllib.request, datetime, os
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/raw"
UA = "credible-community-app/0.1 (https://community.credibledata.com; dead-internet-theory)"
done = set()
path = f"{OUT}/gharchive.jsonl"
if os.path.exists(path):
    done = {json.loads(l)["hour"] for l in open(path)}
out = open(path, "a")
m = datetime.date(2015, 1, 1); today = datetime.date.today()
while m < today.replace(day=1):
    hour = f"{m:%Y-%m}-15-12"
    if hour not in done:
        try:
            req = urllib.request.Request(f"https://data.gharchive.org/{hour}.json.gz", headers={"User-Agent": UA})
            tot = app = named = 0; actors = set(); app_actors = set()
            with urllib.request.urlopen(req, timeout=300) as r, gzip.GzipFile(fileobj=r) as g:
                for line in g:
                    try:
                        e = json.loads(line)
                    except Exception:
                        continue
                    login = (e.get("actor") or {}).get("login", "")
                    tot += 1; actors.add(login)
                    if login.endswith("[bot]"):
                        app += 1; app_actors.add(login)
                    elif login.lower().endswith("bot") or login.lower().endswith("-bot"):
                        named += 1
            out.write(json.dumps({"hour": hour, "month": f"{m:%Y-%m}-01", "events": tot, "app_bot_events": app,
                                  "named_bot_events": named, "actors": len(actors), "app_bot_actors": len(app_actors)}) + "\n")
            out.flush(); print("gh", hour, tot, app, named, flush=True)
        except Exception as ex:
            print("gh FAIL", hour, ex, flush=True)
    m = (m.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
print("GH DONE", flush=True)
