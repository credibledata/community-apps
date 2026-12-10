"""Candidates for the tracked questions: the open events with the most money or traders on each venue.

Kalshi GET /events?status=open&with_nested_markets=true (all pages), Polymarket Gamma GET /events?closed=false
ordered by volume (top 1,000), Manifold GET /v0/search-markets?filter=open (most popular and 24-hour volume).
Output: data-local/raw/open/tracked/{kalshi_events,polymarket_events,manifold_open}.json. Read only; the
selection itself is hand-made in tracked_questions.py.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, get  # noqa: E402

D = RAW / "tracked"
D.mkdir(parents=True, exist_ok=True)
klim = RateLimiter(60, min_gap=1.0)
glim = RateLimiter(60, min_gap=1.0)
mlim = RateLimiter(30, min_gap=1.0)


def kalshi():
    p = D / "kalshi_events.json"
    if p.exists():
        return
    out, cursor = [], None
    while True:
        params = {"status": "open", "with_nested_markets": "true", "limit": 200}
        if cursor:
            params["cursor"] = cursor
        r = get("https://api.elections.kalshi.com/trade-api/v2/events", params, limiter=klim)
        for e in r.get("events", []):
            ms = e.get("markets") or []
            e["n_markets"] = len(ms)
            e["volume_sum"] = sum(float(m.get("volume_fp") or m.get("volume") or 0) for m in ms)
            e["oi_sum"] = sum(float(m.get("open_interest_fp") or m.get("open_interest") or 0) for m in ms)
            e["markets"] = [{k: m.get(k) for k in ("ticker", "title", "yes_sub_title", "close_time", "expected_expiration_time",
                                                   "last_price_dollars", "volume_fp", "open_interest_fp", "rules_primary")}
                            for m in ms]
            out.append(e)
        cursor = r.get("cursor")
        if not cursor or not r.get("events"):
            break
    p.write_text(json.dumps(out))
    print("kalshi open events", len(out))


def polymarket():
    p = D / "polymarket_events.json"
    if p.exists():
        return
    out = []
    for off in range(0, 1000, 100):
        page = get("https://gamma-api.polymarket.com/events", {"closed": "false", "active": "true", "order": "volume",
                                                                "ascending": "false", "limit": 100, "offset": off}, limiter=glim)
        for e in page:
            e["markets"] = [{k: m.get(k) for k in ("id", "conditionId", "slug", "question", "groupItemTitle", "endDate",
                                                   "outcomePrices", "volumeNum", "liquidityNum", "closed")}
                            for m in e.get("markets") or []]
            e["description"] = (e.get("description") or "")[:3000]
        out += page
        if len(page) < 100:
            break
    p.write_text(json.dumps(out))
    print("polymarket open events", len(out))


def manifold():
    p = D / "manifold_open.json"
    if p.exists():
        return
    out = {}
    for sort in ("most-popular", "24-hour-vol", "liquidity"):
        for off in (0, 500):
            page = get("https://api.manifold.markets/v0/search-markets", {"term": "", "filter": "open", "sort": sort,
                                                                          "limit": 500, "offset": off}, limiter=mlim)
            for m in page:
                m.pop("creatorAvatarUrl", None)
                out[m["id"]] = m
    p.write_text(json.dumps(list(out.values())))
    print("manifold open", len(out))


if __name__ == "__main__":
    kalshi()
    polymarket()
    manifold()
