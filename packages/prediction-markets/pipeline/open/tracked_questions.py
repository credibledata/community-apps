"""pm_tracked_questions: about 40 open questions in the news, matched across venues by meaning.

Picked on 2026-12-09 from the open events with the most money or traders on each venue (tracked_candidates.py),
leaving out single sports games and short-dated crypto, and adding the biggest season markets, the 2028
nominations, the next two FOMC meetings, and 2026 and 2027 world events. Each venue id was matched by reading
the venues' rules, not titles; `match_*` says how close each one is. `rules_note` is plain sentences: the first says
what the question is and what settles it (the question page shows it under the title), the rest say where the venues
differ.

The questions themselves (ids, our titles and our verdicts, no venue prices or rule text) are
pipeline/daily/questions.json, which the daily refresh reads too. This adds what each venue lists for them, from the
responses cached under data-local/raw/open/tracked/.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PKG, RAW, RateLimiter, db, get, write_table  # noqa: E402

D = RAW / "tracked"
klim = RateLimiter(60, min_gap=1.0)

QUESTIONS = PKG / "pipeline" / "daily" / "questions.json"


def ms(ts):
    return datetime.fromtimestamp(ts / 1000, timezone.utc) if ts else None


def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def kalshi_event(t):
    p = D / "kalshi_selected" / f"{t}.json"
    p.parent.mkdir(exist_ok=True)
    if not p.exists():
        p.write_text(json.dumps(get(f"https://api.elections.kalshi.com/trade-api/v2/events/{t}",
                                    {"with_nested_markets": "true"}, limiter=klim)))
    return json.loads(p.read_text())


def question_row(q, kalshi_event=None, poly_event=None, manifold_market=None):
    """One pm_tracked_questions row: a question from questions.json and each venue's listing of it, as the venue's
    API returns it (Kalshi /events with nested markets, a Gamma event, a Manifold market)."""
    r = {k: q[k] for k in ("slug", "title", "category", "kalshi_event_ticker", "polymarket_event_id",
                           "manifold_market_id", "match_kalshi", "match_polymarket", "match_manifold", "rules_note",
                           "gdelt_query", "wikipedia_articles", "picked_on")}
    k, p, m = q["kalshi_event_ticker"], q["polymarket_event_id"], q["manifold_market_id"]
    opens, closes = [], []
    if k:
        e = kalshi_event
        mkts = (e.get("markets") or e.get("event", {}).get("markets") or [])
        ev = e.get("event", e)
        r["kalshi_title"] = ev.get("title")
        r["kalshi_n_markets"] = len(mkts)
        r["kalshi_rules"] = (mkts[0].get("rules_primary") if mkts else None)
        r["kalshi_url"] = f"https://kalshi.com/markets/{(ev.get('series_ticker') or k.split('-')[0]).lower()}"
        o = [iso(x.get("open_time")) for x in mkts if x.get("open_time")]
        c = [iso(x.get("close_time")) for x in mkts if x.get("close_time")]
        r["kalshi_open_ts"], r["kalshi_close_ts"] = (min(o) if o else None), (max(c) if c else None)
        opens += o[:1] and [min(o)]
        closes += c[:1] and [max(c)]
    if p:
        e = poly_event
        r["polymarket_title"] = e.get("title")
        r["polymarket_slug"] = e.get("slug")
        r["polymarket_n_markets"] = len(e.get("markets") or [])
        r["polymarket_rules"] = (e.get("description") or "")[:1500]
        r["polymarket_url"] = f"https://polymarket.com/event/{e.get('slug')}"
        r["polymarket_open_ts"] = iso(e.get("startDate") or e.get("creationDate"))
        r["polymarket_close_ts"] = iso(e.get("endDate"))
        opens += [r["polymarket_open_ts"]] if r["polymarket_open_ts"] else []
    if m:
        d = manifold_market
        r["manifold_title"] = d.get("question")
        r["manifold_outcome_type"] = d.get("outcomeType")
        r["manifold_rules"] = (d.get("textDescription") or "")[:1500]
        r["manifold_url"] = d.get("url")
        r["manifold_open_ts"] = ms(d.get("createdTime"))
        r["manifold_close_ts"] = ms(d.get("closeTime"))
        r["manifold_unique_traders"] = d.get("uniqueBettorCount")
        opens += [r["manifold_open_ts"]]
    r["first_open_ts"] = min(opens) if opens else None
    return {c: r.get(c) for c in COLS}


COLS = ["slug", "title", "category", "kalshi_event_ticker", "polymarket_event_id", "manifold_market_id",
        "match_kalshi", "match_polymarket", "match_manifold", "rules_note", "gdelt_query", "wikipedia_articles",
        "first_open_ts", "kalshi_title", "kalshi_n_markets", "kalshi_open_ts", "kalshi_close_ts", "kalshi_rules",
        "kalshi_url", "polymarket_title", "polymarket_slug", "polymarket_n_markets", "polymarket_open_ts",
        "polymarket_close_ts", "polymarket_rules", "polymarket_url", "manifold_title", "manifold_outcome_type",
        "manifold_open_ts", "manifold_close_ts", "manifold_unique_traders", "manifold_rules", "manifold_url",
        "picked_on"]
# the table's types, so the daily refresh builds the same table from the same rows
SQL = """select * replace (first_open_ts::TIMESTAMP as first_open_ts, kalshi_open_ts::TIMESTAMP as kalshi_open_ts,
        kalshi_close_ts::TIMESTAMP as kalshi_close_ts, polymarket_open_ts::TIMESTAMP as polymarket_open_ts,
        polymarket_close_ts::TIMESTAMP as polymarket_close_ts, manifold_open_ts::TIMESTAMP as manifold_open_ts,
        manifold_close_ts::TIMESTAMP as manifold_close_ts) from t"""


def questions():
    return json.loads(QUESTIONS.read_text())


def main():
    pe = json.loads((D / "polymarket_selected.json").read_text())
    me = json.loads((D / "manifold_selected.json").read_text())
    rows = [question_row(q, kalshi_event(q["kalshi_event_ticker"]) if q["kalshi_event_ticker"] else None,
                         pe.get(q["polymarket_event_id"]), me.get(q["manifold_market_id"]))
            for q in questions()]
    con = db()
    con.register("t", pa.Table.from_pylist(rows))
    write_table(con, SQL, "pm_tracked_questions", ["slug"])

if __name__ == "__main__":
    main()
