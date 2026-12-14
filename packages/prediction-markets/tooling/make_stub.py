# Stub page tables for building the app before the score step lands. Every number here is invented; every pm_app_
# table carries is_sample = true, and the app stamps those sections "Sample data". Shapes follow design/tables-app.md
# column for column. Deterministic: the same seed writes the same files.
#   pipeline/.venv/bin/python -I tooling/make_stub.py [out_dir]   (default data-local/work/app/stub)
import math
import zlib
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

PKG = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else PKG / "data-local" / "work" / "app" / "stub"
OUT.mkdir(parents=True, exist_ok=True)
R = random.Random(20261209)
UTC = timezone.utc
NOW = datetime(2026, 12, 8, 23, 0, tzinfo=UTC)
TODAY = NOW.date()

CATS = ["politics_us", "elections_us", "world", "economy", "fed", "markets_finance", "crypto", "sports", "combos",
        "weather_climate", "culture", "science_tech", "other"]
HZ = {"h1": 1, "h7": 7, "h30": 30, "h90": 90, "h180": 180, "open_plus_7": None}
# how timid prices are at each horizon (the true Yes rate is further from 50 than the price)
TIMID = {"h1": 0.03, "h7": 0.08, "h30": 0.15, "h90": 0.19, "h180": 0.22, "open_plus_7": 0.2}
VENUES = ["kalshi", "polymarket", "manifold"]

T = {
    "s": pa.string(), "d": pa.float64(), "i": pa.int64(), "b": pa.bool_(), "ts": pa.timestamp("us", tz="UTC"),
    "day": pa.date32(),
}


def write(name, cols, rows, sample=True):
    """cols: [(name, type key)]; rows: list of dicts. Checks the key columns are unique when given."""
    if sample:
        cols = cols + [("is_sample", "b")]
        for r in rows:
            r["is_sample"] = True
    schema = pa.schema([(c, T[t]) for c, t in cols])
    data = {c: [r.get(c) for r in rows] for c, _ in cols}
    pq.write_table(pa.table(data, schema=schema), OUT / f"{name}.parquet")
    print(f"{name:28} {len(rows):6} rows")


def uniq(rows, *key):
    seen = set()
    for r in rows:
        k = tuple(r[c] for c in key)
        assert k not in seen, (key, k)
        seen.add(k)


def clamp(x, lo=0.005, hi=0.995):
    return max(lo, min(hi, x))


def wilson(k, n, z=1.96):
    if not n:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def logit(p):
    return math.log(p / (1 - p))


def inv(x):
    return 1 / (1 + math.exp(-x))


# ---------------------------------------------------------------------------------------------------------------
# calibration: per venue x category x horizon x bin, then pooled rows for venue all and category all
cal = {}
for v in VENUES:
    vb = {"kalshi": 1.0, "polymarket": 0.9, "manifold": 1.15}[v]
    for c in CATS:
        size = {"sports": 3.0, "combos": 0.6, "crypto": 2.0, "elections_us": 1.2}.get(c, 1.0) * (0.35 if v == "manifold" else 1)
        for h in HZ:
            for b in range(10):
                lo = b / 10
                n = int(R.uniform(15, 260) * size * (1.6 if b in (0, 9) else 1))
                mp = lo + 0.05 + R.uniform(-0.015, 0.015)
                yes = clamp(0.5 + (mp - 0.5) * (1 + TIMID[h] * vb) + R.gauss(0, 0.025), 0.005, 0.995)
                k = round(yes * n)
                cal[(v, c, h, lo)] = [n, mp * n, k]


def pooled(vs, cs, h, lo):
    n = sum(cal[(v, c, h, lo)][0] for v in vs for c in cs)
    s = sum(cal[(v, c, h, lo)][1] for v in vs for c in cs)
    k = sum(cal[(v, c, h, lo)][2] for v in vs for c in cs)
    return n, s, k


cal_rows = []
for vv in ["all"] + VENUES:
    vs = VENUES if vv == "all" else [vv]
    for cc in ["all"] + CATS:
        cs = CATS if cc == "all" else [cc]
        tot = {h: [pooled(vs, cs, h, b / 10) for b in range(10)] for h in HZ}
        for h in HZ:
            base = sum(x[2] for x in tot[h]) / sum(x[0] for x in tot[h])
            for b, (n, s, k) in enumerate(tot[h]):
                lo_, hi_ = wilson(k, n)
                cal_rows.append(dict(venue=vv, category=cc, horizon=h, bin_lo=b / 10, n=n, mean_price=s / n,
                                     yes_rate=k / n, lo=lo_, hi=hi_, base_rate=base))
uniq(cal_rows, "venue", "category", "horizon", "bin_lo")
write("pm_app_calibration", [("venue", "s"), ("category", "s"), ("horizon", "s"), ("bin_lo", "d"), ("n", "i"),
                             ("mean_price", "d"), ("yes_rate", "d"), ("lo", "d"), ("hi", "d"), ("base_rate", "d")], cal_rows)
CAL = {(r["venue"], r["category"], r["horizon"], r["bin_lo"]): r for r in cal_rows}

# the scored markets the model's track records are measures over: each cell's n markets at its mean price, k of
# them came true, so the model's calibration equals pm_app_calibration above
base_ch = {(c, h): CAL[("all", c, h, 0.0)]["base_rate"] for c in CATS for h in HZ}
scored = []
for (v, c, h, lo), (n, s_, k) in cal.items():
    mp = s_ / n
    for i in range(n):
        scored.append(dict(venue=v, market_id=f"{v[:1].upper()}-SAMPLE-{c}-{h}-{int(lo * 10)}-{i}", horizon=h,
                           event_key=f"{v}:SAMPLE-{c}-{h}-{int(lo * 10)}-{i // 3}", category=c, question="Sample question",
                           outcome_label=None, url=None, currency="mana" if v == "manifold" else "usd", ts=NOW,
                           anchor_ts=NOW, anchor_basis="scheduled_close", days_to_anchor=float(HZ[h] or 30),
                           scheduled_close_ts=NOW, answer_ts=None, settled_ts=NOW, price=mp, price_raw=mp, y=1.0 if i < k else 0.0,
                           is_thin=False, is_multi=False, spread=None, premium_to_date=10 ** R.uniform(2.5, 6.5),
                           base_rate=base_ch[(c, h)], fee=0.0, half_spread=0.0, built_at=NOW))
