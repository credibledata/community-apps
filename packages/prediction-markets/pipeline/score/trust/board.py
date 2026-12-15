"""The board and the question page: pm_app_board, pm_app_spark, pm_app_movers, pm_app_questions, pm_app_q_markets,
pm_app_q_path, pm_app_q_news, from pm_tracked_questions and the venue price tables.

"Now" is each venue's own newest data (the end of the last hour in its tables), never the machine clock.
Prices follow the scoring rule's basis:
- Kalshi: the tape has no quotes, so the 24-hour VWAP up to the market's last trade hour (at most 7 days old).
- Polymarket: the newest CLOB midpoint (hourly where fetched, else the end-of-day snapshot) within 26 hours, else
  the 24-hour VWAP of the gap-filled trades.
- Manifold: open markets have no price paths in the open builder's tables, so Manifold rows carry no price (the
  question page lists them as a source only).
Each priced row names where its track record is looked up: record_horizon_at, the standard horizon nearest the
days to the anchor on a log scale (none past 1.5 times the farthest horizon), and record_bin_at, the price's 10-cent
bin. The record itself (rec_*) is attached by the model from the scored markets (model/records.malloy).

build() holds every rule. main() feeds it the local tables (load_local); the daily refresh (pipeline/daily/now.py)
feeds it the same inputs fetched from the venues' APIs.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KWORK, PKG, TABLES, duck, t, write  # noqa: E402

SECTION = {"politics_us": "politics", "elections_us": "elections", "fed": "fed_economy", "economy": "fed_economy",
           "markets_finance": "fed_economy", "crypto": "fed_economy", "world": "world", "science_tech": "world",
           "weather_climate": "world", "culture": "culture", "sports": "sports", "other": "world"}
# decision times known in advance for the tracked questions (the anchor rule); everything else anchors on its close
QUESTION_ANCHOR = {
    "fed-dec-2026": ("2026-12-09 19:00:00", "fomc_statement"),
    "fed-jan-2027": ("2027-01-27 19:00:00", "fomc_statement"),
    "fed-cuts-2026": ("2026-12-09 19:00:00", "fomc_statement"),
    "president-2028": ("2028-11-07 23:00:00", "election_day"),
    "party-2028": ("2028-11-07 23:00:00", "election_day"),
}
SHORT = {
    "aliens-confirmed": "Government confirms aliens", "best-ai-2026": "Top AI model, end of 2026",
    "bitcoin-high-2026": "Bitcoin's 2026 high", "cfp-2027": "College Football Playoff",
    "china-taiwan-2027": "China invades Taiwan by 2028", "clarity-act": "CLARITY Act becomes law",
    "cpi-nov-2026": "November 2026 CPI", "dem-nominee-2028": "Democratic nominee 2028",
    "epl-2027": "Premier League 2026-27", "fed-cuts-2026": "Fed cuts in 2026", "fed-dec-2026": "Fed, December 2026",
    "fed-jan-2027": "Fed, January 2027", "france-president-2027": "French president 2027",
    "game-awards-goty-2026": "Game of the Year 2026", "greenland": "US acquires Greenland",
    "hantavirus-2026": "Hantavirus emergency 2026", "hegseth-out": "Hegseth leaves Defense",
    "hormuz-normal": "Hormuz shipping normal", "hottest-year-2026": "2026 hottest year",
    "iran-regime-2026": "Iran's regime falls 2026", "israel-pm": "Israel's next prime minister",
    "nba-2027": "NBA champion 2027", "netanyahu-out": "Netanyahu out by 2027", "oil-high-2026": "Oil's 2026 high",
    "oscars-best-picture": "Best Picture 2027", "party-2028": "Party wins 2028",
    "president-2028": "President 2028", "putin-out": "Putin out", "rep-nominee-2028": "Republican nominee 2028",
    "russia-ukraine-ceasefire": "Russia-Ukraine ceasefire", "save-act": "SAVE Act becomes law",
    "shutdown-dec-2026": "December 2026 shutdown", "speaker-120th": "Speaker of the new House",
    "stanley-cup-2027": "Stanley Cup 2027", "super-bowl-lxi": "Super Bowl LXI", "time-poy-2026": "TIME Person of the Year",
    "trump-impeached": "House impeaches Trump", "trump-out-2026": "Trump leaves office early",
    "ucl-2027": "Champions League 2026-27", "us-iran-deal": "US-Iran nuclear deal", "us-recession-2026": "US recession 2026",
    "venezuela-leader-2026": "Venezuela's leader, end of 2026", "xi-out-2026": "Xi out before 2027",
}
# titles that match the outcomes the venues list: the open builder's title named one date or one direction
# where the venues' outcomes run past it
TITLE = {
    "shutdown-dec-2026": ("When the next federal government shutdown starts", "Next government shutdown"),
    "netanyahu-out": ("When Netanyahu leaves office as prime minister", "Netanyahu leaves office"),
    "trump-out-2026": ("When Trump leaves office early", "Trump leaves office early"),
    "bitcoin-high-2026": ("How high or low Bitcoin goes in 2026", "Bitcoin's 2026 range"),
    "oil-high-2026": ("How high oil prices go, and when", "Oil price highs"),
}
HZ = {"h730": 730, "h365": 365, "h180": 180, "h90": 90, "h30": 30, "h7": 7, "h1": 1}
PAIRS = Path(__file__).resolve().parent / "outcome_pairs.txt"
TERMS = Path(__file__).resolve().parent / "venue_terms.txt"
# a full stop after one of these is not the end of a sentence ("H.R. 22", "U.S. Senate", "St. Louis", "No. 26-299")
ABBR = re.compile(r"(?:\b[A-Z]|\b[A-Z]\.[A-Z]|\b[A-Z]\.[A-Z]\.[A-Z]|\b(?:Mr|Ms|Mrs|Dr|St|Jr|Sr|No|vs|Inc|Co|Corp|Ltd|Lt|Gen|Sen|Rep|Gov|Pres|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|e\.g|i\.e|approx|est))$")


def sentences(s: str) -> list[str]:
    s = re.sub(r"\s+", " ", s).strip()
    out, start = [], 0
    for m in re.finditer(r"[.?!]\s+(?=[A-Z0-9\"(])", s):
        if m.group(0)[0] == "." and ABBR.search(s[start:m.start()]):
            continue
        out.append(s[start:m.start() + 1])
        start = m.end()
    out.append(s[start:])
    return [x for x in out if x]


def shorten(s: str | None, cap: int = 300) -> str | None:
    """whole sentences up to cap characters; else cut at a word with an ellipsis"""
    if not s:
        return None
    parts = sentences(s)
    keep = ""
    for x in parts:
        if len((keep + " " + x).strip()) > cap:
            break
        keep = (keep + " " + x).strip()
    if keep and len(keep) >= cap * 0.4:
        return keep
    flat = " ".join(parts)
    if len(flat) <= cap:
        return flat
    cut = flat[:cap - 3]
    return cut[:cut.rfind(" ")].rstrip(",;:") + "..."


def clean_title(s: str | None) -> str | None:
    """a short title for the movers list: no "Will ...?", no tracking-week boilerplate, at most 70 characters"""
    if not s:
        return None
    x = re.sub(r"\s+", " ", s).strip()
    x = re.sub(r"^(Will|Does|Do|Is|Are|Can|Has|Have)\s+", "", x)
    x = re.sub(r"\?+$", "", x)
    x = re.sub(r"\s*(\.\.\.|…)$", "", x)
    x = re.sub(r"\s*\(?(this week|during the week of [^)]*|week of [^)?]*|for the week ending [^)?]*)\)?", "", x, flags=re.I)
    x = re.sub(r"\*+", "", x).strip(" ,;:-")
    x = x[:1].upper() + x[1:]
    if len(x) > 70:
        x = x[:67]
        x = x[:x.rfind(" ")].rstrip(",;:") + "..."
    return x


def first_sentence(s: str | None) -> str | None:
    if not s:
        return None
    x = sentences(s)[0]
    return x if x.endswith((".", "?", "!")) else x + "."


def rec_horizon(days: float | None) -> str | None:
    if days is None or days <= 0 or days > 1.5 * max(HZ.values()):
        return None
    return min(HZ, key=lambda h: (abs(math.log(days) - math.log(HZ[h])), HZ[h]))


def load_local(con) -> tuple:
    """The build's inputs from the local tables, as the views and tables build() reads; returns (kend, pend,
    app_today)."""
    # "today" as the app has it: the newest time in pm_meta (meta.py runs first)
    app_today = con.execute(f"select max(data_through_ts)::timestamp from '{TABLES / 'pm_meta.parquet'}'").fetchone()[0]
    kend = con.execute(f"select max(hour_ts) + interval 1 hour from read_parquet('{KWORK}/tape/hourly/2026-12-*.parquet')").fetchone()[0]
    pend = con.execute(f"select max(hour_ts) from {t('pm_price_hourly_polymarket')} where midpoint is not null").fetchone()[0]
    for view, table in (("tq_src", "pm_tracked_questions"), ("mk_k", "pm_markets_kalshi"), ("mk_p", "pm_markets_polymarket"),
                        ("ev_k", "pm_events_kalshi"), ("ev_p", "pm_events_polymarket"), ("rules_k", "pm_market_rules_kalshi"),
                        ("matches", "pm_matches"), ("ph_src", "pm_price_hourly_polymarket"),
                        ("pd_k", "pm_price_daily_kalshi"), ("pd_p", "pm_price_daily_polymarket"),
                        ("news_src", "pm_news_daily"), ("pv_src", "pm_pageviews_daily")):
        con.execute(f"create temp view {view} as select * from {t(table)}")
    # ---- Kalshi prices from the hourly tape (the last 45 days is enough for now, 7 days ago and the sparkline)
    con.execute(f"""create temp table kh as
        select h.market_id, h.hour_ts, h.contracts, h.premium
        from read_parquet('{KWORK}/tape/hourly/2026-1[012]-*.parquet') h
        where h.hour_ts >= TIMESTAMP '{kend}' - interval 45 day""")
    gamma = PKG / "data-local" / "raw" / "score-trust" / "gamma_week.json"
    con.execute(f"create temp view gamma_week as select id market_id, volume1wk from read_json('{gamma}')")
    return kend, pend, app_today


def build(con, kend, pend, app_today, emit, log=print) -> None:
    """Every table this module writes, from the inputs load_local() names (the daily refresh supplies the same names
    from the venues' APIs). emit(sql, name, key) takes each table; build() then reads it back as out_<name>.
    kend and pend are each venue's now, app_today the newest time in pm_meta."""
    con.create_function("rec_horizon", rec_horizon, ["DOUBLE"], "VARCHAR", null_handling="special")
    con.create_function("short_rules", lambda x: shorten(x, 299), ["VARCHAR"], "VARCHAR", null_handling="special")
    log("now: kalshi", kend, "polymarket", pend)
    con.execute("create temp table tq as select * from tq_src")
    for slug, (title, short) in TITLE.items():
        con.execute("update tq set title = ? where slug = ?", [title, slug])
        SHORT[slug] = short
    con.execute("create temp table qa (question_id varchar, q_anchor_ts timestamp, q_anchor_basis varchar)")
    con.executemany("insert into qa values (?, ?, ?)", [(k, v[0], v[1]) for k, v in QUESTION_ANCHOR.items()])
    # Where venues list the same contract (match 'same') with different scheduled closes, the earliest future one is
    # also known in advance: Kalshi often lists a far placeholder close that Polymarket's game-date close shows is
    # not when the answer comes. Only for one-of-many outcome markets: a "by date" ladder's markets each have their
    # own date. Manifold's closes are the creator's choice and are left out.
    con.execute(f"""insert into qa
        select slug, least(min(c) filter (where c > TIMESTAMP '{kend}'), any_value(q_anchor_ts)), 'matched_venue_close'
        from (select slug, kalshi_close_ts c from tq where match_kalshi = 'same'
              union all select slug, polymarket_close_ts from tq where match_polymarket = 'same') x
        left join (select question_id, q_anchor_ts from qa) a on a.question_id = x.slug
        where slug not in (select question_id from qa) group by slug having min(c) filter (where c > TIMESTAMP '{kend}') is not null""")

    # ---- every market of each tracked question on Kalshi and Polymarket (Manifold listed separately)
    con.execute(f"""create temp table qm as
        select q.slug question_id, 'kalshi' venue, m.market_id, m.outcome_label, m.question mq, m.category mcat,
               m.status, m.status = 'active' is_open, m.open_ts, m.scheduled_close_ts, m.volume_notional, m.volume_premium,
               m.open_interest_last open_interest, m.url, null::varchar settles_on, m.is_multi, r.rules_primary rules_m
        from tq q join mk_k m on m.event_id = q.kalshi_event_ticker
        left join rules_k r on r.market_id = m.market_id
        union all
        select q.slug, 'polymarket', m.market_id, m.outcome_label, m.question, m.category, m.status, m.status = 'open',
               m.open_ts, m.scheduled_close_ts, m.volume_notional, m.volume_premium, null, m.url,
               nullif(m.resolution_source, ''), m.is_multi, null::varchar
        from tq q join mk_p m on m.event_id = q.polymarket_event_id""")
    # ---- Polymarket midpoints and fills, last 45 days
    con.execute(f"""create temp table ph as
        select market_id, hour_ts obs_ts, midpoint, vwap, notional, premium, trades_known
        from ph_src where hour_ts >= TIMESTAMP '{pend}' - interval 45 day""")
    con.execute(f"""create temp table pdm as
        select market_id, (day + interval 1 day)::timestamp obs_ts, midpoint from pd_p
        where midpoint is not null and day >= (TIMESTAMP '{pend}' - interval 46 day)::date""")
    con.execute("""create temp table pmid as
        select market_id, obs_ts, midpoint from ph where midpoint is not null
        union all select d.market_id, d.obs_ts, d.midpoint from pdm d
        anti join (select distinct market_id, date_trunc('day', obs_ts) d from ph where midpoint is not null) h
          on h.market_id = d.market_id and h.d = date_trunc('day', d.obs_ts) - interval 1 day""")

    # price at a time t for a set of (key, venue, market_id, t)
    def price_at(src: str, dst: str) -> None:
        con.execute(f"""create or replace temp table kl as
            select s.k, s.market_id, s.at_ts, h.hour_ts last_h
            from (select * from {src} where venue = 'kalshi') s
            asof join (select market_id, hour_ts from kh where contracts > 0) h
              on h.market_id = s.market_id and h.hour_ts + interval 1 hour <= s.at_ts
            where h.hour_ts >= s.at_ts - interval 7 day""")
        con.execute("""create or replace temp table kv as
            select kl.k, kl.market_id, sum(h.premium) / nullif(sum(h.contracts), 0) p, kl.last_h + interval 1 hour p_ts
            from kl join kh h on h.market_id = kl.market_id and h.hour_ts between kl.last_h - interval 23 hour and kl.last_h
            group by all""")
        con.execute(f"""create or replace temp table pv as
            select s.k, s.market_id, m.midpoint p, m.obs_ts p_ts
            from (select * from {src} where venue = 'polymarket') s
            asof join pmid m on m.market_id = s.market_id and m.obs_ts <= s.at_ts
            where m.obs_ts > s.at_ts - interval 26 hour""")
        con.execute(f"""create or replace temp table pw as
            select s.k, s.market_id, sum(h.vwap * h.notional) / nullif(sum(h.notional) filter (where h.vwap is not null), 0) p,
                   max(h.obs_ts) + interval 1 hour p_ts
            from (select * from {src} where venue = 'polymarket') s
            join ph h on h.market_id = s.market_id and h.obs_ts + interval 1 hour <= s.at_ts and h.obs_ts >= s.at_ts - interval 24 hour
            where h.vwap is not null group by all""")
        con.execute(f"""create or replace temp table {dst} as
            select s.k, s.venue, s.market_id,
                   coalesce(kv.p, pv.p, pw.p) p, coalesce(kv.p_ts, pv.p_ts, pw.p_ts) p_ts,
                   case when kv.p is not null then 'vwap_24h' when pv.p is not null then 'midpoint'
                        when pw.p is not null then 'vwap_24h' end basis
            from {src} s left join kv using (k, market_id) left join pv using (k, market_id) left join pw using (k, market_id)""")

    con.execute(f"""create temp table at_now as
        select 'now' k, venue, market_id, case venue when 'kalshi' then TIMESTAMP '{kend}' else TIMESTAMP '{pend}' end at_ts
        from qm where is_open""")
    price_at("at_now", "pn")
    con.execute("""create temp table at_7 as select 'ago' k, pn.venue, pn.market_id, pn.p_ts - interval 7 day at_ts
                   from pn where pn.p is not null""")
    price_at("at_7", "p7")
    # premium in the 7 days before now: Kalshi tape; Polymarket only where every day's trades are known
    con.execute(f"""create temp table prem7 as
        select 'kalshi' venue, market_id, sum(premium) premium_7d from kh
        where hour_ts >= TIMESTAMP '{kend}' - interval 7 day group by all
        union all
        select 'polymarket', market_id, case when bool_and(coalesce(trades_known, false)) then sum(premium) end
        from ph where obs_ts >= TIMESTAMP '{pend}' - interval 7 day and (premium is not null or not trades_known) group by all""")
    con.execute("""create temp table cur as
        select qm.*, pn.p price_now, pn.p_ts price_ts, pn.basis price_basis,
               case when qm.open_ts <= p7.p_ts - interval 0 day then p7.p end price_7d_ago,
               case when qm.venue = 'kalshi' then coalesce(pr.premium_7d, 0) else pr.premium_7d end premium_7d
        from qm left join pn using (venue, market_id) left join p7 using (venue, market_id)
        left join prem7 pr using (venue, market_id)
        where qm.is_open""")
    # ---- labels, kinds, ranks
    con.execute("""create temp table kinds as
        select question_id, case when max(n) > 1 then 'multi' else 'binary' end kind
        from (select question_id, venue, count(*) n from cur where price_now is not null group by all) group by 1""")
    con.execute("""create temp table lab as
        select cur.*, k.kind,
               case when k.kind = 'binary' then null
                    when nullif(trim(cur.outcome_label), '') is null or lower(cur.outcome_label) in ('yes', 'no') then cur.mq
                    else cur.outcome_label end label0
        from cur join kinds k using (question_id)""")
    con.execute("""create temp table lab2 as
        select *, case when count(*) over (partition by question_id, venue, label0) > 1 then label0 || ' (' || market_id || ')'
                       else label0 end olabel,
               row_number() over (partition by question_id, venue order by round(price_now, 6) desc nulls last, market_id) outcome_rank
        from lab
        -- a yes/no question keeps one market per venue: the priced one (unpriced open siblings would share its null label)
        qualify kind = 'multi' or outcome_rank = 1""")
    con.execute(f"""create temp table rec0 as
        select l.*, q.category qcat, coalesce(least(l.scheduled_close_ts, qa.q_anchor_ts), l.scheduled_close_ts) anchor_ts,
               date_diff('second', l.price_ts, l.scheduled_close_ts) / 86400.0 days_to_close,
               date_diff('second', l.price_ts, coalesce(least(l.scheduled_close_ts, qa.q_anchor_ts), l.scheduled_close_ts)) / 86400.0 days_to_anchor,
               case when l.venue = 'kalshi' then coalesce(l.volume_premium, 0) < 1000
                    else coalesce(l.volume_premium, m.premium_onchain_to_cutoff, 0) < 1000 end is_thin
        from lab2 l join tq q on q.slug = l.question_id left join qa on qa.question_id = l.question_id and (qa.q_anchor_basis <> 'matched_venue_close' or l.is_multi)
        left join mk_p m on l.venue = 'polymarket' and m.market_id = l.market_id""")
    con.execute(f"""create temp table rec as
        select r.*, rec_horizon(r.days_to_anchor) rh0, least(floor(r.price_now * 10) / 10, 0.9) bin
        from rec0 r""")
    # ---- the cross-venue outcome key: a pair in pm_matches whose contract is the same (rules read, Kalshi Yes paying
    # when Polymarket's outcome pays) shares the Kalshi ticker as its key; anything else keeps a key of its own
    con.execute(f"""create temp table okmap as
        select venue, market_id, outcome_key from (
            select 'kalshi' venue, kalshi_market_id market_id, lower(kalshi_market_id) outcome_key from matches
            where same_contract and kalshi_side = 'yes'
            union all
            select 'polymarket', polymarket_market_id, lower(kalshi_market_id) from matches
            where same_contract and kalshi_side = 'yes'
            -- pairs pm_matches missed, checked by hand with a reason each (outcome_pairs.txt)
            union all select 'kalshi', kalshi_market_id, lower(kalshi_market_id) from read_csv('{PAIRS}', all_varchar = true, header = true)
            union all select 'polymarket', polymarket_market_id, lower(kalshi_market_id) from read_csv('{PAIRS}', all_varchar = true, header = true))
        qualify row_number() over (partition by venue, market_id order by outcome_key) = 1""")
    # Where pm_matches has no pair, pm_tracked_questions still says whether a venue's contract is the same as the
    # question's ('same', rules read by the open builder). Two cases join on that: a yes/no question (one market per
    # venue), and fed-cuts-2026, whose outcomes are the same counts written two ways ("Exactly 0 cuts", "0 (0 bps)").
    # Ladders with different deadlines or thresholds, and outcomes named differently (models against companies), stay
    # apart.
    con.execute("""create temp table okq as
        select l.venue, l.market_id,
               case when l.kind = 'binary' then 'q:' || l.question_id
                    when l.question_id = 'fed-cuts-2026' then 'q:fed-cuts-2026:' || coalesce(
                         nullif(regexp_extract(l.outcome_label, '^Exactly (\\d+) cuts?$', 1), ''),
                         nullif(regexp_extract(l.outcome_label, '^(\\d+) \\(', 1), '')) end outcome_key
        from lab2 l join tq q on q.slug = l.question_id
        where (l.venue = 'kalshi' and q.match_kalshi = 'same' and q.match_polymarket = 'same')
           or (l.venue = 'polymarket' and q.match_polymarket = 'same' and q.match_kalshi = 'same')""")
    con.execute("delete from okq where outcome_key is null or outcome_key = 'q:fed-cuts-2026:'")
    con.execute("""create temp table okall as
        select venue, market_id, outcome_key from okmap
        union all select venue, market_id, outcome_key from okq anti join okmap using (venue, market_id)""")
    con.execute("""create temp table rec3 as
        select r.*, coalesce(o.outcome_key, r.venue || ':' || lower(r.market_id)) outcome_key
        from rec r left join okall o using (venue, market_id)""")
    # ---- the board: the four highest-priced outcomes per question and venue, priced now
    con.execute("""create temp table qprem as
        select question_id, sum(coalesce(premium_7d, 0)) qp from rec3 group by 1""")
    con.execute("""create temp table lead as
        select question_id, arg_max(venue, coalesce(vp, -1) * 10 + case venue when 'kalshi' then 1 else 0 end) lead_venue
        from (select question_id, venue, sum(premium_7d) vp from rec3 where price_now is not null group by all) group by 1""")
    con.execute(f"""create temp table closed_q as
        select q.slug from tq q join mk_k m on m.event_id = q.kalshi_event_ticker
        group by q.slug, q.kalshi_close_ts
        having q.kalshi_close_ts <= TIMESTAMP '{kend}' or bool_and(m.status in ('finalized', 'determined', 'settled'))
        union
        select q.slug from tq q join mk_p m on m.event_id = q.polymarket_event_id
        group by q.slug, q.polymarket_close_ts
        having q.polymarket_close_ts <= TIMESTAMP '{pend}' or bool_and(m.status = 'resolved')""")
    log("off the board, a listing closed or settled:", con.execute("select list(slug order by slug) from closed_q").fetchone()[0])
    con.execute(f"""create temp table board as
        select r.question_id, q.title, r.qcat category, r.olabel outcome_label, r.outcome_rank, r.venue, r.market_id, r.url,
               r.venue = l.lead_venue is_lead, r.price_now, r.price_basis, r.price_ts, r.price_7d_ago,
               r.price_now - r.price_7d_ago move_7d, r.premium_7d, r.open_interest, r.scheduled_close_ts, r.days_to_close,
               r.anchor_ts, r.days_to_anchor, r.is_thin, r.rh0 record_horizon_at, r.bin record_bin_at, qp.qp, r.outcome_key
        from rec3 r join tq q on q.slug = r.question_id join lead l using (question_id) join qprem qp using (question_id)
        -- open questions only: not settled (status), not past the venue's listed close at the venue's own now, and
        -- the answer not due by the app's today (an FOMC statement or a hand-set decision time already passed)
        where r.price_now is not null and r.outcome_rank <= 4
          and r.scheduled_close_ts > case r.venue when 'kalshi' then TIMESTAMP '{kend}' else TIMESTAMP '{pend}' end
          and r.anchor_ts > TIMESTAMP '{app_today}'
          -- a whole question leaves the board when any venue's listing of it is past its listed close or settled (its
          -- answer is known or due), even where another venue still lists it as open with a placeholder close
          and r.question_id not in (select slug from closed_q)""")
    con.create_function("section_of", lambda c: SECTION.get(c, "world"), ["VARCHAR"], "VARCHAR")
    emit("""select question_id, section_of(category) board_section,
                         dense_rank() over (partition by section_of(category) order by round(qp, 2) desc, question_id)::bigint section_rank,
                         title, outcome_label, outcome_rank::bigint outcome_rank, venue, market_id, url, category, is_lead,
                         price_now, price_basis, price_ts::timestamptz price_ts, price_7d_ago, move_7d, premium_7d,
                         open_interest, scheduled_close_ts::timestamptz scheduled_close_ts, days_to_close,
                         anchor_ts::timestamptz anchor_ts, days_to_anchor, is_thin,
                         -- where the track record is looked up (model/records.malloy attaches it): the standard
                         -- horizon nearest the distance to the answer, and the price's 10-cent bin
                         record_horizon_at, record_bin_at, outcome_key,
                         price_7d_ago is null is_new, false is_sample
                  from board order by board_section, section_rank, outcome_rank, venue""",
          "pm_app_board", ["question_id", "venue", "outcome_label"])

    # ---- movers: markets a reader would recognise. Kalshi: $100,000 or more premium in the 7 days (tape). Polymarket:
    # Gamma's own week volume over 250,000 (contracts, Gamma's unit) for open markets, fetched once by gamma_week.py.
    # Mentions markets, combos and crypto strikes listed for under a day are left out; each question (event) shows
    # once, by its largest move.
    con.execute("create temp table gw as select market_id, volume1wk from gamma_week where volume1wk >= 250000")
    con.execute(f"""create temp table mv0 as
        select 'kalshi' venue, m.market_id, m.event_id, k.premium_7d, k.notional_7d, m.question, m.outcome_label, m.category,
               m.url, m.open_ts, e.title event_title
        from (select market_id, sum(premium) premium_7d, sum(contracts) notional_7d from kh
              where hour_ts >= TIMESTAMP '{kend}' - interval 7 day group by 1) k
        join mk_k m using (market_id) left join ev_k e using (event_id)
        where m.status = 'active' and k.premium_7d >= 100000 and coalesce(m.venue_category, '') <> 'Mentions'
          and m.category <> 'combos'
          and not (m.category = 'crypto' and m.scheduled_close_ts - m.open_ts < interval 1 day)
        union all
        select 'polymarket', m.market_id, m.event_id, pr.premium_7d, g.volume1wk, m.question, m.outcome_label, m.category,
               m.url, m.open_ts, e.title
        from gw g join mk_p m on m.market_id = g.market_id
        left join ev_p e on e.event_id = m.event_id
        left join (select market_id, premium_7d from prem7 where venue = 'polymarket') pr on pr.market_id = m.market_id
        where m.status = 'open' and not list_contains(coalesce(m.venue_tags, []), 'mentions') and m.category <> 'combos'
          and not (m.category = 'crypto' and m.scheduled_close_ts - m.open_ts < interval 1 day)""")
    con.execute(f"""create temp table at_mv as select 'now' k, venue, market_id,
        case venue when 'kalshi' then TIMESTAMP '{kend}' else TIMESTAMP '{pend}' end at_ts from mv0""")
    price_at("at_mv", "mvn")
    con.execute("create temp table at_mv7 as select 'ago' k, venue, market_id, p_ts - interval 7 day at_ts from mvn where p is not null")
    price_at("at_mv7", "mv7")
    con.create_function("clean_title", clean_title, ["VARCHAR"], "VARCHAR", null_handling="special")
    con.execute("""create temp table movers as
        select mv0.*, mvn.p price_now, mv7.p price_7d_ago, mvn.p - mv7.p move_7d
        from mv0 join mvn using (venue, market_id) join mv7 using (venue, market_id)
        where mvn.p is not null and mv7.p is not null and mv0.open_ts <= mv7.p_ts
        qualify row_number() over (partition by venue, event_id order by round(abs(mvn.p - mv7.p), 6) desc, round(notional_7d, 2) desc, market_id) = 1""")
    emit("""select row_number() over (order by round(abs(move_7d), 6) desc, round(notional_7d, 2) desc, market_id)::bigint rank, m.venue,
                         m.market_id, (select any_value(question_id) from qm where qm.venue = m.venue and qm.market_id = m.market_id) question_id,
                         clean_title(coalesce(m.event_title, m.question)) title,
                         case when lower(m.outcome_label) in ('yes', 'no') or m.outcome_label = m.question then null
                              else m.outcome_label end outcome_label,
                         m.category, m.price_now, m.price_7d_ago, m.move_7d, m.premium_7d, m.url,
                         m.notional_7d, case m.venue when 'kalshi' then 'tape contracts' else 'Gamma volume1wk' end notional_7d_source,
                         false is_sample
                  from movers m qualify rank <= 20 order by rank""", "pm_app_movers", ["rank"])
    log("movers by venue", con.execute("select venue, count(*) from out_pm_app_movers group by 1").fetchall())

    # ---- sparkline: the last 30 days, daily, for every board and mover market
    con.execute("""create temp table sp_m as select distinct venue, market_id from out_pm_app_board
                    union select venue, market_id from out_pm_app_movers""")
    con.execute(f"""create temp table spark as
        select 'kalshi' venue, d.market_id, d."day" "day", d.vwap price
        from pd_k d semi join (select market_id from sp_m where venue = 'kalshi') s using (market_id)
        where d."day" > (TIMESTAMP '{kend}' - interval 30 day)::date and d.vwap is not null
        union all
        select 'polymarket', d.market_id, d."day", coalesce(d.midpoint, d.vwap)
        from pd_p d semi join (select market_id from sp_m where venue = 'polymarket') s using (market_id)
        where d."day" > (TIMESTAMP '{pend}' - interval 30 day)::date and coalesce(d.midpoint, d.vwap) is not null""")
    emit("select venue, market_id, \"day\", price, false is_sample from spark order by all", "pm_app_spark",
          ["venue", "market_id", "day"])

    # ---- the question page
    con.execute(f"""create temp table qpath0 as
        select l.question_id, l.venue, l.olabel outcome_label, d."day" "day", d.vwap price, d.premium,
               coalesce(o.outcome_key, l.venue || ':' || lower(l.market_id)) outcome_key
        from lab2 l left join okall o using (venue, market_id) join pd_k d on l.venue = 'kalshi' and d.market_id = l.market_id
        where l.outcome_rank <= 4 and d.vwap is not null
        union all
        select l.question_id, l.venue, l.olabel, d."day", coalesce(d.midpoint, d.vwap),
               case when d.trades_known then d.premium end, coalesce(o.outcome_key, l.venue || ':' || lower(l.market_id))
        from lab2 l left join okall o using (venue, market_id) join pd_p d on l.venue = 'polymarket' and d.market_id = l.market_id
        where l.outcome_rank <= 4 and coalesce(d.midpoint, d.vwap) is not null""")
    emit("select question_id, venue, outcome_label, \"day\", price, premium, outcome_key, false is_sample from qpath0 order by all", "pm_app_q_path",
          ["question_id", "venue", "outcome_label", "day"])
    rows = con.execute("select slug, rules_note, kalshi_rules, polymarket_rules from tq").fetchall()
    con.execute("create temp table qtext (slug varchar, short_title varchar, blurb varchar)")
    con.executemany("insert into qtext values (?, ?, ?)",
                    # the whole note: the page shows its first sentence under the title and the rest, how the venues
                    # differ, once under "What each venue settles on"; with no note, the first sentence of a venue's rules
                    [(s, SHORT.get(s), shorten(rn, 299) if rn else shorten(first_sentence(kr or pr), 240))
                     for s, rn, kr, pr in rows])
    emit("""
        select q.slug question_id, q.title, x.short_title, q.category, section_of(q.category) board_section,
               coalesce(k.kind, 'binary') kind, x.blurb,
               coalesce(b.scheduled_close_ts, least(q.kalshi_close_ts, q.polymarket_close_ts)::timestamptz) scheduled_close_ts,
               ((q.kalshi_event_ticker is not null)::int + (q.polymarket_event_id is not null)::int
                 + (q.manifold_market_id is not null)::int)::bigint n_venues,
               (select min("day") from qpath0 p where p.question_id = q.slug) first_day,
               q.gdelt_query news_terms, q.wikipedia_articles[1] wiki_article, false is_sample
        from tq q join qtext x using (slug) left join kinds k on k.question_id = q.slug
        left join (select question_id, any_value(scheduled_close_ts) scheduled_close_ts from out_pm_app_board
                   where is_lead and outcome_rank = 1 group by 1) b on b.question_id = q.slug
        order by question_id""", "pm_app_questions", ["question_id"])

    rules = con.execute("select slug, kalshi_rules, polymarket_rules, manifold_rules, match_kalshi, match_polymarket, "
                        "match_manifold, rules_note from tq").fetchall()
    con.execute("create temp table qrules (question_id varchar, venue varchar, rules varchar, same_contract boolean, match_note varchar)")
    ins = []
    for s, kr, pr, mr, mk, mp, mm, note in rules:
        for v, r, m in (("kalshi", kr, mk), ("polymarket", pr, mp), ("manifold", mr, mm)):
            if m is None:
                continue
            ins.append((s, v, shorten(r, 299), m == "same", None if m == "same" else shorten(note, 299)))
    con.executemany("insert into qrules values (?, ?, ?, ?, ?)", ins)
    # a venue whose own rules contradict the question (a month, threshold or date) is shown but not counted as the
    # same contract (venue_terms.txt, from a read of every question's rules on all three venues)
    con.execute(f"""create temp table qrules2 as
        select r.question_id, r.venue, r.rules, coalesce(vt.same_terms, true) same_terms,
               r.same_contract and coalesce(vt.same_terms, true) same_contract,
               case when vt.same_terms = false then vt.note else r.match_note end match_note, vt.note terms_note
        from qrules r left join (select question_id, venue, same_terms::boolean same_terms, note
                                 from read_csv('{TERMS}', all_varchar = true, header = true)) vt using (question_id, venue)""")
    emit("""
        select r.question_id, r.venue, r.market_id, r.olabel outcome_label, r.outcome_rank::bigint outcome_rank,
               r.qcat category, r.price_now, r.price_7d_ago, r.price_basis, r.scheduled_close_ts::timestamptz scheduled_close_ts,
               r.days_to_close, r.anchor_ts::timestamptz anchor_ts, r.days_to_anchor,
               coalesce(short_rules(r.rules_m), x.rules) rules, r.settles_on, x.same_contract, x.match_note, r.volume_notional,
               r.volume_premium, r.open_interest, r.url, r.is_thin, r.rh0 record_horizon_at,
               case when r.price_now is not null then r.bin end record_bin_at, r.outcome_key, x.same_terms, x.terms_note,
               false is_sample
        from rec3 r left join qrules2 x using (question_id, venue)
        where r.outcome_rank <= 12
        union all by name
        -- Manifold: listed as a source; its open markets have no price in the open builder's tables, and its money
        -- is play money (mana), so volume stays null here
        select q.slug question_id, 'manifold' venue, q.manifold_market_id market_id,
               null outcome_label, 1::bigint outcome_rank, q.category, null::double price_now, null::double price_7d_ago, null price_basis,
               q.manifold_close_ts::timestamptz scheduled_close_ts, null::double days_to_close, null::timestamptz anchor_ts,
               null::double days_to_anchor, x.rules, null settles_on,
               x.same_contract, x.match_note, null::double volume_notional, null::double volume_premium,
               null::double open_interest, q.manifold_url url, null::boolean is_thin, null::varchar record_horizon_at,
               null::double record_bin_at, 'manifold:' || lower(q.manifold_market_id) outcome_key, x.same_terms, x.terms_note,
               false is_sample
        from tq q join qrules2 x on x.question_id = q.slug and x.venue = 'manifold'
        order by question_id, outcome_rank, venue""", "pm_app_q_markets", ["question_id", "venue", "outcome_label"])

    # ---- news marks: GDELT articles and the first Wikipedia article's daily views, from the question's first day
    emit(f"""
        with days as (
          select q.question_id, q.wiki_article, unnest(generate_series(q.first_day, (TIMESTAMP '{pend}')::date - 1, interval 1 day))::date "day"
          from out_pm_app_questions q where q.first_day is not null),
        nw as (select slug question_id, day_utc "day", sum(articles)::bigint a from news_src group by all),
        pv as (select slug question_id, article, day_utc "day", sum(views)::bigint v from pv_src group by all)
        select d.question_id, d."day", nw.a news_articles, pv.v page_views, false is_sample
        from days d left join nw using (question_id, "day")
        left join pv on pv.question_id = d.question_id and pv."day" = d."day" and replace(pv.article, ' ', '_') = replace(d.wiki_article, ' ', '_')
        where nw.a is not null or pv.v is not null
        order by 1, 2""", "pm_app_q_news", ["question_id", "day"])


def main() -> None:
    con = duck()
    kend, pend, app_today = load_local(con)

    def emit(sql: str, name: str, key: list[str]) -> None:
        write(con, sql, name, key)
        con.execute(f"create or replace temp table out_{name} as select * from '{TABLES / f'{name}.parquet'}'")

    build(con, kend, pend, app_today, emit, log=lambda *a: print(*a, flush=True))


if __name__ == "__main__":
    main()
