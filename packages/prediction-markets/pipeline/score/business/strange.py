"""Strange trading, from the Polymarket builder's tables and methods:
pm_app_after_answer, pm_app_wash_week, pm_app_whale_2024.

after_answer: the builder's answer time (first trade-hour from which every later trade-hour's Yes VWAP stays at or
above 0.99, or at or below 0.01, with a live price in the 24 hours before) and its premium from that hour on.
On-chain, to 4 Oct 2026. Ranked by share of premium after the answer among markets with $100,000 or more premium,
of which at least $10,000 was paid before the answer (so a real market existed; markets that sat at their answer
from listing are out) and whose trading went on for at least a day after it. Ties: premium_total, then market_id.

wash_week: pm_category_day_polymarket summed by ISO week (Monday), from the first week of 2023 (the 6 weeks of
Nov-Dec 2022 are left out to stay under 200 rows) to the week of 28 Sep 2026, the last whole week on chain.

whale_2024: the four wallets with rank_net <= 4 in pm_whale_2024; their Trump-side net dollars per UTC day
(all four 2024 presidential markets, as the builder's $57.1 million is). Prices: Polymarket's Trump-win market
(253591) CLOB midpoint at 20:00 UTC; Kalshi PRES-2024-DJT ("Trump or another Republican inaugurated"; close, not the
same contract) last trade in the 19:00 to 20:00 UTC hour. Where an hour is missing (Kalshi's hourly bars for this
market start on 4 Oct 2024; Polymarket's hourly midpoints on 2 Oct), the day's close is used and the basis says so.
A day on which none of the four wallets traded counts as zero net buying (pm_whale_2024 holds every day with fills).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, t, write


def after_answer(c):
    sql = f"""
    with m as (
      select market_id, question as title, answer_ts, premium_onchain_to_cutoff as premium_total,
             premium_after99 as premium_after, last_trade_ts
      from {t('pm_markets_polymarket')}
      where answer_ts is not null and premium_onchain_to_cutoff >= 100000
        and premium_onchain_to_cutoff - premium_after99 >= 10000
        and last_trade_ts >= answer_ts + interval 1 day),
    r as (select *, premium_after / premium_total as share_after,
                 row_number() over (order by premium_after / premium_total desc, premium_total desc, market_id) as rank
          from m)
    select rank::bigint as rank, 'polymarket' as venue, market_id, title, 'price_over_99' as trigger, answer_ts,
           premium_total, premium_after, share_after,
           date_diff('day', answer_ts, last_trade_ts)::bigint as days_after, last_trade_ts, false as is_sample
    from r where rank <= 25"""
    write(c, sql, "pm_app_after_answer", ["rank"], 25)
    c.sql("select rank, market_id, left(title, 60) t, answer_ts, round(premium_total) p, round(share_after, 3) s, days_after from _w").show(max_width=200, max_rows=30)
    c.sql(f"""select count(*) eligible, round(sum(premium_after99) / sum(premium_onchain_to_cutoff), 3) pooled_share
              from {t('pm_markets_polymarket')} where answer_ts is not null and premium_onchain_to_cutoff >= 100000""").show()


def wash_week(c):
    sql = f"""
    select cast(date_trunc('week', day) as date) as week, sum(premium) as premium, sum(premium_wash) as premium_wash,
           sum(premium_wash) / sum(premium) as share_wash, false as is_sample
    from {t('pm_category_day_polymarket')}
    where day >= date '2023-01-02' and day < date '2026-10-05'
      and date_trunc('week', day) <= date '2026-09-28'
    group by 1"""
    write(c, sql, "pm_app_wash_week", ["week"], 200)
    c.sql("""select year(week) y, round(sum(premium_wash) / sum(premium), 3) share, round(max(share_wash), 3) max_week
             from _w group by 1 order by 1""").show()
    c.sql("select week, round(share_wash, 3) s, round(premium / 1e6, 1) pm from _w order by share_wash desc limit 5").show()
    c.sql("""select case when week < date '2026-03-30' then 'before fees' else 'after fees' end p,
                    round(sum(premium_wash) / sum(premium), 4) share from _w where week >= date '2025-01-01' group by 1""").show()


def whale(c):
    sql = f"""
    with days as (select unnest(range(date '2024-10-01', date '2024-11-07', interval 1 day))::date as day),
    w as (select day, sum(trump_side_net_usd) as whale_net_buy,
                 sum(trump_side_net_usd) filter (where market_key in ('trump_win', 'harris_win')) as whale_net_buy_winner
          from {t('pm_whale_2024')} where rank_net <= 4 group by day),
    p as (select hour_ts::date as day, midpoint as poly_price from {t('pm_price_hourly_polymarket')}
          where market_id = '253591' and hour(hour_ts) = 20),
    k as (select (hour_ts + interval 1 hour)::date as day, price as kalshi_price from {t('pm_price_hourly_kalshi')}
          where market_id = 'PRES-2024-DJT' and hour(hour_ts) = 19),
    pd as (select day, midpoint as poly_daily from {t('pm_price_daily_polymarket')} where market_id = '253591'),
    kd as (select day, close as kalshi_daily from {t('pm_price_daily_kalshi')} where market_id = 'PRES-2024-DJT'),
    j as (select days.day, coalesce(p.poly_price, pd.poly_daily) as poly_price,
                 case when p.poly_price is not null then 'midpoint_20utc' when pd.poly_daily is not null then 'midpoint_day_end' end as poly_basis,
                 coalesce(k.kalshi_price, kd.kalshi_daily) as kalshi_price,
                 case when k.kalshi_price is not null then 'last_trade_20utc' when kd.kalshi_daily is not null then 'close_eastern_day' end as kalshi_basis,
                 coalesce(w.whale_net_buy, 0) as whale_net_buy, coalesce(w.whale_net_buy_winner, 0) as whale_net_buy_winner
          from days left join p using (day) left join k using (day) left join w using (day)
          left join pd using (day) left join kd using (day))
    select day, poly_price, kalshi_price, poly_price - kalshi_price as gap, whale_net_buy, whale_net_buy_winner,
           poly_basis, kalshi_basis, false as is_sample from j"""
    write(c, sql, "pm_app_whale_2024", ["day"], 40)
    c.sql("""select round(sum(whale_net_buy) filter (where day <= date '2024-11-05') / 1e6, 2) net_oct1_nov5,
                    round(avg(gap) filter (where day <= date '2024-11-04'), 4) mean_gap, round(max(gap), 4) max_gap,
                    round(corr(gap, whale_net_buy), 3) corr_gap_buy, count(poly_price) poly_days, count(kalshi_price) kalshi_days
             from _w""").show()
    c.sql("""select day, round(poly_price, 3) p, round(kalshi_price, 3) k, round(gap, 3) g, round(whale_net_buy / 1e6, 2) wm
             from _w order by day""").show(max_rows=40)


if __name__ == "__main__":
    c = connect()
    for f in (sys.argv[1:] or ["after", "wash", "whale"]):
        {"after": after_answer, "wash": wash_week, "whale": whale}[f](c)