write("pm_scored", [("venue", "s"), ("market_id", "s"), ("horizon", "s"), ("event_key", "s"), ("category", "s"),
                    ("question", "s"), ("outcome_label", "s"), ("url", "s"), ("currency", "s"), ("ts", "ts"),
                    ("anchor_ts", "ts"), ("anchor_basis", "s"), ("days_to_anchor", "d"), ("scheduled_close_ts", "ts"),
                    ("answer_ts", "ts"), ("settled_ts", "ts"), ("price", "d"), ("price_raw", "d"), ("y", "d"), ("is_thin", "b"),
                    ("is_multi", "b"), ("spread", "d"), ("premium_to_date", "d"), ("base_rate", "d"), ("fee", "d"),
                    ("half_spread", "d"), ("built_at", "ts")], scored)

skill_rows = []
for vv in ["all"] + VENUES:
    for cc in ["all"] + CATS:
        for h in HZ:
            bins = [CAL[(vv, cc, h, b / 10)] for b in range(10)]
            N = sum(r["n"] for r in bins)
            brier = sum(r["n"] * (r["yes_rate"] * (1 - r["mean_price"]) ** 2 + (1 - r["yes_rate"]) * r["mean_price"] ** 2) for r in bins) / N
            ll = -sum(r["n"] * (r["yes_rate"] * math.log(r["mean_price"]) + (1 - r["yes_rate"]) * math.log(1 - r["mean_price"])) for r in bins) / N
            base = bins[0]["base_rate"]
            bb = base * (1 - base)
            slope = 1 + TIMID[h] * {"kalshi": 1.0, "polymarket": 0.9, "manifold": 1.15, "all": 1.0}[vv] * R.uniform(0.8, 1.25)
            w = 1.6 / math.sqrt(N)
            skill_rows.append(dict(venue=vv, category=cc, horizon=h, n_markets=N, n_events=int(N * R.uniform(0.3, 0.7)),
                                   brier=brier, log_loss=ll, base_rate=base, brier_base=bb, skill=1 - brier / bb,
                                   slope=slope, slope_lo=slope - w * 4, slope_hi=slope + w * 4))
write("pm_app_skill", [("venue", "s"), ("category", "s"), ("horizon", "s"), ("n_markets", "i"), ("n_events", "i"),
                       ("brier", "d"), ("log_loss", "d"), ("base_rate", "d"), ("brier_base", "d"), ("skill", "d"),
                       ("slope", "d"), ("slope_lo", "d"), ("slope_hi", "d")], skill_rows)


def record(price, days):
    """Where a price's track record is looked up (the model attaches it): the nearest standard horizon on a log scale
    (none past 1.5 times the farthest), and the price's bin."""
    best = None
    far = max(d for d in HZ.values() if d)
    for h, d in HZ.items():
        if d is None or days > far * 1.5:
            continue
        r = abs(math.log(max(days, 0.5) / d))
        if best is None or r < best[1]:
            best = (h, r)
    return dict(record_horizon_at=best[0] if best else None, record_bin_at=min(0.9, math.floor(price * 10) / 10))


# ---------------------------------------------------------------------------------------------------------------
# the questions on the board. Titles are shaped like real ones; names are placeholders on purpose.
Qs = [
    # id, section, category, title, short, kind, outcomes [(label, price)], close, venues, blurb
    ("fed-jan-2027", "fed_economy", "fed", "Fed decision at the 27 January 2027 meeting", "Fed, January meeting", "multi",
     [("Hold", 0.71), ("Cut 25 bp", 0.26), ("Hike 25 bp", 0.03)], date(2027, 1, 27), ["kalshi", "polymarket"],
     "Settles on the target range the Federal Reserve announces after the meeting."),
    ("cpi-dec-2026", "fed_economy", "economy", "December CPI up more than 2.8% on a year earlier", "December CPI over 2.8%", "binary",
     [(None, 0.46)], date(2027, 1, 13), ["kalshi", "polymarket"],
     "Settles on the first print of the year-on-year CPI change the BLS publishes in January."),
    ("payrolls-dec-2026", "fed_economy", "economy", "December payrolls up by more than 100,000", "December payrolls", "binary",
     [(None, 0.52)], date(2027, 1, 8), ["kalshi"], "Settles on the first print of nonfarm payrolls in the BLS jobs report."),
    ("recession-2027", "fed_economy", "economy", "A US recession starts in 2027", "Recession in 2027", "binary",
     [(None, 0.19)], date(2027, 12, 31), ["kalshi", "polymarket", "manifold"],
     "Settles Yes if the NBER dates a recession as starting in 2027, or by two negative quarters of GDP."),
    ("shutdown-jan-2027", "politics", "politics_us", "The federal government shuts down before 31 January 2027",
     "Shutdown by 31 January", "binary", [(None, 0.22)], date(2027, 1, 31), ["kalshi", "polymarket"],
     "Settles Yes if a lapse in appropriations closes federal agencies before the date."),
    ("scotus-contracts", "politics", "politics_us", "The Supreme Court agrees to hear the sports event contracts case this term",
     "Court takes the contracts case", "binary", [(None, 0.41)], date(2027, 6, 30), ["kalshi", "polymarket"],
     "Settles on the Court's order list: Yes if it grants review before the term ends."),
    ("fed-chair-2027", "politics", "politics_us", "The Senate confirms a new Fed chair by 31 March 2027", "Fed chair confirmed", "binary",
     [(None, 0.64)], date(2027, 3, 31), ["kalshi", "polymarket", "manifold"],
     "Settles Yes on a Senate confirmation vote for a new chair of the Federal Reserve before the date."),
    ("dem-nominee-2028", "elections", "elections_us", "Democratic nominee for president in 2028", "Democratic nominee 2028", "multi",
     [("Candidate A", 0.24), ("Candidate B", 0.17), ("Candidate C", 0.11)], date(2028, 8, 20),
     ["kalshi", "polymarket", "manifold"], "Settles on the candidate the party's convention nominates."),
    ("house-2028", "elections", "elections_us", "Democrats win the House in 2028", "House control 2028", "binary",
     [(None, 0.58)], date(2028, 11, 7), ["kalshi", "polymarket"],
     "Settles on which party holds a majority of seats when the next Congress is seated."),
    ("ceasefire-2027", "world", "world", "A ceasefire between Russia and Ukraine by 30 June 2027", "Ceasefire by June", "binary",
     [(None, 0.28)], date(2027, 6, 30), ["kalshi", "polymarket", "manifold"],
     "Settles Yes if both governments announce a general ceasefire before the date."),
    ("uk-pm-2027", "world", "world", "A new UK prime minister by the end of 2027", "New UK prime minister", "binary",
     [(None, 0.33)], date(2027, 12, 31), ["polymarket", "manifold"],
     "Settles Yes if anyone other than the current prime minister holds the office before the date."),
    ("best-picture-2027", "culture", "culture", "Best Picture at the 2027 Oscars", "Best Picture 2027", "multi",
     [("Film A", 0.31), ("Film B", 0.22), ("Film C", 0.14)], date(2027, 3, 14), ["kalshi", "polymarket"],
     "Settles on the film the Academy names at the ceremony."),
    ("person-of-year-2026", "culture", "culture", "Time names a tech figure Person of the Year 2026", "Person of the Year", "binary",
     [(None, 0.18)], date(2026, 12, 11), ["kalshi", "polymarket"], "Settles on Time magazine's announcement."),
    ("super-bowl-lxi", "sports", "sports", "Super Bowl LXI winner", "Super Bowl LXI", "multi",
     [("Team A", 0.19), ("Team B", 0.15), ("Team C", 0.11)], date(2027, 2, 14), ["kalshi", "polymarket"],
     "Settles on the team that wins the game."),
    ("nba-2027", "sports", "sports", "2027 NBA champion", "NBA champion 2027", "multi",
     [("Team D", 0.27), ("Team E", 0.18), ("Team F", 0.09)], date(2027, 6, 20), ["kalshi", "polymarket"],
     "Settles on the team that wins the finals."),
    ("world-series-2027", "sports", "sports", "2027 World Series winner", "World Series 2027", "multi",
     [("Team G", 0.14), ("Team H", 0.12), ("Team I", 0.08)], date(2027, 11, 3), ["kalshi", "polymarket"],
     "Settles on the team that wins the series."),
]
MOVE = {q[0]: R.uniform(-0.09, 0.09) for q in Qs}
MOVE["fed-jan-2027"] = 0.11
MOVE["shutdown-jan-2027"] = -0.08

