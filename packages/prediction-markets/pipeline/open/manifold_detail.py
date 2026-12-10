"""Fetch the full market (answers, per-answer resolutions, topics) from GET /v0/market/{id}.

Targets: resolved mana markets with at least 20 traders that are multiple choice (answers are not in the
listing), or were created after the markets dump (2024-07-06, so no topics from the dump) and were not tagged
by the topic sweep (manifold_topics.py). Also any ids given on the command line. Biggest markets first.
Output: data-local/raw/open/manifold/detail/chunk-NNNNN.jsonl.gz. Checkpoint: work/open/manifold_detail.done.
"""
import gzip
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, WORK, RateLimiter, db, get  # noqa: E402

API = "https://api.manifold.markets/v0/market/"
OUT = RAW / "manifold" / "detail"
OUT.mkdir(parents=True, exist_ok=True)
DONE = WORK / "manifold_detail.done"
MARKETS_DUMP_CUT = 1720224000000  # 2024-07-06
lim = RateLimiter(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 420)
lock = threading.Lock()


def slim(d):
    d.pop("creatorAvatarUrl", None)
    d.pop("description", None)
    if d.get("textDescription"):
        d["textDescription"] = d["textDescription"][:4000]
    for a in d.get("answers") or []:
        a.pop("avatarUrl", None)
    return d


def targets(extra):
    con = db()
    rows = [r[0] for r in con.execute(f"""
        with tagged as (select distinct id from read_json('{RAW}/manifold/topics/*.jsonl.gz',
                          format='newline_delimited', columns={{id: 'VARCHAR', createdTime: 'BIGINT'}}))
        select id from '{WORK}/manifold_api_markets.parquet'
        where isResolved and uniqueBettorCount >= 20 and coalesce(token, 'MANA') = 'MANA'
          and outcomeType in ('BINARY', 'MULTIPLE_CHOICE', 'PSEUDO_NUMERIC')
          and (outcomeType = 'MULTIPLE_CHOICE'
               or (createdTime >= {MARKETS_DUMP_CUT} and id not in (select id from tagged)))
        order by uniqueBettorCount desc, id""").fetchall()]
    return extra + rows


def main():
    extra = [a for a in sys.argv[1:] if not a.isdigit()]
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    todo = [i for i in dict.fromkeys(targets(extra)) if i not in done]
    print(len(todo), "markets to fetch", flush=True)
    start = len(list(OUT.glob("chunk-*.jsonl.gz")))
    for k in range(0, len(todo), 500):
        ids = todo[k:k + 500]
        with ThreadPoolExecutor(max_workers=4) as ex:
            res = list(ex.map(lambda i: get(API + i, limiter=lim, ok404=True), ids))
        with gzip.open(OUT / f"chunk-{start + k // 500:05d}.jsonl.gz", "wt") as f:
            for d in res:
                if d:
                    f.write(json.dumps(slim(d)) + "\n")
        with open(DONE, "a") as f:
            f.write("\n".join(ids) + "\n")
        print(k + len(ids), flush=True)


if __name__ == "__main__":
    main()
