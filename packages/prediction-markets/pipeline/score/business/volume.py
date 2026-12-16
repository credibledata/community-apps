"""pm_app_volume_month and pm_app_money_vs_trading from the venue category-day tables.

Kalshi: pm_category_day_harmonised_kalshi (the tape summed through pm_category_map; premium at the Yes price; open
interest in contracts from the market files). Polymarket: pm_category_day_polymarket (on-chain fills to 4 Oct 2026;
premium is the dollars that changed hands; premium_wash from the pair round-trip screen). Manifold is left out: its
amounts are mana, and this table is US dollars.

volume_month_sql() holds the month rules over any two category-day sources; the daily refresh
(pipeline/daily/now.py) runs it on Kalshi's exchange-data for the current month.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, group_sql, t, write

LABELS = {
    "sports": "Sports", "combos": "Combos", "politics": "Politics and world",
    "economy": "Economy, Fed and markets", "crypto": "Crypto", "other": "Everything else",
}


def volume_month_sql(kalshi, polymarket):
    """The month table from a Kalshi and a Polymarket category-day source (day, category, trades, notional, premium,
    open_interest; Polymarket also premium_wash)."""
    return f"""
    with k as (
      select 'kalshi' as venue, cast(date_trunc('month', day) as date) as month, category,
             sum(trades)::bigint as trades, sum(notional) as notional, sum(premium) as premium,
             cast(null as double) as premium_ex_wash
      from {kalshi} group by all),
    k_oi_day as (
      -- the month's last day with open interest, if it is in the month's last 7 days
      select cast(date_trunc('month', day) as date) as month, category, day, open_interest,
             row_number() over (partition by date_trunc('month', day), category order by day desc) as rn,
             max(day) over (partition by date_trunc('month', day)) as month_last_day
      from {kalshi} where open_interest is not null),
    k_oi as (
      select month, category, open_interest as open_interest_end from k_oi_day
      where rn = 1 and day >= least(month_last_day, last_day(month)) - interval 6 day),
    p as (
      select 'polymarket' as venue, cast(date_trunc('month', day) as date) as month, category,
             sum(trades)::bigint as trades, sum(notional) as notional, sum(premium) as premium,
             sum(premium) - sum(coalesce(premium_wash, 0)) as premium_ex_wash
      from {polymarket}
      where day < date '2026-10-01'   -- October 2026 has 4 days of on-chain data; left out, not shown as a crash
      group by all)
    select k.venue, k.month, k.category, {group_sql('k.category')} as category_group, k.trades, k.notional, k.premium,
           k.premium_ex_wash, k_oi.open_interest_end, false as is_sample
    from k left join k_oi using (month, category)
    union all
    select venue, month, category, {group_sql('category')}, trades, notional, premium, premium_ex_wash,
           cast(null as double), false from p
    """


def volume_month(c):
    sql = volume_month_sql(t('pm_category_day_harmonised_kalshi'), t('pm_category_day_polymarket'))
    return write(c, sql, "pm_app_volume_month", ["venue", "month", "category"], 3000)


def money_vs_trading(c):
    labels = " ".join(f"when '{k}' then '{v}'" for k, v in LABELS.items())
    sql = f"""
    with d as (
      select day, {group_sql()} as g, sum(notional) notional, sum(premium) premium, sum(open_interest) oi
      from {t('pm_category_day_harmonised_kalshi')} group by all),
    e as (select max(day) as window_end from d),
    w as (select d.* from d, e where d.day > e.window_end - interval 30 day),
    w7 as (select d.* from d, e where d.day > e.window_end - interval 7 day),
    a as (select g, sum(premium) premium, sum(notional) notional, avg(oi) oi from w group by g),
    a7 as (select g, sum(premium) premium7, avg(oi) oi7 from w7 group by g),
    -- Polymarket open interest now, from Gamma's event open interest at the sweep (9 Dec 2026), by the event's category
    pe as (select {group_sql()} as g, sum(open_interest_now) oi_now from {t('pm_events_polymarket')}
           where open_interest_now > 0 group by g)
    select a.g as category_group, case a.g {labels} end as group_label,
           a.premium / sum(a.premium) over () as share_premium,
           a.notional / sum(a.notional) over () as share_notional,
           a.oi / sum(a.oi) over () as share_open_interest,
           a7.premium7 / a7.oi7 as turnover_7d,
           (select window_end from e) as window_end,
           'kalshi' as venues,
           a.premium as premium_30d, a.notional as notional_30d, a.oi as open_interest_avg,
           pe.oi_now / sum(pe.oi_now) over () as poly_share_open_interest_now,
           false as is_sample
    from a join a7 using (g) left join pe using (g)
    """
    return write(c, sql, "pm_app_money_vs_trading", ["category_group"], 6)


if __name__ == "__main__":
    c = connect()
    what = sys.argv[1:] or ["month", "mvt"]
    if "month" in what:
        volume_month(c)
    if "mvt" in what:
        money_vs_trading(c)