board, qmk, questions, spark, qpath, qnews = [], [], [], [], [], []
rank_in = {}
VENUE_URL = {"kalshi": "https://kalshi.com/markets/", "polymarket": "https://polymarket.com/event/",
             "manifold": "https://manifold.markets/"}
RULE = {"kalshi": "Kalshi settles on {src}. ", "polymarket": "Polymarket settles on {src}, with disputes put to its resolver. ",
        "manifold": "Manifold's market creator settles on {src}. "}


def walk_back(end, days, vol, seed):
    """a daily path in logit space that ends at `end`; returns oldest first"""
    rr = random.Random(seed)
    x = logit(clamp(end, 0.01, 0.99))
    out = [end]
    for _ in range(days - 1):
        x -= rr.gauss(0, vol)
        out.append(inv(x))
    return out[::-1]


for qi, (qid, sec, cat, title, short, kind, outs, close, vens, blurb) in enumerate(Qs):
    rank_in[sec] = rank_in.get(sec, 0) + 1
    days = (datetime(close.year, close.month, close.day, 21, tzinfo=UTC) - NOW).total_seconds() / 86400
    first = TODAY - timedelta(days=R.choice([95, 140, 210, 300]))
    questions.append(dict(question_id=qid, title=title, short_title=short, category=cat, board_section=sec, kind=kind,
                          blurb=blurb, scheduled_close_ts=datetime(close.year, close.month, close.day, 21, tzinfo=UTC),
                          n_venues=len(vens), first_day=first, news_terms=short.lower(), wiki_article=short))
    prem = {v: R.uniform(20_000, 2_500_000) * (0.02 if v == "manifold" else 1) for v in vens}
    lead = max(vens, key=lambda v: prem[v])
    for oi, (lab, p) in enumerate(outs):
        for v in vens:
            off = 0 if v == lead else R.uniform(-0.03, 0.03)
            pn = clamp(p + off, 0.01, 0.99)
            mv = MOVE[qid] * (1 if oi == 0 else -0.5) + R.uniform(-0.01, 0.01)
            p7 = clamp(pn - mv, 0.01, 0.99)
            mid = f"{v[:1].upper()}-SAMPLE-{qi:02d}{oi}"
            thin = v == "manifold" and R.random() < 0.5
            rec = record(pn, days)
            row = dict(question_id=qid, board_section=sec, section_rank=rank_in[sec], title=title, outcome_label=lab,
                       outcome_rank=oi + 1, venue=v, market_id=mid, url=VENUE_URL[v] + "sample-" + qid,
                       category=cat, is_lead=(v == lead), price_now=pn,
                       price_basis="midpoint" if v != "manifold" else "vwap_24h",
                       price_ts=NOW - timedelta(minutes=R.randint(3, 50)), price_7d_ago=p7, move_7d=pn - p7,
                       premium_7d=prem[v] * R.uniform(0.05, 0.2) / (oi + 1), open_interest=prem[v] * R.uniform(0.3, 1.2) / (oi + 1),
                       scheduled_close_ts=datetime(close.year, close.month, close.day, 21, tzinfo=UTC),
                       days_to_close=days, is_thin=thin, **rec)
            board.append(row)
            src = blurb.split("on ", 1)[-1].rstrip(".") if "on " in blurb else "the official result"
            qmk.append(dict(question_id=qid, venue=v, market_id=mid, outcome_label=lab, outcome_rank=oi + 1, category=cat, price_now=pn,
                            price_7d_ago=p7, price_basis=row["price_basis"], scheduled_close_ts=row["scheduled_close_ts"],
                            days_to_close=days, rules=RULE[v].format(src=src) + "A void returns what was paid.",
                            settles_on=src[:1].upper() + src[1:], same_contract=not (v == "manifold" or (qi % 5 == 2 and v == "polymarket")),
                            match_note=None if not (v == "manifold" or (qi % 5 == 2 and v == "polymarket")) else
                            ("Play money, settled by the market's creator." if v == "manifold" else "Counts an announcement, not the official record."),
                            volume_notional=prem[v] * R.uniform(2, 4) / (oi + 1), volume_premium=prem[v] / (oi + 1),
                            open_interest=row["open_interest"], url=row["url"], is_thin=thin, **rec))
            path = walk_back(pn, (TODAY - first).days + 1, 0.07, zlib.crc32(repr((qid, oi, v)).encode()) & 0xFFFF)
            # pin the price 7 days ago
            path[-8] = p7
            for d, pp in enumerate(path):
                day = first + timedelta(days=d)
                qpath.append(dict(question_id=qid, venue=v, outcome_label=lab, day=day, price=pp,
                                  premium=prem[v] / 60 * R.uniform(0.2, 2.0) / (oi + 1)))
                if (TODAY - day).days < 30:
                    spark.append(dict(venue=v, market_id=mid, day=day, price=pp))
    for d in range((TODAY - first).days + 1):
        day = first + timedelta(days=d)
        spike = 6 if R.random() < 0.04 else 1
        qnews.append(dict(question_id=qid, day=day, news_articles=int(R.uniform(5, 60) * spike),
                          page_views=None if qi % 4 == 3 else int(R.uniform(800, 9000) * spike)))
