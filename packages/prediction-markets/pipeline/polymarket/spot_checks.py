"""Spot checks: five markets, our tables against Polymarket's own API and event page, fetched fresh.
Prints a plain report; nothing is written. Usage: spot_checks.py [tables_dir]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import httpx

from common import CLOB, DATA, GAMMA, TABLES, duck

T = Path(sys.argv[1]) if len(sys.argv) > 1 else TABLES
CASES = [
    ("2024 Trump win", "253591"),
    ("2026 midterm control (House, Democrats)", "562802"),
    ("FOMC (Sept 2025, cut 25 bps)", "542538"),
    ("Big sports game (Super Bowl LX, Seahawks v Patriots)", "1269423"),
    ("Voided 50-50 (Jesus Christ return before GTA VI)", "540819"),
]


def page_volume(event_slug, cond):
    r = httpx.get(f"https://polymarket.com/event/{event_slug}", headers={"User-Agent": "Mozilla/5.0"},
                  follow_redirects=True, timeout=60)
    txt = r.text.replace('\\"', '"')
    vols = []
    for mm in re.finditer(re.escape(cond), txt):
        # the market object around this conditionId: from the previous "question" key to the next one
        a = txt.rfind('"question":', 0, mm.start())
        b = txt.find('"question":', mm.end())
        m = re.search(r'"volumeNum":([0-9.]+)', txt[a: b if b > 0 else len(txt)])
        if m:
            vols.append(float(m.group(1)))
    m = type("M", (), {"group": lambda self, i: max(vols)})() if vols else None
    return float(m.group(1)) if m else None


def main():
    c = duck()
    h = httpx.Client(timeout=60)
    for label, mid in CASES:
        cur = c.execute(f"select * from read_parquet('{T}/pm_markets_polymarket.parquet') where market_id = ?", [mid])
        cols = [d[0] for d in cur.description]
        row = cur.fetchone()
        print(f"\n=== {label}: market {mid}")
        if row is None:
            print("  not in pm_markets_polymarket")
            continue
        r = __import__("types").SimpleNamespace(**dict(zip(cols, row)))
        g = h.get(f"{GAMMA}/markets/keyset", params={"id": mid, "closed": "any", "limit": 1}).json()["markets"][0]
        res = h.get(f"{DATA}/v2/resolutions", params={"condition": r.condition_id}).json().get("data", [])
        ev_slug = g["events"][0]["slug"] if g.get("events") else None
        try:
            pv = page_volume(ev_slug, r.condition_id) if ev_slug else None
        except Exception as e:  # the page is a convenience check only
            pv = f"page error {e!r}"[:80]
        print(f"  question: {r.question}")
        print(f"  ours:  settled_value={r.settled_value} result_flag={r.result_flag} was_disputed={r.was_disputed} "
              f"status={r.status} scheduled_close={r.scheduled_close_ts} settled={r.settled_ts} category={r.category}")
        print(f"  live:  outcomePrices={g.get('outcomePrices')} uma={g.get('umaResolutionStatus')} closedTime={g.get('closedTime')} "
              f"v2={[(x.get('status'), x.get('was_disputed'), x.get('price')) for x in res]}")
        print(f"  volume ours: notional={r.volume_notional:,.0f} premium={r.volume_premium} onchain premium to cutoff="
              f"{r.premium_onchain_to_cutoff} onchain notional to cutoff={r.notional_onchain_to_cutoff} fills={r.fills_onchain}")
        print(f"  volume live: Gamma volumeNum={float(g.get('volumeNum') or 0):,.0f} page volumeNum={pv}")
        d = c.execute(f"""select count(*), min("day"), max("day"), count(midpoint), count(trades), sum(premium), sum(notional)
                         from read_parquet('{T}/pm_price_daily_polymarket.parquet') where market_id = ?""", [mid]).fetchone()
        print(f"  daily rows {d[0]} from {d[1]} to {d[2]}; with midpoint {d[3]}; with trades {d[4]}; premium {d[5]}; notional {d[6]}")
        hz = c.execute(f"""select horizon, ts, price, price_basis, price_obs_ts, premium_to_date, is_thin
                          from read_parquet('{T}/pm_horizon_polymarket.parquet') where market_id = ? order by ts""", [mid]).fetchall()
        for x in hz:
            # fresh CLOB midpoint at the horizon from a new request
            ts = int(x[1].replace(tzinfo=__import__("datetime").timezone.utc).timestamp())  # naive UTC, not local
            ph = h.get(f"{CLOB}/prices-history", params={"market": r.token_yes, "startTs": ts - 7200, "endTs": ts, "fidelity": 60}).json().get("history", [])
            live = ph[-1]["p"] if ph else None
            print(f"  {x[0]:>12} {x[1]} ours {x[2]} ({x[3]}, obs {x[4]}) live CLOB {live}; premium to date {x[5]}; thin {x[6]}")
        if mid == "253591":
            for day in ("2024-10-18", "2024-11-05"):
                v = c.execute(f"""select midpoint, "close", vwap, premium from read_parquet('{T}/pm_price_daily_polymarket.parquet')
                                 where market_id = ? and "day" = ?""", [mid, day]).fetchone()
                print(f"  {day}: end-of-day midpoint, close, vwap, premium = {v}")


if __name__ == "__main__":
    main()
