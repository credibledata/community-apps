"""Checks the weekly pick's cross-venue match rule against the hand matches of 2026-12-09.

Reads pipeline/daily/questions.json (43 questions picked on 2026-12-09, each venue matched by reading the rules), the
candidate pools the hand picks were made from, data-local/raw/open/tracked/{kalshi_events,polymarket_events}.json
(tracked_candidates.py), and Manifold's search API (live; `filter=all` with markets closed before 2026-12-09 left out, so one that closed since still counts).
Writes match_check.json and match_check.md into `--out`.

Only a high-confidence match is written into the list, so only those count as the rule's answer; a medium one is
noted on the slot (right or wrong against the hand). For each question the venue that defines it is Kalshi's event, or Polymarket's when Kalshi has none. The rule
(pick.match_events) then looks for the same question on the other two venues, and each answer is scored against the
hand: agree (the same id, or both found none), false match (the rule names an id the hand did not), or miss (the
hand names an id and the rule found none). Verdicts are compared too: the rule writes "close" or "partial", never
"same".
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pick  # noqa: E402

RAW = pick.PKG / "data-local/raw/open/tracked"
AS_OF = datetime(2026, 12, 9, tzinfo=timezone.utc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", help="keep Manifold answers here and reuse them")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    http = pick.Http(Path(a.cache) if a.cache else None)
    if a.cache:
        Path(a.cache).mkdir(parents=True, exist_ok=True)
    kp = [pick.kalshi_event(e) for e in json.loads((RAW / "kalshi_events.json").read_text())]
    pp = [pick.poly_event(e) for e in json.loads((RAW / "polymarket_events.json").read_text())]
    idf = pick.Idf(kp + pp)
    tk, tp = pick.target_pool(kp, AS_OF), pick.target_pool(pp, AS_OF)
    pools = {"kalshi": (tk, pick.build_index(tk)), "polymarket": (tp, pick.build_index(tp))}
    byid = {("kalshi", e["id"]): e for e in kp} | {("polymarket", e["id"]): e for e in pp}
    rows, tally, verdicts, pairs = [], Counter(), Counter(), Counter()
    current = pick.load_current(None)
    for q in current:
        anchor_v = "kalshi" if q["kalshi_event_ticker"] else "polymarket"
        anchor = byid[(anchor_v, str(q[pick.ID_FIELD[anchor_v]]))]
        for v in pick.VENUES:
            if v == anchor_v:
                continue
            hand = q[pick.ID_FIELD[v]]
            hand = str(hand) if hand else None
            if v == "manifold":
                cands = pick.manifold_candidates(http, anchor, idf, AS_OF, filt="all")
                m = pick.match_events(anchor, cands, idf)
                in_pool = hand is None or any(c["id"] == hand for c in cands)
            else:
                pool, idx = pools[v]
                m = pick.match_events(anchor, pool, idf, idx)
                in_pool = hand is None or any(e["id"] == hand for e in pool)
            written = m["match"] if m["match"] and m["match"]["confidence"] == "high" else None
            got = written["id"] if written else None
            if got == hand:
                outcome = "agree"
            elif got and hand:
                outcome = "false match (another id)"
            elif got:
                outcome = "false match (hand found none)"
            else:
                outcome = "miss" + ("" if in_pool else " (not in the rule's candidates)")
            if m["match"] and not written:
                outcome += ", medium " + ("right" if m["match"]["id"] == hand else "wrong")
            tally[outcome] += 1
            if got and got == hand:
                verdicts[(q[f"match_{v}"], written["verdict"])] += 1
            pairs[(anchor_v, v, outcome.split(" (")[0].split(",")[0])] += 1
            rows.append(dict(slug=q["slug"], anchor=f"{anchor_v} {anchor['id']}", venue=v, hand=hand,
                             hand_verdict=q[f"match_{v}"], rule=got, rule_title=m["match"]["title"] if m["match"] else None,
                             confidence=m["match"]["confidence"] if m["match"] else None,
                             rule_verdict=m["match"]["verdict"] if m["match"] else None, outcome=outcome, why=m["why"]))
    n = sum(tally.values())
    L = ["# The match rule against the hand matches of 2026-12-09", "",
         f"{n} venue slots ({len(current)} questions, two venues each besides the one that defines it).", ""]
    for k, c in sorted(tally.items(), key=lambda x: -x[1]):
        L.append(f"- {k}: {c}")
    L += ["", "By pair (the venue that defines the question, the venue matched):", ""]
    for (av, v, o), c in sorted(pairs.items()):
        L.append(f"- {av} to {v}, {o}: {c}")
    L += ["", "Verdicts where the ids agree (hand, rule):", ""]
    for (h, r), c in sorted(verdicts.items(), key=lambda x: -x[1]):
        L.append(f"- {h} / {r}: {c}")
    L += ["", "## Every slot that did not agree", ""]
    for r in rows:
        if r["outcome"] != "agree":
            L.append(f"- `{r['slug']}` {r['venue']}: {r['outcome']}. Hand {r['hand']} ({r['hand_verdict']}); rule "
                     f"{r['rule']} {r['rule_title']!r} ({r['confidence']}). {r['why']}")
    (out / "match_check.md").write_text("\n".join(L) + "\n")
    (out / "match_check.json").write_text(json.dumps(dict(tally=dict(tally), verdicts={f"{h} / {r}": c for (h, r), c in verdicts.items()},
                                                          rows=rows), indent=1, default=str))
    print("\n".join(L[:14 + len(tally) + len(pairs) + len(verdicts)]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