uniq(board, "question_id", "venue", "outcome_label")
B_COLS = [("question_id", "s"), ("board_section", "s"), ("section_rank", "i"), ("title", "s"), ("outcome_label", "s"),
          ("outcome_rank", "i"), ("venue", "s"), ("market_id", "s"), ("url", "s"), ("category", "s"), ("is_lead", "b"),
          ("price_now", "d"), ("price_basis", "s"), ("price_ts", "ts"), ("price_7d_ago", "d"), ("move_7d", "d"),
          ("premium_7d", "d"), ("open_interest", "d"), ("scheduled_close_ts", "ts"), ("days_to_close", "d"),
          ("is_thin", "b")]
REC_COLS = [("record_horizon_at", "s"), ("record_bin_at", "d")]
write("pm_app_board", B_COLS + REC_COLS, board)
write("pm_app_questions", [("question_id", "s"), ("title", "s"), ("short_title", "s"), ("category", "s"),
                           ("board_section", "s"), ("kind", "s"), ("blurb", "s"), ("scheduled_close_ts", "ts"),
                           ("n_venues", "i"), ("first_day", "day"), ("news_terms", "s"), ("wiki_article", "s")], questions)
write("pm_app_q_markets", [("question_id", "s"), ("venue", "s"), ("market_id", "s"), ("outcome_label", "s"),
                           ("outcome_rank", "i"), ("category", "s"), ("price_now", "d"), ("price_7d_ago", "d"), ("price_basis", "s"),
                           ("scheduled_close_ts", "ts"), ("days_to_close", "d"), ("rules", "s"), ("settles_on", "s"),
                           ("same_contract", "b"), ("match_note", "s"), ("volume_notional", "d"), ("volume_premium", "d"),
                           ("open_interest", "d"), ("url", "s"), ("is_thin", "b")] + REC_COLS, qmk)
uniq(qpath, "question_id", "venue", "outcome_label", "day")
write("pm_app_q_path", [("question_id", "s"), ("venue", "s"), ("outcome_label", "s"), ("day", "day"), ("price", "d"),
                        ("premium", "d")], qpath)
write("pm_app_q_news", [("question_id", "s"), ("day", "day"), ("news_articles", "i"), ("page_views", "i")], qnews)

# movers: 20 markets, some on the board, most not
movers = []
mv_titles = ["Bitcoin above $120,000 on 31 December", "Rain in a named city on a named day", "Team J wins its next match",
             "A named film tops the weekend box office", "Gas price average above $3 on 1 January",
             "A named bill passes the Senate this month", "Snow in a named city by Christmas", "Team K makes the playoffs",
             "Ether above $5,000 on 31 December", "A named company announces layoffs this month",
             "An album debuts at number one", "Temperature high in a named city above 50F",
             "A named country holds an early election", "Unemployment rate at 4.5% or more in December",
             "S&P 500 up in December", "A named player wins the award", "A named tariff takes effect by 1 February",
             "A storm makes landfall this month"]
mcats = ["crypto", "weather_climate", "sports", "culture", "economy", "politics_us", "weather_climate", "sports", "crypto",
         "markets_finance", "culture", "weather_climate", "world", "economy", "markets_finance", "sports", "politics_us",
         "weather_climate"]
cand = []
for i, t in enumerate(mv_titles):
    pn = R.uniform(0.05, 0.95)
    mv = R.choice([-1, 1]) * R.uniform(0.12, 0.45)
    cand.append(dict(venue=R.choice(["kalshi", "polymarket"]), market_id=f"M-SAMPLE-{i:02d}", question_id=None, title=t,
                     outcome_label=None, category=mcats[i], price_now=pn, price_7d_ago=clamp(pn - mv, 0.01, 0.99),
                     premium_7d=R.uniform(10_000, 900_000)))
for b in board:
    if b["is_lead"] and b["outcome_rank"] == 1 and b["question_id"] in ("fed-jan-2027", "shutdown-jan-2027"):
        cand.append(dict(venue=b["venue"], market_id=b["market_id"], question_id=b["question_id"], title=b["title"],
                         outcome_label=b["outcome_label"], category=b["category"], price_now=b["price_now"],
                         price_7d_ago=b["price_7d_ago"], premium_7d=b["premium_7d"]))
for c in cand:
    c["move_7d"] = c["price_now"] - c["price_7d_ago"]
    c["url"] = VENUE_URL[c["venue"]] + "sample-" + c["market_id"].lower()
cand.sort(key=lambda c: (-abs(c["move_7d"]), -c["premium_7d"], c["market_id"]))
for i, c in enumerate(cand[:20]):
    c["rank"] = i + 1
    movers.append(c)
    if c["question_id"] is None:
        for d, pp in enumerate(walk_back(c["price_now"], 30, 0.05, i)):
            day = TODAY - timedelta(days=29 - d)
            pp = c["price_7d_ago"] if d == 22 else pp
            spark.append(dict(venue=c["venue"], market_id=c["market_id"], day=day, price=pp))
write("pm_app_movers", [("rank", "i"), ("venue", "s"), ("market_id", "s"), ("question_id", "s"), ("title", "s"),
                        ("outcome_label", "s"), ("category", "s"), ("price_now", "d"), ("price_7d_ago", "d"),
                        ("move_7d", "d"), ("premium_7d", "d"), ("url", "s")], movers)
uniq(spark, "venue", "market_id", "day")
write("pm_app_spark", [("venue", "s"), ("market_id", "s"), ("day", "day"), ("price", "d")], spark)

# ---------------------------------------------------------------------------------------------------------------
# trust page extras
BANDS = [("under_1k", "Under $1,000", True), ("1k_10k", "$1,000 to $10,000", False), ("10k_100k", "$10,000 to $100,000", False),
         ("100k_1m", "$100,000 to $1M", False), ("over_1m", "Over $1M", False)]
money = []
for vv in ["all", "kalshi", "polymarket", "manifold"]:
    for i, (k, lab, thin) in enumerate(BANDS):
        bb = 0.235
        br = bb * (0.86 - 0.025 * i + R.uniform(-0.02, 0.02)) * (1.08 if thin else 1)
        money.append(dict(venue=vv, band=k, band_label=lab, band_order=i, is_thin=thin,
                          n=int(R.uniform(300, 6000) / (i + 1)) if not (vv == "manifold" and i > 2) else int(R.uniform(10, 40)),
                          brier=br, brier_base=bb, skill=1 - br / bb))
