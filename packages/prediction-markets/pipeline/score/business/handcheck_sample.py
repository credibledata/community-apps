"""Pick 30 matches for the hand check (stratified by family, the most traded first within a family after a hash
shuffle), and write both venues' settlement rules side by side to work/score-business/handcheck_rules.md.
Kalshi rules from pm_market_rules_kalshi; Polymarket rules from Gamma /markets/{id} `description` (cached under
data-local/raw/score-business/gamma/, read as JSON data only)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import httpx

from common import PKG, WORK, connect, t

RAW = PKG / "data-local" / "raw" / "score-business" / "gamma"
RAW.mkdir(parents=True, exist_ok=True)
QUOTA = {"fed": 5, "cpi": 3, "midterm": 5, "control": 1, "pres_2024": 2, "sports": 6, "tracked": 5, "culture": 2, "shutdown": 1}


def gamma(mid):
    f = RAW / f"{mid}.json"
    if not f.exists():
        r = httpx.get(f"https://gamma-api.polymarket.com/markets/{mid}", timeout=30,
                      headers={"User-Agent": "pm-research-local/0.1"})
        r.raise_for_status()
        f.write_text(r.text)
    return json.loads(f.read_text())


if __name__ == "__main__":
    c = connect()
    rows = []
    for fam, n in QUOTA.items():
        rows += c.execute(f"""
          select m.*, r.rules_primary from {t('pm_matches')} m
          left join {t('pm_market_rules_kalshi')} r on r.market_id = m.kalshi_market_id
          where family = ? and r.rules_primary is not null
          order by (coalesce(kalshi_premium, 0) > 10000) desc, hash(match_id) limit ?""", [fam, n]).fetchall()
    cols = [d[0] for d in c.description]
    out = []
    sample = []
    for r in rows:
        d = dict(zip(cols, r))
        g = gamma(d["polymarket_market_id"])
        desc = (g.get("description") or "").strip()
        sample.append({"match_id": d["match_id"], "family": d["family"]})
        out.append(f"## {d['match_id']} ({d['family']}, default {d['quality']}, Kalshi side {d['kalshi_side']})\n\n"
                   f"**Kalshi** {d['kalshi_question']} [{d['kalshi_outcome']}]; scheduled close {d['kalshi_scheduled_close_ts']}; "
                   f"settled {d['kalshi_settled_value']}\n\n> {d['rules_primary']}\n\n"
                   f"**Polymarket** {d['polymarket_question']} [{d['polymarket_outcome']}]; end {d['polymarket_scheduled_close_ts']}; "
                   f"settled {d['polymarket_settled_value']}; resolution source {g.get('resolutionSource')!r}\n\n> {desc[:1500]}\n")
    (WORK / "handcheck_rules.md").write_text("\n".join(out))
    (WORK / "handcheck_sample.json").write_text(json.dumps(sample, indent=1))
    print(len(out), "written")
