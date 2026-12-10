"""pm_midterms_2026: one row per 2026 race with its venue event ids and final margin, for the chart of how often
the favourite won, split by final margin band. No polls, call times or election-night paths: the
midterms2026 app covers those.

Sources, in order of preference:
1. packages/midterms2026 committed data (read only): races.csv (race list), kalshi_tickers.csv (Kalshi market
   per race), results/snapshots/<newest>.csv (vote counts: the AP count as published in The New York Times'
   results feed, taken by that package on 2026-11-07 19:26 UTC).
2. For races that snapshot leaves unsettled (under 95% of the expected vote counted, or not called), Wikipedia's
   results tables (CC BY-SA 4.0), used only when they hold more counted votes than the snapshot.
Polymarket event ids come from Gamma /events (tags midterms, senate-elections, house-elections,
governor-elections), matched on the race title pattern.
"""
import csv
import json
import re
import sys
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, db, get, write_table  # noqa: E402

MT = Path(__file__).resolve().parents[3] / "midterms2026" / "pipeline" / "data"
D = RAW / "midterms"
W = D / "wikipedia"
W.mkdir(parents=True, exist_ok=True)
wlim = RateLimiter(60, min_gap=1.0)
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
          "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
          "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
          "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
          "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
          "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
          "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
          "WI": "Wisconsin", "WY": "Wyoming"}


def read(p):
    return list(csv.DictReader(open(p, newline="")))


def wiki(title):
    p = W / (re.sub(r"[^A-Za-z0-9_\-]", "_", title) + ".json")
    if not p.exists():
        r = get("https://en.wikipedia.org/w/api.php", {"action": "parse", "page": title, "prop": "wikitext|revid",
                                                       "format": "json", "redirects": 1}, limiter=wlim)
        p.write_text(json.dumps(r))
    r = json.loads(p.read_text())
    if "parse" not in r:
        return None, None
    return r["parse"]["wikitext"]["*"], r["parse"].get("revid")


def boxes(text):
    """Election boxes as (title, [(party, candidate, votes)], total)."""
    out = []
    for m in re.finditer(r"\{\{\s*Election box begin(.*?)\{\{\s*Election box end", text, flags=re.S | re.I):
        blk = m.group(0)
        t = re.search(r"\|\s*title\s*=\s*([^\n|]+)", blk)
        cands = []
        for c in re.finditer(r"\{\{\s*Election box (?:candidate|winning candidate)[^|]*\|(.*?)\}\}", blk, flags=re.S | re.I):
            body = c.group(1)
            party = re.search(r"party\s*=\s*([^|\n]*)", body)
            cand = re.search(r"candidate\s*=\s*([^|\n]*)", body)
            votes = re.search(r"votes\s*=\s*([\d,]+)", body)
            if votes:
                cands.append(((party.group(1) if party else "").strip(), (cand.group(1) if cand else "").strip(),
                              int(votes.group(1).replace(",", ""))))
        tot = re.search(r"Election box total[^|]*\|\s*votes\s*=\s*([\d,]+)", blk, flags=re.I)
        out.append(((t.group(1) if t else "").strip(), cands, int(tot.group(1).replace(",", "")) if tot else None))
    return out


def general_box(text):
    bs = [b for b in boxes(text) if b[1] and not re.search(r"primary|runoff|convention|caucus", b[0], re.I)]
    return bs[-1] if bs else None


def section(text, n):
    m = re.search(rf"(?m)^==+\s*District {n}\s*==+\s*$(.*?)(?=^==\s*District|\Z)", text, flags=re.S)
    return m.group(1) if m else None


def wiki_result(r):
    st = STATES[r["state"]]
    if r["office"] == "Senate":
        titles = [f"2026 United States Senate special election in {st}"] if r["is_special"] == "true" else []
        titles += [f"2026 United States Senate election in {st}"]
    elif r["office"] == "Governor":
        titles = [f"2026 {st} gubernatorial election"]
    else:
        titles = [f"2026 United States House of Representatives elections in {st}",
                  f"2026 United States House of Representatives election in {st}"]
    for t in titles:
        text, rev = wiki(t)
        if not text:
            continue
        if r["office"] == "House":
            n = int(r["district_number"] or 0)
            # big states split districts across sub-pages, "(districts 1–26)" and so on
            for a, b in set(re.findall(rf"\[\[{re.escape(t)} \(districts (\d+)[–-](\d+)\)", text)):
                if n and int(a) <= n <= int(b):
                    sub, srev = wiki(f"{t} (districts {a}–{b})")
                    if sub:
                        text, rev, t = sub, srev, f"{t} (districts {a}–{b})"
                    break
            sec = section(text, n) if n else text
            if sec is None and n == 1:
                sec = text
            if not sec:
                continue
            b = general_box(sec)
        else:
            b = general_box(text)
        if not b:
            continue
        dem = sum(v for p, c, v in b[1] if re.search(r"Democratic", p) or (c and c in (r["dem_candidate"] or "")))
        rep = sum(v for p, c, v in b[1] if re.search(r"Republican", p) or (c and c in (r["rep_candidate"] or "")))
        tot = b[2] or sum(v for _, _, v in b[1])
        if tot:
            return dict(dem_votes=dem, rep_votes=rep, total_votes=tot,
                        url="https://en.wikipedia.org/w/index.php?title=" + t.replace(" ", "_") + f"&oldid={rev}")
    return None