write("pm_app_money", [("venue", "s"), ("band", "s"), ("band_label", "s"), ("band_order", "i"), ("is_thin", "b"), ("n", "i"),
                       ("brier", "d"), ("brier_base", "d"), ("skill", "d")], money)

sq = []
for fr, tilt in (("change", -0.07), ("status_quo", 0.05)):
    for b in range(10):
        mp = b / 10 + 0.05
        n = int(R.uniform(80, 900))
        yr = clamp(mp + tilt * (1 - abs(mp - 0.5) * 1.6) + R.gauss(0, 0.015), 0.01, 0.99)
        lo, hi = wilson(round(yr * n), n)
        sq.append(dict(framing=fr, bin_lo=b / 10, n=n, mean_price=mp, yes_rate=yr, lo=lo, hi=hi))
write("pm_app_status_quo", [("framing", "s"), ("bin_lo", "d"), ("n", "i"), ("mean_price", "d"), ("yes_rate", "d"),
                            ("lo", "d"), ("hi", "d")], sq)

ls = []
edges = [0, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.0]
for v in ("kalshi", "polymarket"):
    for a, b in zip(edges, edges[1:]):
        mid = (a + b) / 2
        before = -0.45 * (1 - mid) ** 3 + 0.03 * mid + R.uniform(-0.02, 0.02)
        fee = (0.07 if v == "kalshi" else 0.04) * (1 - mid) + 0.01 / max(mid, 0.03) * 0.3
        ls.append(dict(venue=v, bucket_lo=a, bucket_hi=b, n=int(R.uniform(400, 5000)), return_before=before,
                       return_after=before - fee))
write("pm_app_longshot", [("venue", "s"), ("bucket_lo", "d"), ("bucket_hi", "d"), ("n", "i"), ("return_before", "d"),
                          ("return_after", "d")], ls)

METHODS = [("last", "Last trade before close"), ("h1", "1 day before close"), ("h7", "7 days before close"),
           ("h30", "30 days before close"), ("open_plus_7", "One week after opening"), ("per_event", "Per event, not per market (7 days)"),
           ("with_thin", "Thin markets included (7 days)"), ("over_10k", "Only markets over $10,000 (7 days)")]
BR = {"last": 0.03, "h1": 0.07, "h7": 0.12, "h30": 0.17, "open_plus_7": 0.19, "per_event": 0.14, "with_thin": 0.15, "over_10k": 0.11}
scoring = []
for i, (k, lab) in enumerate(METHODS):
    for v in VENUES:
        scoring.append(dict(method_key=k, method_label=lab, method_order=i, venue=v, n=int(R.uniform(2000, 40000) / (4 if v == "manifold" else 1)),
                            brier=BR[k] * {"kalshi": 1.0, "polymarket": 0.96, "manifold": 1.12}[v] * R.uniform(0.95, 1.05)))
write("pm_app_scoring", [("method_key", "s"), ("method_label", "s"), ("method_order", "i"), ("venue", "s"), ("n", "i"),
                         ("brier", "d")], scoring)

# ---------------------------------------------------------------------------------------------------------------
# midterms
STATES = ["AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME",
          "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA",
          "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"]
races = []
for i in range(180):
    office = "senate" if i < 35 else "governor" if i < 70 else "house"
    st = STATES[i % 50]
    dist = None if office != "house" else f"{(i * 7) % 12 + 1:02d}"
    rid = f"{ {'senate': 'SEN', 'governor': 'GOV', 'house': 'HOU'}[office]}-{st}{'-' + dist if dist else ''}"
    fp = clamp(R.betavariate(5, 1.2), 0.5, 0.995)
    marg = max(0.2, (fp - 0.5) * 60 + R.gauss(0, 5))
    won = R.random() < (fp + (1 - fp) * 0.25 if marg > 5 else fp - 0.1)
    if not won:
        marg = R.uniform(0.2, 6)
    party = R.choice(["D", "R"])
    polled = R.random() < 0.6
    pm = None if not polled else (marg if won else -marg) * R.uniform(0.4, 1.2) + R.gauss(0, 3)
    band = "0_5" if marg < 5 else "5_15" if marg < 15 else "over_15"
    races.append(dict(race_id=rid + ("" if all(r["race_id"] != rid for r in races) else f"-{i}"), state=st, office=office,
                      district=dist, label=f"{st} {office.title()}{' ' + dist if dist else ''}", venue="kalshi",
                      fav_party=party, fav_name=f"Candidate {chr(65 + i % 26)}{i // 26}", fav_price=fp,
                      winner_party=party if won else ("R" if party == "D" else "D"), fav_won=won, margin_pts=marg,
                      margin_source="certified" if R.random() < 0.8 else "latest", margin_band=band,
                      poll_margin_pts=None if pm is None else abs(pm),
                      poll_leader_party=None if pm is None else (party if pm >= 0 else ("R" if party == "D" else "D")),
                      poll_end_date=None if pm is None else date(2026, 10, R.randint(20, 31)),
                      market_on_poll_date=None if pm is None else clamp((fp if pm >= 0 else 1 - fp) + R.gauss(0, 0.06), 0.02, 0.98),
                      premium_total=R.uniform(5_000, 4_000_000) * (3 if office == "senate" else 1),
                      called_ts=datetime(2026, 11, 4, 0, 0, tzinfo=UTC) + timedelta(minutes=R.randint(0, 900)),
                      caller="Caller A", is_upset=not won))
uniq(races, "race_id")
# the margin table only: races stay in memory (race-by-race detail is the midterms2026 app's job)
for r in races:
    r["venue"] = R.choice(["kalshi", "kalshi", "polymarket"])
mm = []
for vv in ("all", "kalshi", "polymarket"):
    for i, (b, lab) in enumerate([("0_5", "Within 5 points"), ("5_15", "5 to 15 points"), ("over_15", "Over 15 points"), ("all", "All races")]):
        rs = [r for r in races if (b == "all" or r["margin_band"] == b) and (vv == "all" or r["venue"] == vv)]
        src = {r["margin_source"] for r in rs}
        mm.append(dict(venue=vv, band=b, band_label=lab, band_order=i, races=len(rs), fav_wins=sum(r["fav_won"] for r in rs),
                       win_rate=sum(r["fav_won"] for r in rs) / len(rs), margin_source=src.pop() if len(src) == 1 else "mixed"))
uniq(mm, "venue", "band")
write("pm_app_mid_margin", [("venue", "s"), ("band", "s"), ("band_label", "s"), ("band_order", "i"), ("races", "i"),
                            ("fav_wins", "i"), ("win_rate", "d"), ("margin_source", "s")], mm)

