"""Find the weather stations Kalshi and Polymarket temperature markets settle on, from their public rules.

Kalshi: every Climate and Weather series whose title names a daily or periodic high or low temperature
(series list from GET /series, cached), then the newest market of each series (GET /markets?series_ticker=)
for rules_primary and the series' settlement_sources.
Polymarket: Gamma /events?tag_slug=weather (closed and open), event descriptions name the station.
Output: data-local/raw/open/weather/kalshi_rules.jsonl, polymarket_rules.jsonl (raw text kept for the record).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, get  # noqa: E402

K = "https://api.elections.kalshi.com/trade-api/v2"
G = "https://gamma-api.polymarket.com"
D = RAW / "weather"
D.mkdir(parents=True, exist_ok=True)
klim = RateLimiter(60, min_gap=1.0)   # gentle: the kalshi builder shares this IP
glim = RateLimiter(60, min_gap=1.0)


def kalshi():
    sp = D / "kalshi_series.json"
    if not sp.exists():
        sp.write_text(json.dumps(get(f"{K}/series", {"category": "Climate and Weather"}, limiter=klim)))
    ser = json.loads(sp.read_text())["series"]
    temp = [s for s in ser if "temp" in s["title"].lower() or "HIGH" in s["ticker"] or "LOW" in s["ticker"]]
    out = D / "kalshi_rules.jsonl"
    done = {json.loads(l)["series_ticker"] for l in out.read_text().splitlines()} if out.exists() else set()
    with open(out, "a") as f:
        for s in temp:
            if s["ticker"] in done:
                continue
            ms = get(f"{K}/markets", {"series_ticker": s["ticker"], "limit": 1}, limiter=klim).get("markets", [])
            if not ms:  # settled series: the newest settled market
                ms = get(f"{K}/markets", {"series_ticker": s["ticker"], "limit": 1, "status": "settled"},
                         limiter=klim).get("markets", [])
            m = ms[0] if ms else {}
            f.write(json.dumps({"series_ticker": s["ticker"], "title": s["title"], "frequency": s.get("frequency"),
                                "settlement_sources": s.get("settlement_sources"),
                                "contract_terms_url": s.get("contract_terms_url"),
                                "market_ticker": m.get("ticker"), "open_time": m.get("open_time"),
                                "rules_primary": m.get("rules_primary"), "rules_secondary": m.get("rules_secondary")}) + "\n")
            f.flush()
    print("kalshi series with temperature in the title:", len(temp))


def polymarket():
    out = D / "polymarket_rules.jsonl"
    if out.exists():
        return
    rows = []
    for closed in ("false", "true"):
        offset = 0
        while offset < 3000:
            page = get(f"{G}/events", {"tag_slug": "weather", "closed": closed, "limit": 500, "offset": offset,
                                       "order": "startDate", "ascending": "false"}, limiter=glim)
            rows += [{"id": e.get("id"), "slug": e.get("slug"), "title": e.get("title"), "startDate": e.get("startDate"),
                      "endDate": e.get("endDate"), "resolutionSource": e.get("resolutionSource"),
                      "description": (e.get("description") or "")[:3000]} for e in page]
            if len(page) < 500:
                break
            offset += 500
    with open(out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print("polymarket weather events:", len(rows))


if __name__ == "__main__":
    kalshi()
    polymarket()