def polymarket_ids():
    ev = json.loads((D / "polymarket_midterm_events.json").read_text())
    out = {}
    for e in ev:
        t = e["title"] or ""
        if (e.get("endDate") or "")[:4] != "2026" or re.search(r"primary|nominee|runoff|margin|turnout", t, re.I):
            continue
        m = re.fullmatch(r"([A-Z]{2})-(\d{2}|AL) House Election Winner", t)
        if m:
            n = 1 if m.group(2) == "AL" else int(m.group(2))
            out.setdefault(f"HOU-{m.group(1)}-{n:02d}", e)
            continue
        m = re.fullmatch(r"(.+?) Senate Election Winner(?: \(Special\))?", t)
        inv = {v: k for k, v in STATES.items()}
        if m and m.group(1) in inv:
            out.setdefault(f"SEN-{inv[m.group(1)]}" + ("-S" if "Special" in t else ""), e)
            continue
        m = re.fullmatch(r"(.+?) Governor Election Winner", t)
        if m and m.group(1) in inv:
            out.setdefault(f"GOV-{inv[m.group(1)]}", e)
    return out


def main():
    races = {r["race_id"]: r for r in read(MT / "curated/races.csv")}
    kt = {r["race_id"]: r for r in read(MT / "curated/kalshi_tickers.csv")}
    snaps = sorted((MT / "results/snapshots").glob("*.csv"))
    snap_file = snaps[-1]
    snap = {r["race_id"]: r for r in read(snap_file)}
    pm = polymarket_ids()
    rows = []
    for rid, r in races.items():
        s = snap.get(rid, {})
        tot = int(s.get("total_votes") or 0)
        pc = float(s["pct_expected_counted"]) if s.get("pct_expected_counted") else None
        row = dict(race_id=rid, office=r["office"], state=r["state"],
                   district=int(r["district_number"]) if r["district_number"] else None, race_name=r["race_name"],
                   is_special=r["is_special"] == "true", same_party_race=r["locked_party"] or None,
                   dem_candidate=r["dem_candidate"] or None, rep_candidate=r["rep_candidate"] or None,
                   kalshi_event_ticker=kt[rid]["market_ticker"].rsplit("-", 1)[0] if rid in kt else None,
                   kalshi_market_ticker=kt[rid]["market_ticker"] if rid in kt else None,
                   kalshi_yes_side=kt[rid]["yes_side"] if rid in kt else None,
                   polymarket_event_id=str(pm[rid]["id"]) if rid in pm else None,
                   polymarket_slug=pm[rid]["slug"] if rid in pm else None,
                   dem_votes=int(s.get("dem_votes") or 0) if s else None, rep_votes=int(s.get("rep_votes") or 0) if s else None,
                   total_votes=tot or None, pct_expected_counted=pc, call_status=s.get("call_status") or None,
                   winner_side=s.get("winner_side") or None, is_uncontested=s.get("is_uncontested") == "true",
                   margin_source=("midterms2026 package snapshot " + snap_file.stem +
                                  " (AP count as published in the NYT results feed)") if tot else None,
                   margin_source_url=None, margin_as_of=snap_file.stem if tot else None)
        unsettled = tot and (pc is None or pc < 95 or s.get("call_status") != "called")
        if unsettled and not r["locked_party"]:
            w = wiki_result(r)
            if w and w["total_votes"] > tot and (w["dem_votes"] or w["rep_votes"]):
                row.update(dem_votes=w["dem_votes"], rep_votes=w["rep_votes"], total_votes=w["total_votes"],
                           pct_expected_counted=None, margin_source="Wikipedia results table (CC BY-SA 4.0)",
                           margin_source_url=w["url"], margin_as_of="2026-12-09")
                row["winner_side"] = "D" if w["dem_votes"] > w["rep_votes"] else "R"
        if not row["total_votes"]:
            row["margin_source"] = "no count found"
        rows.append(row)
    con = db()
    con.register("m", pa.Table.from_pylist(rows))
    write_table(con, """
    select *,
      case when same_party_race is null and not is_uncontested
           then round((dem_votes - rep_votes) * 100.0 / nullif(total_votes, 0), 2) end as margin_pts,
      case when total_votes is null or is_uncontested or same_party_race is not null then null
           when abs(dem_votes - rep_votes) * 100.0 / total_votes < 5 then '0 to 5'
           when abs(dem_votes - rep_votes) * 100.0 / total_votes < 15 then '5 to 15'
           else 'over 15' end as margin_band,
      case when margin_source like 'Wikipedia%' then 'open source fill'
           when pct_expected_counted >= 95 and call_status = 'called' then 'near final'
           when total_votes is not null then 'partial count' end as margin_status
    from m""", "pm_midterms_2026", ["race_id"])
    print(con.sql(f"select margin_status, count(*), count(kalshi_event_ticker), count(polymarket_event_id) from 'data-local/tables/pm_midterms_2026.parquet' group by 1").fetchall()
          if False else "")


if __name__ == "__main__":
    main()