# ---------------------------------------------------------------------------------------------------------------
# the Fed and the economy
fed_next = []
OUTS = [("cut_50", "Cut 50 bp", 0, 0.01), ("cut_25", "Cut 25 bp", 1, 0.26), ("hold", "Hold", 2, 0.70), ("hike_25", "Hike 25 bp", 3, 0.03)]
for v in ("kalshi", "polymarket"):
    paths = {o: walk_back(p, 90, 0.06, zlib.crc32(repr((o, v)).encode()) & 0xFFFF) for o, _, _, p in OUTS}
    for d in range(90):
        s = sum(paths[o][d] for o, *_ in OUTS)
        for o, lab, k, _ in OUTS:
            fed_next.append(dict(meeting_date=date(2027, 1, 27), outcome=o, outcome_label=lab, outcome_order=k, venue=v,
                                 day=TODAY - timedelta(days=89 - d), price=paths[o][d] / s))
write("pm_app_fed_next", [("meeting_date", "day"), ("outcome", "s"), ("outcome_label", "s"), ("outcome_order", "i"),
                          ("venue", "s"), ("day", "day"), ("price", "d")], fed_next)
fed_past = []
meet = [date(2024, 1, 31), date(2024, 3, 20), date(2024, 5, 1), date(2024, 6, 12), date(2024, 7, 31), date(2024, 9, 18),
        date(2024, 11, 7), date(2024, 12, 18), date(2025, 1, 29), date(2025, 3, 19), date(2025, 5, 7), date(2025, 6, 18),
        date(2025, 7, 30), date(2025, 9, 17), date(2025, 10, 29), date(2025, 12, 10), date(2026, 1, 28), date(2026, 3, 18),
        date(2026, 4, 29), date(2026, 6, 17), date(2026, 7, 29), date(2026, 9, 16), date(2026, 10, 28)]
for i, m in enumerate(meet):
    dec = R.choice(["hold", "hold", "cut_25"]) if i != 5 else "cut_50"
    lab = {"hold": "Held", "cut_25": "Cut 25 bp", "cut_50": "Cut 50 bp"}[dec]
    for v in ("kalshi", "polymarket"):
        p1 = clamp(R.betavariate(12, 1.0) if i != 5 else 0.58, 0.3, 0.995)
        fed_past.append(dict(meeting_date=m, decision=dec, decision_label=lab, venue=v, price_1d=p1,
                             price_7d=clamp(p1 - R.uniform(0, 0.15), 0.2, 0.99), price_30d=clamp(p1 - R.uniform(0, 0.35), 0.1, 0.99),
                             n_outcomes=4))
write("pm_app_fed_past", [("meeting_date", "day"), ("decision", "s"), ("decision_label", "s"), ("venue", "s"),
                          ("price_1d", "d"), ("price_7d", "d"), ("price_30d", "d"), ("n_outcomes", "i")], fed_past)
