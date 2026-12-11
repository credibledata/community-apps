"""Tag Manifold markets created after the markets dump (2024-07-06) with topics, one topic at a time.

GET /v0/search-markets?topicSlug=<slug>&sort=newest&filter=all, paged with beforeTime until the dump's date.
The listing endpoint carries no topics and fetching every market singly would take hours, so markets outside
these topics stay untagged (category 'other', category_basis 'no topics fetched').
Output: data-local/raw/open/manifold/topics/<slug>.jsonl.gz with id and createdTime per line.
"""
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, get  # noqa: E402

API = "https://api.manifold.markets/v0/search-markets"
OUT = RAW / "manifold" / "topics"
OUT.mkdir(parents=True, exist_ok=True)
STOP = 1720224000000  # 2024-07-06, the markets dump's date
lim = RateLimiter(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 60)

TOPICS = [
    "politics-default", "us-politics", "2024-us-presidential-election", "2024-us-election", "2026-us-election",
    "2026-midterms", "2028-us-presidential-election", "2028-election", "us-elections", "donald-trump",
    "economics-default", "finance", "stocks", "inflation", "global-macro", "federal-reserve", "fed",
    "interest-rates", "crypto-speculation", "crypto-prices", "bitcoin", "sports-default", "technology-default", "ai",
    "science-default", "space", "entertainment", "culture-default", "movies", "music-f213cbf1eab5", "world-default",
    "ukrainerussia-war", "israel", "china", "geopolitics", "uk-politics", "elections-world", "weather", "climate",
]


def main():
    for t in TOPICS:
        path = OUT / f"{t}.jsonl.gz"
        if path.exists():
            continue
        if get(f"https://api.manifold.markets/v0/group/{t}", limiter=lim, ok404=True) is None:
            print(t, "no such topic", flush=True)
            continue
        rows, before = [], None
        while True:
            p = {"term": "", "topicSlug": t, "sort": "newest", "filter": "all", "limit": 1000}
            if before:
                p["beforeTime"] = before
            page = get(API, p, limiter=lim)
            rows += [{"id": m["id"], "createdTime": m["createdTime"]} for m in page if m["createdTime"] >= STOP]
            if len(page) < 1000 or page[-1]["createdTime"] < STOP:
                break
            before = page[-1]["createdTime"]
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        tmp.rename(path)
        print(t, len(rows), flush=True)


if __name__ == "__main__":
    main()
