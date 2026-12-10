"""pm_app_facts: one row per number a page states that lives in no other page table.

  facts.py   -> pm_app_facts (fact_key, value, n, note, is_sample)

- led_news_*: prices that moved before scheduled news. The score-business builder's pm_app_led_news keeps only
  events over 30 points (none), so the counts behind "none" are recomputed here with its method, unchanged
  (pipeline/score/business/led_news.py): FOMC statements and CPI releases, Kalshi KXFEDDECISION, KXFED and four CPI
  series and Polymarket's Fed and US CPI events, the price 24 hours before and just before, signed toward the result.
- poly_share_after_answer: Polymarket premium traded after the answer was known, over all premium, on-chain to
  4 Oct 2026 (pm_category_day_polymarket).
- listed_close_h7_markets: markets with an above-floor h7 in a venue's own horizon table but none once horizons
  count back from the anchor (pm_horizon_scored).
- same_contract_settled_differently: pm_matches pairs whose rules were read as the same contract, both settled,
  that paid differently.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck, t, write  # noqa: E402

HS = TABLES / "pm_horizon_scored.parquet"


def led_news(c) -> tuple[int, int, float, float]:
    c.execute(f"""create temp table ann as
        select 'fomc' as kind, statement_ts as announce_ts from {t('pm_fomc')} where status = 'decided' and statement_ts is not null
        union select distinct 'cpi', release_ts from {t('pm_bls_releases')} where series like '%cpi%' and release_ts is not null""")
    c.execute(f"""create temp table ev as
        with k as (select 'kalshi' venue, event_id, scheduled_close_ts,
                          case when series_id in ('KXFEDDECISION', 'KXFED') then 'fomc' else 'cpi' end kind
                   from {t('pm_events_kalshi')} where series_id in ('KXFEDDECISION', 'KXFED', 'KXCPI', 'KXCPIYOY', 'KXCPICORE', 'KXCPICOREYOY')),
        p as (select 'polymarket' venue, event_id, scheduled_close_ts, case when category = 'fed' then 'fomc' else 'cpi' end kind
              from {t('pm_events_polymarket')}
              where (category = 'fed' and regexp_matches(title, '(?i)^(fed decision|fed interest rates)'))
                 or (category = 'economy' and regexp_matches(title, '(?i)(inflation us|^core cpi|us cpi|^cpi)'))),
        e as (select * from k union all select * from p)
        select e.*, a.announce_ts from e join ann a on a.kind = e.kind
          and e.scheduled_close_ts between a.announce_ts - interval 1 day and a.announce_ts + interval 2 day
        qualify count(*) over (partition by e.venue, e.event_id) = 1""")
    c.execute(f"""create temp table mk as
        select 'kalshi' venue, m.market_id, m.event_id, m.settled_value from {t('pm_markets_kalshi')} m
        join ev on ev.venue = 'kalshi' and ev.event_id = m.event_id where m.settled_value in (0, 1)
        union all
        select 'polymarket', m.market_id, m.event_id, m.settled_value from {t('pm_markets_polymarket')} m
        join ev on ev.venue = 'polymarket' and ev.event_id = m.event_id where m.settled_value in (0, 1)""")
    c.execute(f"""create temp table hp as
        select 'kalshi' venue, market_id, hour_ts + interval 1 hour as obs_ts, price from {t('pm_price_hourly_kalshi')}
        where market_id in (select market_id from mk where venue = 'kalshi') and price is not null
        union all select 'polymarket', market_id, hour_ts, midpoint from {t('pm_price_hourly_polymarket')}
        where market_id in (select market_id from mk where venue = 'polymarket') and midpoint is not null
        union all select 'polymarket_fill', market_id, hour_ts + interval 1 hour, close from {t('pm_price_hourly_polymarket')}
        where market_id in (select market_id from mk where venue = 'polymarket') and close is not null""")

    def at(when):
        return f"""(select arg_max(h.price, h.obs_ts) from hp h where h.market_id = mk.market_id
                     and h.venue in (mk.venue, mk.venue || '_fill') and h.obs_ts <= {when} and h.obs_ts > {when} - interval 6 hour
                     and (h.venue = mk.venue or not exists (select 1 from hp h2 where h2.market_id = mk.market_id and h2.venue = mk.venue
                          and h2.obs_ts < {when} and h2.obs_ts > {when} - interval 6 hour)))"""
    c.execute(f"""create temp table mv as select mk.*, {at('ev.announce_ts - interval 1 second')} p_before,
                         {at('ev.announce_ts - interval 24 hour')} p_24 from mk join ev using (venue, event_id)""")
    c.execute("""create temp table lx as
        select venue, event_id, kind, announce_ts, max((p_before - p_24) * 100 * case when settled_value = 1 then 1 else -1 end) m,
               arg_max(market_id, (p_before - p_24) * 100 * case when settled_value = 1 then 1 else -1 end) top_market
        from mv join ev using (venue, event_id) where p_before is not null and p_24 is not null group by all""")
    return c.execute("select count(*), count(*) filter (where m > 30), max(m), median(m) from lx").fetchone()


def main() -> None:
    c = duck()
    n_checked, n_over, mx, med = led_news(c)
    share, n_after = c.execute(f"""select sum(premium_after99) / sum(premium),
        (select count(*) from {t('pm_markets_polymarket')} where answer_ts is not null) from {t('pm_category_day_polymarket')}""").fetchone()
    lc, lc_all = c.execute(f"""
        with v as (
          select 'kalshi' venue, market_id from {t('pm_horizon_kalshi')} where horizon = 'h7' and price is not null and not coalesce(is_thin, true)
          union all select 'polymarket', market_id from {t('pm_horizon_polymarket')} where horizon = 'h7' and price is not null and not coalesce(is_thin, true)
          union all select 'manifold', market_id from {t('pm_horizon_manifold')} where horizon = 'h7' and price is not null and not coalesce(is_thin, true)),
        vs as (select v.* from v join (select venue, market_id, bool_or(outcome_ok) ok from '{HS}' group by all) m using (venue, market_id) where m.ok),
        a as (select venue, market_id from '{HS}' where horizon = 'h7' and is_scored and not is_thin)
        select (select count(*) from (select * from vs except select * from a)), (select count(*) from vs)""").fetchone()
    diff, both = c.execute(f"""select count(*) filter (where abs(kalshi_settled_on_poly_side - polymarket_settled_value) > 1e-9), count(*)
        from {t('pm_matches')} where same_contract and kalshi_settled_on_poly_side is not null and polymarket_settled_value is not null""").fetchone()
    # the breakdown behind 174: events per venue and kind, and the distinct statements and releases they cover
    brk = {f"led_news_n_{v}_{k}": (n, a) for v, k, n, a in c.execute(
        "select venue, kind, count(*), count(distinct announce_ts) from lx group by all order by all").fetchall()}
    n_ann = dict(c.execute("select kind, count(distinct announce_ts) from lx group by 1").fetchall())
    top = c.execute(f"""select lx.venue, lx.kind, lx.announce_ts, lx.top_market, round(lx.m, 1),
            coalesce(k.question, p.question), coalesce(e.title, ep.title)
        from lx left join {t('pm_markets_kalshi')} k on lx.venue = 'kalshi' and k.market_id = lx.top_market
        left join {t('pm_events_kalshi')} e on lx.venue = 'kalshi' and e.event_id = lx.event_id
        left join {t('pm_markets_polymarket')} p on lx.venue = 'polymarket' and p.market_id = lx.top_market
        left join {t('pm_events_polymarket')} ep on lx.venue = 'polymarket' and ep.event_id = lx.event_id
        order by lx.m desc limit 1""").fetchone()
    # the funnel from markets listed to markets scored at h7, per venue
    funnel = c.execute(f"""
        with h as (select venue, count(*) filter (where is_scored and not is_thin) scored, count(*) filter (where is_scored and is_thin) thin,
                          count(*) filter (where is_thin and price_raw is not null and drop_reason is null) thin_any
                   from '{HS}' where horizon = 'h7' group by 1)
        select 'kalshi', count(*), count(*) filter (where n_trades > 0), count(*) filter (where volume_premium >= 1000),
               (select scored from h where venue = 'kalshi'), (select thin from h where venue = 'kalshi'), (select thin_any from h where venue = 'kalshi')
        from {t('pm_markets_kalshi')}
        union all
        select 'polymarket', count(*), count(*) filter (where coalesce(fills_onchain, 0) > 0 or coalesce(volume_notional, 0) > 0),
               count(*) filter (where coalesce(volume_premium, premium_onchain_to_cutoff) >= 1000),
               (select scored from h where venue = 'polymarket'), (select thin from h where venue = 'polymarket'), (select thin_any from h where venue = 'polymarket')
        from {t('pm_markets_polymarket')}
        union all
        select 'manifold', count(*), count(*) filter (where coalesce(unique_traders_contract, 0) > 0),
               count(*) filter (where volume_premium >= 1000),
               (select scored from h where venue = 'manifold'), (select thin from h where venue = 'manifold'), (select thin_any from h where venue = 'manifold')
        from {t('pm_markets_manifold')}""").fetchall()
    # the CPI and payroll brackets: the bracket priced highest the day before against last month's number
    mac = c.execute(f"""
        with m as (select * from '{TABLES / 'pm_app_macro.parquet'}'),
        r as (select series, reference_month, arg_max(has_print, price_1d) top_hit, bool_or(has_print and has_prev_print) naive_hit,
                     any_value(prev_print) prev_print
              from m where first_print is not null group by all)
        select series, count(*), count(*) filter (where top_hit), count(*) filter (where prev_print is not null),
               count(*) filter (where prev_print is not null and top_hit), count(*) filter (where naive_hit)
        from r group by 1 order by 1""").fetchall()
    rows = [
        ("led_news_n_checked", float(n_checked), n_checked, "FOMC statements and CPI releases priced both 24 hours before and just before (Kalshi and Polymarket events)"),
        ("led_news_n_over_30", float(n_over), n_checked, "of those, events whose price moved more than 30 points toward the result in the 24 hours before"),
        ("led_news_max_move_pts", round(mx, 1), n_checked, "the largest move toward the result, in points"),
        ("led_news_median_move_pts", round(med, 1), n_checked, "the median of each event's largest move toward the result, in points"),
        ("poly_share_after_answer", share, n_after, "share of Polymarket premium traded after the answer was known, on-chain to 4 Oct 2026; n is markets with an answer time"),
        ("listed_close_h7_markets", float(lc), lc_all, "markets with an above-floor h7 in a venue's own table that have none once horizons count back from the decision time; n is all such venue-table markets"),
        ("same_contract_settled_differently", float(diff), both, "matched pairs read as the same contract that paid differently; n is such pairs both venues settled"),
        ("led_news_n_fomc_statements", float(n_ann.get("fomc", 0)), n_checked, "distinct FOMC statements among the events checked (each venue's market on a meeting counts once per venue)"),
        ("led_news_n_cpi_releases", float(n_ann.get("cpi", 0)), n_checked, "distinct CPI release times among the events checked (several CPI series per release, on two venues)"),
    ]
    for key, (n, a) in brk.items():
        rows.append((key, float(n), n_checked, f"events checked on this venue and kind, covering {a} distinct announcement times"))
    rows.append(("led_news_max_move_detail", top[4], n_checked,
                 f"the {top[4]}-point move: {top[0]}, {top[6]} ({top[5]}), {top[1]} announcement at {top[2]:%Y-%m-%d %H:%M} UTC"))
    for v, listed, traded, paid, scored, thin, thin_any in funnel:
        rows += [(f"funnel_{v}_listed", float(listed), listed, "markets the venue has listed (Kalshi without combos)"),
                 (f"funnel_{v}_traded", float(traded), listed, "of those, ever traded"),
                 (f"funnel_{v}_paid_1k", float(paid), listed, "of those, $1,000 or more paid in the market's life" + (" (mana for Manifold)" if v == "manifold" else "")),
                 (f"funnel_{v}_scored_h7", float(scored), listed, "settled markets with a price 7 days before the answer, above the floor"),
                 (f"funnel_{v}_thin_h7", float(thin), thin_any, "settled markets with a price 7 days before the answer, below the floor; n counts open and voided ones too")]
    # why the three thin counts sit near 40,000: no cap or sample; three different floors happen to land close.
    # The reasons per venue (a row can carry two).
    for v, reason, n, tot in c.execute(f"""
        select venue, r, count(*), any_value(tot) from (
            select venue, unnest(string_split(thin_reason, ',')) r, count(*) over (partition by venue) tot
            from '{HS}' where horizon = 'h7' and is_scored and is_thin) group by all order by all""").fetchall():
        rows.append((f"thin_h7_{v}_{reason}", float(n), tot, f"thin markets at h7 on {v} for this reason ({reason.replace('_', ' ')}); n is all thin markets at h7 on {v}"))
    for series, n_all, top_all, n_prev, top_prev, naive in mac:
        rows += [(f"macro_{series}_top_bracket_hits", float(top_all), n_all, "releases whose highest-priced bracket the day before held the first print"),
                 (f"macro_{series}_naive_hits", float(naive), n_prev, "releases where last month's number fell in the bracket that held the first print (same as last month)"),
                 (f"macro_{series}_top_bracket_hits_same_releases", float(top_prev), n_prev, "the market's hits on the releases where last month's number is known")]
    c.execute("create temp table f (fact_key varchar, value double, n bigint, note varchar)")
    c.executemany("insert into f values (?, ?, ?, ?)", rows)
    write(c, "select *, false is_sample from f order by fact_key", "pm_app_facts", ["fact_key"])
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
