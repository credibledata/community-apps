"""Build pm_price_daily_polymarket, pm_price_hourly_polymarket, pm_horizon_polymarket and pm_category_day_polymarket.

Sources: on-chain fills reduced to market-hours (work/dump/mh, through 2026-10-04 23:59:59 UTC), CLOB midpoint
snapshots (work/clob daily and hourly), and pm_markets_polymarket (for horizons and categories).
Prices are the YES (first outcome) side, 0 to 1.

The rules for the daily, hourly and horizon rows are functions over six tables in a DuckDB connection, so the
daily refresh (pipeline/daily/settled_polymarket.py) builds the same rows from the venue's APIs: mh (market-hours of
fills), gapm (markets whose fills after the dump are known), mk (pm_markets_polymarket rows), ch and cd (CLOB hourly
and daily snapshots: market_id, t in epoch seconds, p) and thru (one row, ts: the newest time the data covers).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, duck, log

PRE = "--preview" in sys.argv  # partial runs read and write work/preview, never tables/
OUT = WORK / "preview" if PRE else TABLES

CUTOFF = "timestamp '2026-10-05 00:00:00'"  # first instant not covered by the on-chain dump
HORIZONS = [("h180", "close", 180), ("h90", "close", 90), ("h30", "close", 30), ("h7", "close", 7), ("h1", "close", 1),
            ("open_plus_7", "open", 7)]


def prepare_daily(c):
    # end-of-day midpoint: the snapshot at or just after midnight closing the day (t - 1 hour falls in the day)
    c.execute("""create table mid_eod as
        with u as (
          select market_id, (to_timestamp(t) - interval 1 hour)::date "day", arg_max(p, t) midpoint, 'hourly' src, 1 pr
          from ch group by all
          union all
          select market_id, (to_timestamp(t) - interval 1 hour)::date, arg_max(p, t), 'daily', 2
          from cd group by all)
        -- per market-day the hourly series wins; long markets have hourly only near open and close
        select market_id, "day", arg_min(midpoint, pr) midpoint, arg_min(src, pr) src from u group by all""")


DAILY = f"""
        with tr as (
          select market_id, hour_ts::date "day", sum(fills)::bigint trades, sum(notional) notional, sum(premium) premium,
                 sum(taker_premium) taker_premium, sum(yes_px_tok) / nullif(sum(notional), 0) vwap,
                 min(yes_low) low, max(yes_high) high, arg_max(yes_close, hour_ts) "close", arg_min(yes_open, hour_ts) "open",
                 sum(net_taker_yes_tok) net_taker_yes_notional
          from mh group by all)
        select 'polymarket' venue, coalesce(tr.market_id, m.market_id) market_id, coalesce(tr."day", m."day") "day",
               tr."open", tr.high, tr.low, tr."close", tr.vwap, m.midpoint, m.src midpoint_source,
               -- a day with a midpoint and no fills while fills are known is a true zero, not a missing value
               coalesce(tr.trades, case when k.known then 0 end)::bigint trades,
               coalesce(tr.notional, case when k.known then 0 end) notional,
               coalesce(tr.premium, case when k.known then 0 end) premium,
               coalesce(tr.taker_premium, case when k.known then 0 end) taker_premium,
               coalesce(tr.net_taker_yes_notional, case when k.known then 0 end) net_taker_yes_notional,
               null::double open_interest, k.known trades_known
        from tr full join mid_eod m on m.market_id = tr.market_id and m."day" = tr."day",
        lateral (select coalesce(tr."day", m."day") < {CUTOFF}::date
                        or coalesce(tr.market_id, m.market_id) in (select market_id from gapm) known) k
        order by "day", market_id"""


def prepare_hourly(c):
    """Hourly rows are for markets with $10,000 or more notional on Gamma. Creates big and mid_h."""
    c.execute("create table big as select market_id from mk where volume_notional >= 10000")
    c.execute("""create table mid_h as
        select market_id, to_timestamp((t // 3600) * 3600)::timestamp hour_ts, arg_min(p, t) midpoint
        from ch where market_id in (select market_id from big) group by all""")


HOURLY = f"""
        select 'polymarket' venue, coalesce(h.market_id, m.market_id) market_id, coalesce(h.hour_ts, m.hour_ts) hour_ts,
               m.midpoint, h.yes_open "open", h.yes_high high, h.yes_low low, h.yes_close "close",
               h.yes_px_tok / nullif(h.notional, 0) vwap,
               coalesce(h.fills, case when k.known then 0 end)::bigint trades,
               coalesce(h.notional, case when k.known then 0 end) notional,
               coalesce(h.premium, case when k.known then 0 end) premium,
               coalesce(h.taker_premium, case when k.known then 0 end) taker_premium,
               coalesce(h.net_taker_yes_tok, case when k.known then 0 end) net_taker_yes_notional,
               coalesce(h.taker_buy_yes_usd, case when k.known then 0 end) taker_buy_yes_premium,
               k.known trades_known
        from (select * from mh where market_id in (select market_id from big)) h
        full join mid_h m on m.market_id = h.market_id and m.hour_ts = h.hour_ts,
        lateral (select coalesce(h.hour_ts, m.hour_ts) < {CUTOFF}
                        or coalesce(h.market_id, m.market_id) in (select market_id from gapm) known) k
        order by hour_ts, market_id"""


def prepare_horizon(c):
    """Horizon times and the prices and totals at each; creates hzn, hzm, hz_h, hz_d, mhz, hz_v, hz_cum."""
    hz = " union all ".join(
        f"select market_id, '{n}' horizon, " + (f"scheduled_close_ts - interval {d} day" if base == "close" else f"open_ts + interval {d} day") + " ts from mk"
        for n, base, d in HORIZONS)
    c.execute(f"""create table hzn as
        select h.market_id, h.horizon, h.ts from ({hz}) h join mk using (market_id)
        where h.ts is not null and mk.open_ts is not null and h.ts >= mk.open_ts
          and h.ts < coalesce(mk.settled_ts, mk.scheduled_close_ts, timestamp '2100-01-01')
          and h.ts <= (select ts from thru)
        union all
        select market_id, 'last', least(scheduled_close_ts, coalesce(settled_ts, scheduled_close_ts)) - interval 1 hour
        from mk where open_ts is not null and scheduled_close_ts is not null
          and least(scheduled_close_ts, coalesce(settled_ts, scheduled_close_ts)) - interval 1 hour >= open_ts
          and least(scheduled_close_ts, coalesce(settled_ts, scheduled_close_ts)) <= (select ts from thru)""")
    c.execute("create table hzm as select distinct market_id from hzn")
    c.execute("""create table hz_h as
        select z.market_id, z.horizon, arg_max(ch.p, ch.t) p, max(ch.t) t
        from hzn z join ch on ch.market_id = z.market_id
         and ch.t <= epoch(z.ts) and ch.t > epoch(z.ts) - 7200 group by all""")
    c.execute("""create table hz_d as
        select z.market_id, z.horizon, arg_max(cd.p, cd.t) p, max(cd.t) t
        from hzn z join cd on cd.market_id = z.market_id
         and cd.t <= epoch(z.ts) and cd.t > epoch(z.ts) - 26 * 3600
        where z.horizon not in ('h1', 'last') group by all""")
    c.execute("""create table mhz as select * from mh where market_id in (select market_id from hzm)""")
    c.execute("""create table hz_v as
        select z.market_id, z.horizon, sum(h.yes_px_tok) / nullif(sum(h.notional), 0) vwap, sum(h.premium) prem24
        from hzn z join mhz h on h.market_id = z.market_id
         and h.hour_ts >= date_trunc('hour', z.ts) - interval 24 hour and h.hour_ts < date_trunc('hour', z.ts)
        group by all""")
    c.execute("""create table hz_cum as
        select z.market_id, z.horizon, sum(h.premium) premium_to_date, sum(h.notional) notional_to_date,
               sum(h.fills)::bigint trades_to_date
        from hzn z join mhz h on h.market_id = z.market_id and h.hour_ts < date_trunc('hour', z.ts)
        group by all""")


HORIZON = f"""
        select 'polymarket' venue, z.market_id, mk.event_id, z.horizon, z.ts,
               coalesce(hh.p, hd.p, hv.vwap) price,
               case when hh.p is not null then 'midpoint' when hd.p is not null then 'midpoint_daily_snapshot'
                    when hv.vwap is not null then 'vwap_24h' end price_basis,
               to_timestamp(coalesce(hh.t, hd.t))::timestamp price_obs_ts,
               null::double spread,
               coalesce(cu.premium_to_date, case when mk.first_trade_ts is not null or z.ts < {CUTOFF} then 0 end) premium_to_date,
               cu.notional_to_date, cu.trades_to_date,
               z.ts < {CUTOFF} or z.market_id in (select market_id from gapm) premium_to_date_complete,
               hv.prem24 premium_24h,
               case when coalesce(cu.premium_to_date, 0) >= 1000 then false
                    when z.ts < {CUTOFF} or z.market_id in (select market_id from gapm) then true end is_thin,
               mk.is_multi, mk.category
        from hzn z join mk using (market_id)
        left join hz_h hh using (market_id, horizon) left join hz_d hd using (market_id, horizon)
        left join hz_v hv using (market_id, horizon) left join hz_cum cu using (market_id, horizon)
        where coalesce(hh.p, hd.p, hv.vwap) is not null
        order by z.market_id, z.horizon"""


def main():
    c = duck(threads=3, mem="4GB")
    cols = ("market_id, hour_ts, fills, notional, premium, taker_premium, yes_px_tok, yes_low, yes_high, yes_open, "
            "yes_close, net_taker_yes_tok, taker_buy_yes_usd")
    gap = WORK / "gap" / "mh"
    has_gap = any(gap.glob("*.parquet"))
    gap_sql = (f"""union all select {cols.replace('hour_ts', 'to_timestamp(hour_s)::timestamp hour_ts')}
                   from read_parquet('{gap}/*.parquet') where hour_s >= epoch({CUTOFF})""" if has_gap else "")
    c.execute(f"""create table mh as select {cols} from read_parquet('{WORK}/dump/mh/*.parquet') {gap_sql}""")
    c.execute(f"create table gapm as select distinct market_id from read_parquet('{gap}/*.parquet')" if has_gap
              else "create table gapm (market_id varchar)")
    c.execute(f"create table mk as select * from read_parquet('{OUT}/pm_markets_polymarket.parquet')")
    c.execute(f"""create table ch as select distinct market_id, t, p from read_parquet('{WORK}/clob/hourly/*.parquet')""")
    c.execute(f"""create table cd as select distinct market_id, t, p from read_parquet('{WORK}/clob/daily/*.parquet')""")
    c.execute("""create table thru as select greatest((select to_timestamp(max(t))::timestamp from ch),
                                                 (select to_timestamp(max(t))::timestamp from cd)) ts""")
    log("clob rows", c.execute("select (select count(*) from ch), (select count(*) from cd)").fetchone())

    prepare_daily(c)
    c.execute(f"copy ({DAILY}) to '{OUT}/pm_price_daily_polymarket.parquet' (format parquet, compression zstd, row_group_size 1000000)")
    log("daily written")

    prepare_hourly(c)
    c.execute(f"copy ({HOURLY}) to '{OUT}/pm_price_hourly_polymarket.parquet' (format parquet, compression zstd, row_group_size 1000000)")
    log("hourly written")

    prepare_horizon(c)
    c.execute(f"copy ({HORIZON}) to '{OUT}/pm_horizon_polymarket.parquet' (format parquet, compression zstd)")
    log("horizon written")

    # ---- category x day ----
    c.execute(f"""create table cday as
        select md."day", mk.category, sum(md.fills)::bigint trades, sum(md.notional) notional, sum(md.premium) premium,
               sum(md.wash_premium) premium_wash, sum(md.premium_after99) premium_after99,
               count(*)::bigint markets_traded
        from read_parquet('{TABLES}/pm_wallet_market_day.parquet') md join mk using (market_id) group by all""")
    c.execute("""create table mopen as
        with ev as (
          select category, open_ts::date d, 1 delta from mk where open_ts is not null
          union all
          select category, (coalesce(settled_ts, scheduled_close_ts)::date + 1) d, -1 from mk
          where open_ts is not null and coalesce(settled_ts, scheduled_close_ts) is not null),
        s as (select category, d, sum(delta) delta from ev group by all)
        select category, d "day", sum(delta) over (partition by category order by d)::bigint markets_open from s""")
    c.execute(f"""copy (
        with days as (select distinct "day" from cday),
        mo as (select dd."day", m.category, arg_max(m.markets_open, m."day") markets_open
               from days dd join mopen m on m."day" <= dd."day" group by all)
        select 'polymarket' venue, c.category, c."day", c.trades, c.notional notional, c.notional contracts, c.premium,
               c.premium_wash, c.premium_after99, null::double open_interest, mo.markets_open, c.markets_traded,
               false is_combo, 'onchain_taker_fills' source
        from cday c left join mo using ("day", category)
        order by c."day", c.category
    ) to '{OUT}/pm_category_day_polymarket.parquet' (format parquet)""")
    log("category day written")


if __name__ == "__main__":
    main()
