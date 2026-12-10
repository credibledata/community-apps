"""pm_app_depth: how far $100,000 of net buying moved the price, by week since listing, for the largest 2024 and
2026 US election markets on Polymarket (Tsang and Yang's measure).

From pm_price_hourly_polymarket (on-chain fills to 4 Oct 2026, the Data API gap fill after it for these markets):
per trade-hour, the price change is the change in the last fill price (Yes side) from the previous trade-hour, and
the net buying is the takers' net Yes contracts times the hour's VWAP, in dollars. For each week since the market's
first listing, impact is the least-squares slope of price change on net buying (through the origin), times
$100,000, in cents. A slope over a week is used rather than a median of hourly ratios: hours with little net buying
make the ratio explode. Weeks with fewer than 20 trade-hours are left out. Hours at or after the scheduled close
(election day) are left out, so the result itself does not count as one buyer's push.

The Hugging Face dump was not read again: the Polymarket builder's hourly table already carries the signed flow.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, t, write

MARKETS = [  # market_key, Polymarket market id, label
    ("trump_2024", "253591", "Trump wins, 2024"),
    ("harris_2024", "253597", "Harris wins, 2024"),
    ("house_2026", "562802", "Democrats win the House, 2026"),
    ("senate_2026", None, "Senate control, 2026"),
    ("texas_senate_2026", "630963", "Democrats win Texas Senate, 2026"),
]

if __name__ == "__main__":
    c = connect()
    # the Senate control market: the most traded market in event 32224 (Which party will win the Senate in 2026?)
    sen = c.execute(f"""select market_id, outcome_label from {t('pm_markets_polymarket')} where event_id = '32224'
                        order by volume_notional desc nulls last, market_id limit 1""").fetchone()
    rows = []
    for k, mid, lab in MARKETS:
        if mid is None:
            mid, ol = sen
            lab = f"{ol} win the Senate, 2026" if ol else lab
        rows.append((k, mid, lab))
    c.execute("create temp table mk (market_key varchar, market_id varchar, market_label varchar)")
    c.executemany("insert into mk values (?, ?, ?)", rows)
    sql = f"""
    with m as (select mk.*, p.open_ts, p.scheduled_close_ts from mk join {t('pm_markets_polymarket')} p using (market_id)),
    h as (select m.market_key, m.market_label, h.hour_ts, h.close, h.vwap, h.premium,
                 h.net_taker_yes_notional * h.vwap as flow_usd,
                 date_diff('day', m.open_ts, h.hour_ts) // 7 as week
          from {t('pm_price_hourly_polymarket')} h join m using (market_id)
          where h.trades > 0 and h.close is not null and h.hour_ts < m.scheduled_close_ts and coalesce(h.trades_known, true)),
    d as (select *, close - lag(close) over (partition by market_key order by hour_ts) as dp from h),
    w as (select market_key, any_value(market_label) market_label, week::bigint as week,
                 sum(dp * flow_usd) / nullif(sum(flow_usd * flow_usd), 0) as slope,
                 count(*) filter (where dp is not null) as hours, sum(premium) as premium_week
          from d where dp is not null and flow_usd is not null group by market_key, week)
    select market_key, market_label, 'polymarket' as venue, week, slope * 100000 * 100 as impact_cents_per_100k,
           premium_week, hours::bigint as trade_hours, false as is_sample
    from w where hours >= 20"""
    write(c, sql, "pm_app_depth", ["market_key", "week"], 1500)
    c.sql("""with mx as (select market_key, max("week") mw from _w group by 1)
             select market_key, count(*) n_weeks, round(median(impact_cents_per_100k) filter (where "week" < 8), 2) first_8w,
                    round(median(impact_cents_per_100k) filter (where "week" >= mw - 3), 2) last_4w,
                    round(sum(premium_week) / 1e6, 1) prem_m, any_value(market_label) lab
             from _w join mx using (market_key) group by 1 order by 1""").show()
    c.sql("""select market_key, "week", round(impact_cents_per_100k, 2) i, round(premium_week / 1e6, 2) pm from _w
             where market_key = 'trump_2024' order by \"week\"""").show(max_rows=60)
