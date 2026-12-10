"""pm_app_led_news: markets whose price moved more than 30 points toward the result in the 24 hours before the
answer became public, with "public" taken from an outside, scheduled time, never from the price:
- FOMC decisions: the statement time in pm_fomc (Kalshi KXFEDDECISION and KXFED events, Polymarket Fed decision
  events), each event tied to the meeting whose statement falls within a day before or two after its close.
- CPI releases: the BLS release time in pm_bls_releases (08:30 ET) (Kalshi KXCPI, KXCPIYOY, KXCPICORE,
  KXCPICOREYOY; Polymarket US CPI and inflation events), tied the same way.
Other kinds were tried and left out: payroll release times are null in pm_bls_releases; GDELT answered for only 4
tracked questions and Wikipedia pageviews are daily, too coarse for a 24-hour window; Nobel and awards times are
not in any table and were not confirmed (the Nobel page refused the fetch; Wikipedia gives the date, not the hour).

Price before: Kalshi, the last trade in the last whole hour ending at or before the time; Polymarket, the CLOB
midpoint snapshot taken before the time, else the last fill. Each within 6 hours of its moment. Move: (price before
the announcement - price 24 hours earlier) x 100, signed toward the result (settled 1 counts up, settled 0 down).
One row per venue event: the market with the largest move toward the result. Premium: paid in the 24 hours.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, t, write

if __name__ == "__main__":
    c = connect()
    c.execute(f"""
    create or replace temp table ann as
    select 'fomc' as kind, statement_ts as announce_ts from {t('pm_fomc')} where status = 'decided' and statement_ts is not null
    union
    select distinct 'cpi', release_ts from {t('pm_bls_releases')} where series like '%cpi%' and release_ts is not null""")
    c.execute(f"""
    create or replace temp table ev as
    with k as (select 'kalshi' venue, event_id, title, scheduled_close_ts,
                      case when series_id in ('KXFEDDECISION', 'KXFED') then 'fomc' else 'cpi' end kind
               from {t('pm_events_kalshi')} where series_id in ('KXFEDDECISION', 'KXFED', 'KXCPI', 'KXCPIYOY', 'KXCPICORE', 'KXCPICOREYOY')),
    p as (select 'polymarket' venue, event_id, title, scheduled_close_ts,
                 case when category = 'fed' then 'fomc' else 'cpi' end kind
          from {t('pm_events_polymarket')}
          where (category = 'fed' and regexp_matches(title, '(?i)^(fed decision|fed interest rates)'))
             or (category = 'economy' and regexp_matches(title, '(?i)(inflation us|^core cpi|us cpi|^cpi)'))),
    e as (select * from k union all select * from p)
    select e.*, a.announce_ts from e join ann a on a.kind = e.kind
      and e.scheduled_close_ts between a.announce_ts - interval 1 day and a.announce_ts + interval 2 day
    qualify count(*) over (partition by e.venue, e.event_id) = 1""")
    c.sql("select venue, kind, count(*) n_events from ev group by all order by 1, 2").show()
    c.execute(f"""
    create or replace temp table mk as
    select 'kalshi' venue, m.market_id, m.event_id, m.question, m.outcome_label, m.category, m.settled_value
    from {t('pm_markets_kalshi')} m join ev on ev.venue = 'kalshi' and ev.event_id = m.event_id
    where m.settled_value in (0, 1)
    union all
    select 'polymarket', m.market_id, m.event_id, m.question, m.outcome_label, m.category, m.settled_value
    from {t('pm_markets_polymarket')} m join ev on ev.venue = 'polymarket' and ev.event_id = m.event_id
    where m.settled_value in (0, 1)""")
    c.execute(f"""
    create or replace temp table hp as
    select 'kalshi' venue, market_id, hour_ts + interval 1 hour as obs_ts, price, premium
    from {t('pm_price_hourly_kalshi')} where market_id in (select market_id from mk where venue = 'kalshi') and price is not null
    union all
    select 'polymarket', market_id, hour_ts, midpoint, null from {t('pm_price_hourly_polymarket')}
    where market_id in (select market_id from mk where venue = 'polymarket') and midpoint is not null
    union all
    select 'polymarket_fill', market_id, hour_ts + interval 1 hour, close, premium from {t('pm_price_hourly_polymarket')}
    where market_id in (select market_id from mk where venue = 'polymarket') and close is not null""")

    def at(when):
        return f"""(select arg_max(h.price, h.obs_ts) from hp h where h.market_id = mk.market_id
                     and h.venue in (mk.venue, mk.venue || '_fill') and h.obs_ts <= {when} and h.obs_ts > {when} - interval 6 hour
                     and (h.venue = mk.venue or not exists (select 1 from hp h2 where h2.market_id = mk.market_id and h2.venue = mk.venue
                          and h2.obs_ts < {when} and h2.obs_ts > {when} - interval 6 hour)))"""

    c.execute(f"""
    create or replace temp table mv as
    select mk.*, ev.announce_ts, ev.title as event_title,
           {at('ev.announce_ts - interval 1 second')} as p_before,
           {at('ev.announce_ts - interval 24 hour')} as p_24,
           (select sum(h.premium) from hp h where h.market_id = mk.market_id and h.venue in ('kalshi', 'polymarket_fill')
              and h.obs_ts <= ev.announce_ts and h.obs_ts > ev.announce_ts - interval 24 hour) as premium_24h
    from mk join ev using (venue, event_id)""")
    c.sql("""select venue, count(*) markets, count(p_before) priced_before, count(p_24) priced_24,
                    count(*) filter (where (p_before - p_24) * 100 * case when settled_value = 1 then 1 else -1 end > 30) over30
             from mv group by 1""").show()
    sql = """
    with x as (select *, (p_before - p_24) * 100 * case when settled_value = 1 then 1 else -1 end as move_24h_pts from mv
               where p_before is not null and p_24 is not null),
    best as (select *, row_number() over (partition by venue, event_id order by move_24h_pts desc, market_id) rn from x
             where move_24h_pts > 30)
    select venue || ':' || event_id as event_id, venue, market_id,
           event_title || coalesce(': ' || outcome_label, '') as title, category, announce_ts,
           move_24h_pts, premium_24h, p_24 as price_24h_before, p_before as price_before, settled_value,
           false as is_sample
    from best where rn = 1"""
    write(c, sql, "pm_app_led_news", ["event_id"], 300)
    c.sql("select event_id, left(title, 70) t, announce_ts, round(price_24h_before, 3) a, round(price_before, 3) b, round(move_24h_pts, 1) mv, round(premium_24h) p from _w order by announce_ts").show(max_rows=100, max_width=250)
    c.sql("""select venue, count(*) events_with_move from _w group by 1""").show()
    c.sql("""with x as (select venue, event_id, max((p_before - p_24) * 100 * case when settled_value = 1 then 1 else -1 end) m
                        from mv where p_before is not null and p_24 is not null group by all)
             select venue, count(*) events_priced, count(*) filter (where m > 30) over30, round(median(m), 1) median_best_move from x group by 1""").show()
    c.sql("""select venue, event_title, outcome_label, announce_ts, round(p_24, 3) a, round(p_before, 3) b,
                    round((p_before - p_24) * 100 * case when settled_value = 1 then 1 else -1 end, 1) mv, round(premium_24h) p
             from mv where p_before is not null and p_24 is not null order by mv desc limit 8""").show(max_width=250)
