"""Build pm_price_daily_kalshi and pm_price_hourly_kalshi from the reduced tape.

Daily: market x Kalshi reporting day (US Eastern calendar day) for every non-combo market with a
trade or open interest that day. Hourly: market x UTC hour for markets with $10,000 or more premium
(contracts times the Yes price) over their life. Both written one file per year.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, duck  # noqa: E402

TAPE = WORK / "tape"
HOURLY_MIN_PREMIUM = 10_000.0


def main() -> None:
    con = duck("4GB", 3)
    years = [r[0] for r in con.execute(
        f"select distinct year(day) from read_parquet('{TAPE}/daily/*.parquet') order by 1").fetchall()]
    con.execute(f"""create temp table big as
        select market_id from read_parquet('{TAPE}/daily/*.parquet') group by 1 having sum(premium) >= {HOURLY_MIN_PREMIUM}""")
    dd, hd = TABLES / "pm_price_daily_kalshi", TABLES / "pm_price_hourly_kalshi"
    dd.mkdir(exist_ok=True)
    hd.mkdir(exist_ok=True)
    for y in years:
        con.execute(f"""copy (
            with d as (select * from read_parquet('{TAPE}/daily/{y}-*.parquet')),
                 o as (select * from read_parquet('{TAPE}/oi/{y}-*.parquet'))
            select 'kalshi' venue, coalesce(d.market_id, o.market_id) market_id, coalesce(d.day, o.day) as day,
                   d.close, null::double midpoint, d.open, d.high, d.low, d.vwap,
                   coalesce(d.trades, 0)::bigint trades, coalesce(d.contracts, 0) notional, coalesce(d.premium, 0) premium,
                   o.open_interest, d.first_ts first_trade_ts, d.last_ts last_trade_ts,
                   o.daily_volume md_daily_volume, o.block_volume md_block_volume, o.high md_high, o.low md_low,
                   o.status md_status
            from d full outer join o on o.market_id = d.market_id and o.day = d.day
            order by market_id, day) to '{dd}/{y}.parquet' (format parquet, compression zstd)""")
        con.execute(f"""copy (
            -- An hour can sit in two reporting files when the Eastern day boundary moves (2026-03-08/09):
            -- merge such rows, open from the earlier first trade, close from the later last trade.
            select 'kalshi' venue, h.market_id, h.hour_ts, arg_max(h.close, h.last_ts) price, null::double midpoint,
                   sum(h.premium) / nullif(sum(h.contracts), 0) vwap, arg_min(h.open, h.first_ts) open,
                   max(h.high) high, min(h.low) low, sum(h.trades)::bigint trades, sum(h.contracts) notional,
                   sum(h.premium) premium, min(h.first_ts) first_trade_ts, max(h.last_ts) last_trade_ts
            from read_parquet('{TAPE}/hourly/{y}-*.parquet') h semi join big using (market_id)
            group by h.market_id, h.hour_ts
            order by market_id, hour_ts) to '{hd}/{y}.parquet' (format parquet, compression zstd)""")
        print(y, flush=True)
    for name in ("pm_price_daily_kalshi", "pm_price_hourly_kalshi"):
        k = "day" if "daily" in name else "hour_ts"
        n, nk = con.execute(f"select count(*), count(distinct (market_id, {k})) from read_parquet('{TABLES}/{name}/*.parquet')").fetchone()
        assert n == nk, f"{name} key not unique {n} {nk}"
        print(name, n)


if __name__ == "__main__":
    main()