macro = []
for s, lab, unit, edges_, fmt_ in (("cpi_yoy", "CPI, change on a year earlier", "percent", [2.3 + 0.1 * k for k in range(9)], "{:.1f}%"),
                                   ("payrolls", "Nonfarm payrolls, change on the month", "thousand jobs", [-50 + 50 * k for k in range(7)], "{:,.0f}k")):
    for mo in range(12):
        ref = date(2025 + (11 + mo) // 12, (11 + mo) % 12 + 1, 1)
        rel = datetime(ref.year + (ref.month // 12), ref.month % 12 + 1, 12, 13, 30, tzinfo=UTC)
        first = (2.7 + R.gauss(0, 0.16)) if s == "cpi_yoy" else (110 + R.gauss(0, 55))
        first = min(max(first, edges_[0] + 0.01), edges_[-1] - 0.01)
        center = first + R.gauss(0, 0.12 if s == "cpi_yoy" else 40)
        ws = []
        for a, b in zip(edges_ + [None], edges_[1:] + [None]):
            if b is None:
                continue
            ws.append([a, b, math.exp(-((((a + b) / 2) - center) / (0.18 if s == "cpi_yoy" else 55)) ** 2)])
        tot = sum(w for *_, w in ws)
        for a, b, w in ws:
            macro.append(dict(series=s, series_label=lab, unit=unit, reference_month=ref, release_ts=rel, first_print=first,
                              venue="kalshi", bracket_lo=a, bracket_hi=b,
                              bracket_label=f"{fmt_.format(a)} to {fmt_.format(b)}", price_1d=w / tot,
                              has_print=a <= first < b))
write("pm_app_macro", [("series", "s"), ("series_label", "s"), ("unit", "s"), ("reference_month", "day"), ("release_ts", "ts"),
                       ("first_print", "d"), ("venue", "s"), ("bracket_lo", "d"), ("bracket_hi", "d"), ("bracket_label", "s"),
                       ("price_1d", "d"), ("has_print", "b")], macro)

# ---------------------------------------------------------------------------------------------------------------
# the business
GROUP = {"politics_us": "politics", "elections_us": "politics", "world": "politics", "economy": "economy", "fed": "economy",
         "markets_finance": "economy", "crypto": "crypto", "sports": "sports", "combos": "combos", "weather_climate": "other",
         "culture": "other", "science_tech": "other", "other": "other"}
vol = []
months = [date(2024 + k // 12, k % 12 + 1, 1) for k in range(36)]
for v in ("kalshi", "polymarket", "polymarket_us"):
    for k, m in enumerate(months):
        if v == "polymarket_us" and m < date(2026, 5, 1):
            continue
        scale = {"kalshi": 2e7 * 1.16 ** k, "polymarket": 6e8 * (1.06 ** k if k < 11 else 0.6 * 1.05 ** k), "polymarket_us": 4e7 * 1.4 ** (k - 28)}[v]
        if v == "kalshi" and k >= 10:
            scale *= 1.25
        for c in CATS:
            w = {"sports": 0.15 + (0.45 if v != "polymarket" and k > 18 else 0.2) * min(1, k / 24), "combos": 0.0 if (v != "kalshi" or k < 28) else 0.45,
                 "elections_us": 0.5 if 9 <= k <= 10 else 0.2 if 32 <= k <= 34 else 0.06, "politics_us": 0.08, "crypto": 0.12,
                 "economy": 0.03, "fed": 0.03, "markets_finance": 0.04, "world": 0.05, "weather_climate": 0.02, "culture": 0.03,
                 "science_tech": 0.01, "other": 0.01}[c]
            notional = scale * w * R.uniform(0.85, 1.15)
            if notional <= 0:
                continue
            avgp = {"combos": 0.08, "sports": 0.45, "crypto": 0.3}.get(c, 0.4)
            prem = notional * avgp
            vol.append(dict(venue=v, month=m, category=c, category_group=GROUP[c], trades=int(notional / R.uniform(20, 80)),
                            notional=notional, premium=prem,
                            premium_ex_wash=prem * (1 - (0.22 if m < date(2026, 3, 30) else 0.08) * R.uniform(0.7, 1.3)) if v.startswith("polymarket") and v == "polymarket" else None,
                            open_interest_end=prem * {"politics": 2.5, "economy": 0.8, "combos": 0.05, "sports": 0.25}.get(GROUP[c], 0.6) * R.uniform(0.7, 1.3)))
uniq(vol, "venue", "month", "category")
write("pm_app_volume_month", [("venue", "s"), ("month", "day"), ("category", "s"), ("category_group", "s"), ("trades", "i"),
                              ("notional", "d"), ("premium", "d"), ("premium_ex_wash", "d"), ("open_interest_end", "d")], vol)
mvt = []
GL = [("sports", "Sports", 0.48, 0.52, 0.22, 2.1), ("combos", "Combos", 0.12, 0.31, 0.06, 7.9), ("politics", "Politics and world", 0.05, 0.03, 0.38, 0.2),
      ("economy", "Economy, Fed and markets", 0.09, 0.05, 0.14, 0.8), ("crypto", "Crypto", 0.19, 0.06, 0.11, 2.6), ("other", "Everything else", 0.07, 0.03, 0.09, 1.1)]
for g, lab, sp, sn, so, t in GL:
    mvt.append(dict(category_group=g, group_label=lab, share_premium=sp, share_notional=sn, share_open_interest=so,
                    turnover_7d=t, window_end=TODAY))
write("pm_app_money_vs_trading", [("category_group", "s"), ("group_label", "s"), ("share_premium", "d"), ("share_notional", "d"),
                                  ("share_open_interest", "d"), ("turnover_7d", "d"), ("window_end", "day")], mvt)
par = []
for i in range(600):
    n = R.choice([2, 2, 3, 3, 4, 5, 6, 8, 10])
    prod = math.prod(R.uniform(0.35, 0.92) for _ in range(n))
    par.append(dict(combo_id=f"C-SAMPLE-{i:04d}", n_legs=n, legs_product=prod,
                    combo_price=clamp(prod * (1 + 0.035 * n) * R.uniform(0.92, 1.1), 0.002, 0.99),
                    ts=NOW - timedelta(hours=R.randint(1, 2000)), premium=R.uniform(5, 5000)))
write("pm_app_parlays", [("combo_id", "s"), ("n_legs", "i"), ("combo_price", "d"), ("legs_product", "d"), ("ts", "ts"),
                         ("premium", "d")], par)
ms = []
for v, mu, sd in (("kalshi", 1.04, 0.035), ("polymarket", 1.01, 0.02), ("manifold", 1.0, 0.04)):
    for k in range(25):
        lo = round(0.80 + 0.02 * k, 2)
        x = lo + 0.01
        ms.append(dict(venue=v, sum_lo=lo, n_events=int(900 * math.exp(-((x - mu) / sd) ** 2 / 2) * (0.4 if v == "manifold" else 1)) + R.randint(0, 3)))
write("pm_app_multi_sums", [("venue", "s"), ("sum_lo", "d"), ("n_events", "i")], ms)
tp = []
for g in range(-20, 20):
    tp.append(dict(gap_lo=float(g), n_pairs=int(400 * math.exp(-((g + 0.5) / 3.2) ** 2 / 2)) + R.randint(0, 4), fee_band_cents=4.0,
                   inside_fee_band=abs(g + 0.5) < 4))
write("pm_app_two_prices", [("gap_lo", "d"), ("n_pairs", "i"), ("fee_band_cents", "d"), ("inside_fee_band", "b")], tp)
sd_rows = []
SDT = ["A named artist performs at a halftime show", "A named bill is signed by a date", "A launch happens by a date",
       "A named official leaves office by a date", "A named game is released by a date", "A named policy is announced",
       "A named country's election result", "A named outage lasts more than a day"]
for i, t in enumerate(SDT):
    a = R.choice([1.0, 0.0])
    b = R.choice([1 - a, 0.5, 0.26]) if i % 3 else 1 - a
    sd_rows.append(dict(match_id=f"X-SAMPLE-{i}", title=t, venue_a="kalshi", settled_a=a, venue_b="polymarket", settled_b=b,
                        premium_total=R.uniform(50_000, 3_000_000),
                        note=R.choice(["One venue counted a brief appearance; the other did not.", "One venue voided the market and refunded at 50 cents.",
                                       "The rules named different sources.", "One venue settled at a scalar value."])))
write("pm_app_settle_diff", [("match_id", "s"), ("title", "s"), ("venue_a", "s"), ("settled_a", "d"), ("venue_b", "s"),
                             ("settled_b", "d"), ("premium_total", "d"), ("note", "s")], sd_rows)
dates = [dict(day=date(2024, 9, 6), label="Court allows election contracts", kind="court", pages="business"),
         dict(day=date(2025, 1, 24), label="Sports contracts begin", kind="venue", pages="business"),
         dict(day=date(2025, 6, 1), label="State lawsuits begin", kind="court", pages="business"),
         dict(day=date(2026, 3, 30), label="Fees start", kind="venue", pages="business,strange"),
         dict(day=date(2026, 5, 1), label="US exchange opens", kind="venue", pages="business,strange"),
         dict(day=date(2026, 9, 15), label="Regulator rule proposed", kind="regulator", pages="business")]
write("pm_app_dates", [("day", "day"), ("label", "s"), ("kind", "s"), ("pages", "s"), ("link", "s")], dates)

# ---------------------------------------------------------------------------------------------------------------
# strange trading
aa = []
AAT = ["Who wins a named country's election", "A named team wins a named match", "Price of a coin on a named day",
       "A named official resigns by a date", "A named film's opening weekend", "Who wins a named award",
       "A named storm makes landfall", "A named company's earnings beat", "A named vote passes", "A named launch succeeds"]
for i in range(25):
    tot = R.uniform(100_000, 290_000_000) / (i + 1) ** 0.6
    sh = clamp(R.uniform(0.15, 0.92) * (1 - i / 40), 0.05, 0.95)
    aa.append(dict(rank=i + 1, venue=R.choice(["polymarket", "polymarket", "kalshi"]), market_id=f"A-SAMPLE-{i:02d}",
                   title=AAT[i % 10] + f" ({i + 1})", trigger=R.choice(["price_over_99", "result_date"]),
                   answer_ts=NOW - timedelta(days=R.randint(20, 500)), premium_total=tot, premium_after=tot * sh,
                   share_after=sh, days_after=R.randint(1, 130)))
aa.sort(key=lambda r: (-r["share_after"], r["market_id"]))
for i, r in enumerate(aa):
    r["rank"] = i + 1
write("pm_app_after_answer", [("rank", "i"), ("venue", "s"), ("market_id", "s"), ("title", "s"), ("trigger", "s"),
                              ("answer_ts", "ts"), ("premium_total", "d"), ("premium_after", "d"), ("share_after", "d"),
                              ("days_after", "i")], aa)
ww = []
wk = date(2024, 1, 1)
while wk <= TODAY:
    p = R.uniform(4e7, 9e7) * (2.5 if date(2024, 10, 1) <= wk <= date(2024, 11, 10) else 1)
    s = (0.24 if wk < date(2026, 3, 30) else 0.08) + R.gauss(0, 0.03)
    ww.append(dict(week=wk, premium=p, premium_wash=p * clamp(s, 0.01, 0.6), share_wash=clamp(s, 0.01, 0.6)))
    wk += timedelta(days=7)
write("pm_app_wash_week", [("week", "day"), ("premium", "d"), ("premium_wash", "d"), ("share_wash", "d")], ww)
wh = []
pp, kp = 0.50, 0.49
for d in range(37):
    day = date(2024, 10, 1) + timedelta(days=d)
    nb = R.uniform(-2e6, 9e6) if d < 28 else R.uniform(-3e6, 3e6)
    pp = clamp(pp + nb / 9e8 + R.gauss(0, 0.008), 0.3, 0.95)
    kp = clamp(kp + R.gauss(0.002, 0.008), 0.3, 0.99)
    if d >= 35:
        pp, kp = 0.98, 0.97
    wh.append(dict(day=day, poly_price=pp, kalshi_price=kp, gap=pp - kp, whale_net_buy=nb))
write("pm_app_whale_2024", [("day", "day"), ("poly_price", "d"), ("kalshi_price", "d"), ("gap", "d"), ("whale_net_buy", "d")], wh)
dp = []
for mk, lab, v, start_ in (("pres-2024-pm", "2024 president, Polymarket", "polymarket", 4.0), ("pres-2024-k", "2024 president, Kalshi", "kalshi", 6.5),
                           ("house-2026-pm", "2026 House, Polymarket", "polymarket", 5.0), ("house-2026-k", "2026 House, Kalshi", "kalshi", 3.5)):
    for w in range(40):
        dp.append(dict(market_key=mk, market_label=lab, venue=v, week=w,
                       impact_cents_per_100k=max(0.05, start_ * math.exp(-w / 9) * R.uniform(0.8, 1.2)),
                       premium_week=R.uniform(1e5, 1e7) * (1 + w / 5)))
write("pm_app_depth", [("market_key", "s"), ("market_label", "s"), ("venue", "s"), ("week", "i"), ("impact_cents_per_100k", "d"),
                       ("premium_week", "d")], dp)
ln = []
for i in range(40):
    c = R.choice(["world", "politics_us", "culture", "science_tech", "markets_finance", "sports"])
    ln.append(dict(event_id=f"N-SAMPLE-{i:02d}", venue=R.choice(["kalshi", "polymarket"]), market_id=f"N-SAMPLE-{i:02d}",
                   title=f"Sample announcement {i + 1}", category=c,
                   announce_ts=datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=R.randint(0, 700), hours=R.randint(0, 23)),
                   move_24h_pts=R.uniform(30, 85), premium_24h=R.uniform(10_000, 5_000_000)))
write("pm_app_led_news", [("event_id", "s"), ("venue", "s"), ("market_id", "s"), ("title", "s"), ("category", "s"),
                          ("announce_ts", "ts"), ("move_24h_pts", "d"), ("premium_24h", "d")], ln)

# ---------------------------------------------------------------------------------------------------------------
# shared: meta and credits (the score and open builders own the real ones)
meta = [dict(venue="kalshi", data_through_ts=NOW - timedelta(minutes=55), markets=2_400_000, settled=2_150_000, scored_h7=310_000, thin_h7=920_000),
        dict(venue="polymarket", data_through_ts=NOW + timedelta(minutes=10), markets=410_000, settled=360_000, scored_h7=88_000, thin_h7=150_000),
        dict(venue="polymarket_us", data_through_ts=NOW - timedelta(hours=3), markets=12_000, settled=8_000, scored_h7=2_100, thin_h7=3_900),
        dict(venue="manifold", data_through_ts=NOW - timedelta(hours=1, minutes=30), markets=190_000, settled=150_000, scored_h7=21_000, thin_h7=70_000)]
write("pm_meta", [("venue", "s"), ("data_through_ts", "ts"), ("markets", "i"), ("settled", "i"), ("scored_h7", "i"), ("thin_h7", "i")], meta)
credits = [
    ("Kalshi", "Markets, prices, trades and settlements", "Terms quoted on the real row", "https://kalshi.com/docs", "Kalshi", "not asked"),
    ("Polymarket", "Markets, prices and on-chain trades", "Terms quoted on the real row", "https://docs.polymarket.com", "Polymarket", "not asked, terms unclear"),
    ("Manifold", "Play-money markets and settlements", "Terms quoted on the real row", "https://docs.manifold.markets", "Manifold", "not asked"),
    ("Federal Reserve Board", "FOMC meeting dates and decisions", "Public domain", "https://www.federalreserve.gov", "Board of Governors of the Federal Reserve System", "not needed under the stated licence"),
    ("Bureau of Labor Statistics", "CPI and payrolls first prints", "Public domain", "https://www.bls.gov", "US Bureau of Labor Statistics", "not needed under the stated licence"),
    ("GDELT", "Daily news article counts", "Free to use with attribution", "https://www.gdeltproject.org", "The GDELT Project", "not needed under the stated licence"),
    ("Wikimedia pageviews", "Daily article views", "CC0", "https://wikimedia.org/api/rest_v1/", "Wikimedia Foundation", "not needed under the stated licence"),
    ("Good Judgment Project", "Forecasting tournament outcomes", "CC0", "https://dataverse.harvard.edu", "Good Judgment Project", "not needed under the stated licence"),
    ("2026 midterms package", "Races, candidates and results", "As its sources allow", "packages/midterms2026", "Credible community apps", "not needed under the stated licence"),
]
write("pm_credits", [("source", "s"), ("gives", "s"), ("terms", "s"), ("link", "s"), ("attribution", "s"), ("data_through", "day"),
                     ("permission", "s")],
      [dict(source=a, gives=b, terms=c, link=d, attribution=e, data_through=TODAY - timedelta(days=R.randint(0, 3)), permission=f)
       for a, b, c, d, e, f in credits])
