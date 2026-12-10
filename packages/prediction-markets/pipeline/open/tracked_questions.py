"""pm_tracked_questions: about 40 open questions in the news, matched across venues by meaning.

Picked on 2026-12-09 from the open events with the most money or traders on each venue (tracked_candidates.py),
leaving out single sports games and short-dated crypto, and adding the biggest season markets, the 2028
nominations, the next two FOMC meetings, and 2026 and 2027 world events. Each venue id was matched by reading
the venues' rules, not titles; `match_*` says how close each one is and `rules_note` says where they differ.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, db, get, write_table  # noqa: E402

D = RAW / "tracked"
klim = RateLimiter(60, min_gap=1.0)

# slug, title, category, kalshi event, polymarket event, manifold market, match (k, p, m), rules note,
# GDELT DOC query, Wikipedia articles (en)
Q = [
    ("fed-dec-2026", "Fed decision at the December 2026 meeting", "fed", "KXFEDDECISION-26DEC", "770450", "5cRgP2sE8R",
     ("same", "same", "partial"),
     "Kalshi and Polymarket both settle on the size of the change in the target range announced on 9 December 2026 "
     "(Polymarket on the upper bound). Manifold lists only one outcome (a 25 bp hike), as a mirror of Polymarket.",
     '"Federal Reserve" (decision OR "rate cut" OR "rate hike" OR FOMC)', ["Federal_Reserve", "Federal_Open_Market_Committee"]),
    ("fed-jan-2027", "Fed decision at the January 2027 meeting", "fed", "KXFEDDECISION-27JAN", "770451", "yRzI2Qs2Up",
     ("same", "same", "same"),
     "All three settle on the change in the target range at the 26 to 27 January 2027 meeting. Manifold's text names "
     "the 'March FOMC statement' in one place, an apparent slip.",
     '"Federal Reserve" (decision OR "rate cut" OR "rate hike" OR FOMC)', ["Federal_Reserve", "Federal_funds_rate"]),
    ("fed-cuts-2026", "How many times the Fed cuts rates in 2026", "fed", "KXRATECUTCOUNT-26DEC31", "51456", "uns9C2hQRt",
     ("same", "same", "same"),
     "All count 25 bp cuts in calendar 2026; Polymarket and Manifold count emergency cuts and count a 50 bp cut as two. "
     "Kalshi counts cuts 'starting Jan 1, 2026 and before 2027'.",
     '"Federal Reserve" ("rate cut" OR "rate cuts")', ["Federal_funds_rate"]),
    ("us-recession-2026", "A US recession by the end of 2026", "economy", "KXRECSSNBER-26", "48802", "c50R56syhZ",
     ("close", "close", "close"),
     "Kalshi: two negative GDP quarters in 2025 or 2026 per BEA. Polymarket: two negative quarters from Q2 2025 to "
     "Q4 2026, or an NBER call. Manifold: an NBER call or two negative quarters in 2026. Same idea, different windows.",
     '(recession) ("United States" OR "US economy" OR GDP)', ["Recession", "Economy_of_the_United_States"]),
    ("cpi-nov-2026", "CPI inflation for November 2026", "economy", "KXCPIYOY-26NOV", "1376034", "UNspZCgEun",
     ("same", "same", "partial"),
     "Kalshi and Polymarket settle on the 12-month CPI change for November 2026 as first published by BLS (one "
     "decimal). Manifold's market is the one-month seasonally adjusted change, a different number from the same release.",
     '("consumer price index" OR CPI) inflation November', ["Consumer_price_index_in_the_United_States", "Consumer_price_index"]),
    ("oil-high-2026", "How high oil prices go in 2026", "markets_finance", "KXWTIMAX-26DEC31", "435099", "zgdydzyz0n",
     ("same", "partial", "close"),
     "Kalshi: highest WTI front-month settle through 31 December 2026. Polymarket's event asks whether crude futures set "
     "an all-time high above $147.27, one threshold of the same path. Manifold: highest crude price in 2026 per "
     "investing.com.",
     '("oil prices" OR "crude oil" OR WTI OR Brent)', ["Price_of_oil", "West_Texas_Intermediate"]),
    ("dem-nominee-2028", "The 2028 Democratic presidential nominee", "elections_us", "KXPRESNOMD-28", "30829",
     "R6PEvCwbEKdg74kB1lQT", ("same", "same", "same"),
     "All settle on who wins and accepts the Democratic nomination at the 2028 convention.",
     '"2028" ("Democratic nomination" OR "Democratic primary" OR "Democratic nominee")',
     ["2028_Democratic_Party_presidential_primaries"]),
    ("rep-nominee-2028", "The 2028 Republican presidential nominee", "elections_us", "KXPRESNOMR-28", "31875",
     "GPZbz96wqZGVhSbNJmRL", ("same", "same", "same"),
     "All settle on who wins and accepts the Republican nomination at the 2028 convention.",
     '"2028" ("Republican nomination" OR "Republican primary" OR "Republican nominee")',
     ["2028_Republican_Party_presidential_primaries"]),
    ("president-2028", "Who wins the 2028 presidential election", "elections_us", "KXPRESPERSON-28", "31552",
     "tPLAFk3FPVm3xrBmldfh", ("same", "same", "same"),
     "Kalshi settles on who is inaugurated in January 2029; Polymarket on the winner called by AP, Fox and NBC; "
     "Manifold on who is elected. They differ only if the winner is not inaugurated.",
     '"2028 presidential election"', ["2028_United_States_presidential_election"]),
    ("party-2028", "Which party wins the 2028 presidential election", "elections_us", "KXPRESPARTY-2028", "33228", None,
     ("same", "same", None),
     "Kalshi: party of the president inaugurated in January 2029. Polymarket: party of the winner called by AP, Fox and "
     "NBC. No Manifold market of this shape with enough traders.",
     '"2028 presidential election" (Democrats OR Republicans)', ["2028_United_States_presidential_election"]),
    ("trump-out-2026", "Trump leaves office before 2027", "politics_us", "KXTRUMPOUT27-27", "73969", None,
     ("close", "same", None),
     "Polymarket: Trump ceases to be president for any period by 31 December 2026, death included. Kalshi's event "
     "excludes death. Manifold has no market with this window.",
     '"Donald Trump" (resign OR removed OR "25th Amendment")', ["Donald_Trump"]),
    ("trump-impeached", "The House impeaches Trump", "politics_us", "KXIMPEACH", "34348", "Pqqzp8lIL2",
     ("same", "same", "same"),
     "All ask whether the House passes articles of impeachment against Trump before 2027 (Polymarket counts from 24 "
     "July 2025). Senate conviction is not needed.",
     '"Trump" (impeachment OR impeach)', ["Impeachment_in_the_United_States"]),
    ("hegseth-out", "Pete Hegseth leaves as Secretary of Defense", "politics_us", "KXHEGSETHOUT-26APR", "330222",
     "hLEqz2uIcO", ("close", "same", "close"),
     "All three ladder or date the same event: Hegseth no longer serving. Kalshi and Polymarket list "
     "ladders of deadline dates, Manifold's market ends 31 December 2026. Compare at matching dates only.",
     '"Hegseth"', ["Pete_Hegseth"]),
    ("greenland", "The US acquires part of Greenland", "world", "KXGREENLAND-29", "148292", "dOtAqyLE22",
     ("close", "same", "same"),
     "Polymarket and Manifold: sovereignty or exclusive control over any Greenland land by 31 December 2026. Kalshi: a "
     "purchase of at least part of Greenland from Denmark before 2027, so control without a purchase would split them.",
     'Greenland (Trump OR "United States" OR Denmark)', ["Greenland", "Proposed_United_States_acquisition_of_Greenland"]),
    ("clarity-act", "The crypto market structure bill (CLARITY Act) becomes law", "crypto", "KXCRYPTOSTRUCTURE-26JAN",
     "158505", "9cN6yR8nCq", ("close", "same", "same"),
     "Polymarket and Manifold: H.R. 3633 signed in 2026. Kalshi: any crypto market structure bill law before 1 February "
     "2027, so a renamed bill or a January signing would split them.",
     '"CLARITY Act" OR "market structure bill"', []),
    ("save-act", "The SAVE Act becomes law", "politics_us", "KXSAVEACT-27", None, "5yZQChN2n5",
     ("same", None, "close"),
     "Kalshi: H.R. 22 becomes law before 4 January 2027. Manifold: by the end of 2026, and counts it if attached to a "
     "spending bill. No Polymarket event among the top 1,000 by volume.",
     '"SAVE Act"', ["SAVE_Act"]),
    ("shutdown-dec-2026", "A federal government shutdown in December 2026", "politics_us", "KXGOVTSHUTDOWN-26DEC12",
     "1274082", "uZhAzsAlO6", ("same", "close", "close"),
     "Kalshi: shut down at 10:00 ET on 12 December 2026. Polymarket: a shutdown begins by each date in a ladder. "
     "Manifold: any shutdown in December 2026.",
     '"government shutdown"', ["Government_shutdowns_in_the_United_States"]),
    ("speaker-120th", "Who is elected Speaker when the new Congress opens", "politics_us", "KXSPEAKER120-27", "354609",
     "WqhLLwO3Oe1Ed358f94b", ("same", "same", "same"),
     "All settle on the first Speaker elected by the 120th Congress in January 2027.",
     '"Speaker of the House" (Jeffries OR Johnson OR election)', ["Speaker_of_the_United_States_House_of_Representatives"]),
    ("france-president-2027", "Who wins the next French presidential election", "world", "KXFRENCHPRES-27", "79987",
     "WqdbRcw5wWApd0c6nDye", ("same", "same", "same"),
     "All settle on the winner of the next French presidential election, expected April 2027, early elections included.",
     '"French presidential election"', ["2027_French_presidential_election"]),
    ("israel-pm", "Who becomes Israel's prime minister after the 2026 election", "world", "KXISRAELPM-26OCT27", "81557",
     "thlctZn5PU", ("same", "same", "same"),
     "All settle on the first prime minister sworn in after the 27 October 2026 Knesset election.",
     '(Israel) ("prime minister" OR coalition OR Knesset)', ["2026_Israeli_legislative_election", "Prime_Minister_of_Israel"]),
    ("netanyahu-out", "Netanyahu out as prime minister by the end of 2026", "world", None, "34051", "nyyupACZLR",
     (None, "same", "close"),
     "Polymarket counts an announced resignation; Manifold (resolving per Metaculus) counts a suspension or an acting "
     "prime minister. Kalshi has no event with this window.",
     '"Netanyahu"', ["Benjamin_Netanyahu"]),
    ("venezuela-leader-2026", "Who leads Venezuela at the end of 2026", "world", "KXVENEZUELALEADER-26DEC31", "143443",
     "zp9sLctpyq", ("same", "same", "close"),
     "Kalshi and Polymarket: the official head of state on 31 December 2026 (10:00 and 12:00 ET). Manifold: the "
     "president at 04:00 UTC on 1 January 2027.",
     'Venezuela (president OR Maduro OR Machado OR Rodriguez)', ["Venezuela", "President_of_Venezuela"]),
    ("iran-regime-2026", "Iran's Islamic Republic falls in 2026", "world", None, "72347", "tt0Uy260hp",
     (None, "same", "same"),
     "Both need the Islamic Republic to stop governing by 31 December 2026 (Polymarket ET, Manifold PT). Kalshi's "
     "nearest events ask about Reza Pahlavi, a narrower question.",
     'Iran (regime OR "Islamic Republic" OR protests)', ["Iran"]),
    ("us-iran-deal", "A US-Iran nuclear deal", "world", "KXUSAIRANAGREEMENT-27", "620025", None,
     ("close", "close", None),
     "Kalshi: the US agrees to, signs or accepts a new nuclear deal by each date in a ladder. Polymarket: a written "
     "final deal after the June 2026 framework, by dates to 2027. Different bars for 'deal'.",
     '"Iran" ("nuclear deal" OR "nuclear agreement")', ["Nuclear_program_of_Iran", "2025–2026_Iran–United_States_negotiations"]),
    ("hormuz-normal", "Shipping through the Strait of Hormuz returns to normal", "world", "KXHORMUZNORM-26MAR17",
     "455875", "IcEQncuSQn", ("same", "same", "close"),
     "Kalshi and Polymarket: IMF PortWatch 7-day average of transits at or above 60 by each date in their ladders "
     "(Polymarket's event: by 31 December 2026). Manifold: no significant restrictions per major media.",
     '"Strait of Hormuz"', ["Strait_of_Hormuz", "2026_Strait_of_Hormuz_crisis"]),
    ("china-taiwan-2027", "China invades Taiwan by the end of 2027", "world", None, "281145", "x0N5kcbmFRaaxlj49kzO",
     (None, "same", "close"),
     "Polymarket: a military offensive to control any part of Taiwan by 31 December 2027. Manifold: an attack intended "
     "to invade; a limited conflict resolves No. Kalshi lists no invasion market.",
     'Taiwan (China) (invasion OR invade OR blockade)', ["Taiwan", "Cross-strait_relations"]),
    ("russia-ukraine-ceasefire", "A Russia-Ukraine ceasefire", "world", None, "478472", "EzZLpOlLCg",
     (None, "same", "close"),
     "Polymarket: any mutually agreed suspension of fighting, by dates to mid 2027. Manifold: a formal ceasefire along "
     "the whole front taking effect in 2026. Kalshi has no ceasefire event open.",
     '(Russia Ukraine) (ceasefire OR "peace deal" OR "peace talks")', ["Russo-Ukrainian_war_(2022–present)", "Peace_negotiations_in_the_Russo-Ukrainian_war_(2022–present)"]),
    ("putin-out", "Putin out as president of Russia", "world", None, "31195", None, (None, "same", None),
     "Polymarket only: Putin ceases to be president for any period, by dates to mid 2027.",
     '"Putin"', ["Vladimir_Putin"]),
    ("xi-out-2026", "Xi Jinping out of power before 2027", "world", None, "30828", "HdLcgYF0uQfJdtMZKHCh",
     (None, "same", "close"),
     "Polymarket: Xi removed as General Secretary for any length of time. Manifold: Xi stops leading China in title or "
     "in fact.",
     '"Xi Jinping"', ["Xi_Jinping"]),
    ("time-poy-2026", "TIME Person of the Year 2026", "culture", "KXTIME-26", "528018", "2z9QdLUL2Q",
     ("same", "same", "close"),
     "Kalshi and Polymarket: the person or thing named. Manifold groups some answers together.",
     '"Person of the Year"', ["Time_Person_of_the_Year"]),
    ("best-ai-2026", "Which company has the top AI model at the end of 2026", "science_tech", "KXLLM1-26DEC31", "556382",
     None, ("same", "same", None),
     "Both read the LMArena text leaderboard on 31 December 2026 (Kalshi at 10:00 ET, Polymarket at 12:00 ET).",
     '("AI model" OR "large language model") (OpenAI OR Google OR Anthropic OR xAI)', ["Large_language_model"]),
    ("oscars-best-picture", "Best Picture at the 2027 Oscars", "culture", "KXOSCARPIC-27", "759150", "h5hy0IZsnN",
     ("same", "same", "same"), "All settle on the Best Picture winner at the 99th Academy Awards (14 March 2027).",
     '"Best Picture" (Oscar OR Oscars OR "Academy Awards")', ["99th_Academy_Awards"]),
    ("game-awards-goty-2026", "Game of the Year at The Game Awards 2026", "culture", "KXGAMEAWARDS-2026", "797729",
     "OgdzQl6Stt", ("same", "same", "same"), "All settle on Game of the Year at The Game Awards on 10 December 2026.",
     '"Game Awards" OR "Game of the Year"', ["The_Game_Awards_2026"]),
    ("aliens-confirmed", "The US government confirms aliens exist", "science_tech", "KXALIENS-27", "90177",
     "SzSuIPsR60", ("same", "same", "same"),
     "Same wording on Kalshi and Polymarket (a president, cabinet member, Joint Chief or federal agency says it "
     "definitively); Manifold resolves as Kalshi. Both venues list deadline ladders; compare at matching dates.",
     '(aliens OR extraterrestrial OR UAP) (Pentagon OR Congress OR disclosure)', ["Unidentified_flying_object"]),
    ("hantavirus-2026", "Hantavirus becomes a global health emergency in 2026", "science_tech", "KXNEWOUTBREAKHANTA-26",
     "448037", "6PuZLQhqn5", ("close", "same", "same"),
     "Polymarket and Manifold need WHO to call it a pandemic; Kalshi needs a WHO Public Health Emergency of "
     "International Concern, a lower bar.",
     'hantavirus', ["Hantavirus"]),
    ("hottest-year-2026", "Whether 2026 is the hottest year on record", "weather_climate", "KXGTEMP-26", "79905",
     "PZnRZhLUgt", ("same", "close", "close"),
     "Kalshi: NASA GISS value above 2025's and 1.28 C. Polymarket: 2026's rank in the land-ocean index. Manifold: "
     "NOAA's ranking, a tie resolves 50-50. Different agencies can disagree.",
     '"hottest year" OR "warmest year"', ["Global_surface_temperature"]),
    ("bitcoin-high-2026", "How high Bitcoin goes in 2026", "crypto", "KXBTCMAXY-26DEC31", "89502", None,
     ("same", "same", None),
     "Both settle on price thresholds touched during 2026 (Kalshi on the CF Bitcoin Real-Time Index). A year-long "
     "question, not a short-dated crypto market.",
     'Bitcoin (price OR record)', ["Bitcoin"]),
    ("super-bowl-lxi", "Who wins Super Bowl LXI", "sports", "KXSB-27", "202857", "OZ68l8zAn2", ("same", "same", "same"),
     "All settle on the 2026 season's NFL champion (Super Bowl LXI, February 2027).",
     '"Super Bowl"', ["Super_Bowl_LXI"]),
    ("nba-2027", "Who wins the 2027 NBA Finals", "sports", "KXNBA-27", "478277", None, ("same", "same", None),
     "Both settle on the 2026-27 NBA champion.", '"NBA Finals" OR "NBA championship"', ["2026–27_NBA_season"]),
    ("cfp-2027", "Who wins the College Football Playoff national title", "sports", "KXNCAAF-27", None, "qqu06802NC",
     ("same", None, "same"),
     "Both settle on the winner of the 2026-27 CFP National Championship game. Polymarket lists only 'make the "
     "championship' markets.", '"College Football Playoff"', ["2026–27_College_Football_Playoff"]),
    ("ucl-2027", "Who wins the 2026-27 Champions League", "sports", "KXUCL-27", "659671", None, ("same", "same", None),
     "Both settle on the 2026-27 UEFA Champions League winner.", '"Champions League"', ["2026–27_UEFA_Champions_League"]),
    ("epl-2027", "Who wins the 2026-27 Premier League", "sports", "KXPREMIERLEAGUE-27", "659518", "gAclqRZUE9",
     ("same", "same", "same"), "All settle on the 2026-27 Premier League champion.", '"Premier League" (title OR leaders)',
     ["2026–27_Premier_League"]),
    ("stanley-cup-2027", "Who wins the 2027 Stanley Cup", "sports", "KXNHL-27", "588160", None, ("same", "same", None),
     "Both settle on the 2026-27 NHL champion.", '"Stanley Cup"', ["2026–27_NHL_season"]),
]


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


def main():
    pe = json.loads((D / "polymarket_selected.json").read_text())
    me = json.loads((D / "manifold_selected.json").read_text())
    rows = []
    for slug, title, cat, k, p, m, (mk, mp, mm), note, gq, wiki in Q:
        r = dict(slug=slug, title=title, category=cat, kalshi_event_ticker=k, polymarket_event_id=p,
                 manifold_market_id=m, match_kalshi=mk, match_polymarket=mp, match_manifold=mm, rules_note=note,
                 gdelt_query=gq, wikipedia_articles=wiki)
        opens, closes = [], []
        if k:
            e = kalshi_event(k)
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
            e = pe[p]
            r["polymarket_title"] = e.get("title")
            r["polymarket_slug"] = e.get("slug")
            r["polymarket_n_markets"] = len(e.get("markets") or [])
            r["polymarket_rules"] = (e.get("description") or "")[:1500]
            r["polymarket_url"] = f"https://polymarket.com/event/{e.get('slug')}"
            r["polymarket_open_ts"] = iso(e.get("startDate") or e.get("creationDate"))
            r["polymarket_close_ts"] = iso(e.get("endDate"))
            opens += [r["polymarket_open_ts"]] if r["polymarket_open_ts"] else []
        if m:
            d = me[m]
            r["manifold_title"] = d.get("question")
            r["manifold_outcome_type"] = d.get("outcomeType")
            r["manifold_rules"] = (d.get("textDescription") or "")[:1500]
            r["manifold_url"] = d.get("url")
            r["manifold_open_ts"] = ms(d.get("createdTime"))
            r["manifold_close_ts"] = ms(d.get("closeTime"))
            r["manifold_unique_traders"] = d.get("uniqueBettorCount")
            opens += [r["manifold_open_ts"]]
        r["first_open_ts"] = min(opens) if opens else None
        rows.append(r)
    cols = ["slug", "title", "category", "kalshi_event_ticker", "polymarket_event_id", "manifold_market_id",
            "match_kalshi", "match_polymarket", "match_manifold", "rules_note", "gdelt_query", "wikipedia_articles",
            "first_open_ts", "kalshi_title", "kalshi_n_markets", "kalshi_open_ts", "kalshi_close_ts", "kalshi_rules",
            "kalshi_url", "polymarket_title", "polymarket_slug", "polymarket_n_markets", "polymarket_open_ts",
            "polymarket_close_ts", "polymarket_rules", "polymarket_url", "manifold_title", "manifold_outcome_type",
            "manifold_open_ts", "manifold_close_ts", "manifold_unique_traders", "manifold_rules", "manifold_url"]
    rows = [{c: r.get(c) for c in cols} for r in rows]
    con = db()
    con.register("t", pa.Table.from_pylist(rows))
    write_table(con, """select * replace (first_open_ts::TIMESTAMP as first_open_ts, kalshi_open_ts::TIMESTAMP as kalshi_open_ts,
        kalshi_close_ts::TIMESTAMP as kalshi_close_ts, polymarket_open_ts::TIMESTAMP as polymarket_open_ts,
        polymarket_close_ts::TIMESTAMP as polymarket_close_ts, manifold_open_ts::TIMESTAMP as manifold_open_ts,
        manifold_close_ts::TIMESTAMP as manifold_close_ts), '2026-12-09' as picked_on from t""",
                "pm_tracked_questions", ["slug"])


if __name__ == "__main__":
    main()
