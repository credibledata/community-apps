"""Reduce the dump pass outputs (work/dump) into per-market facts and the wallet tables.

Writes:
  work/derived/market_dump.parquet  per market: on-chain fills, notional, premium, answer time (after-99), wash
  work/derived/market_day_after99.parquet
  tables/pm_wallet_market_day.parquet, pm_wallet_flags.parquet, pm_whale_2024.parquet

After-99 rule: a market's answer time is the start of the first trade-hour from which every later trade-hour's
YES VWAP stays at or above 0.99 (answer Yes) or at or below 0.01 (answer No), through the market's last on-chain
trade, provided some trade-hour in the 24 hours before that run was still a live question (below 0.90, or above 0.10
for a No).
Premium in and after that hour is "after the answer". Other markets have no answer time.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, duck, log

D = WORK / "dump"
DER = WORK / "derived"
WHALE_TOP = 10


def market_facts(c):
    """Per-market totals, side and answer time over the market-hours in table mh; creates side, ans0, ans and
    m_after. MARKET_DUMP then reads them with m_wash (wash totals per market)."""
    c.execute("""create table side as
        select market_id, arg_max(yes_px_tok / nullif(notional, 0), hour_ts) last_vwap,
               case when arg_max(yes_px_tok / nullif(notional, 0), hour_ts) >= 0.99 then 'yes'
                    when arg_max(yes_px_tok / nullif(notional, 0), hour_ts) <= 0.01 then 'no' end side,
               count(*)::bigint trade_hours, sum(fills)::bigint fills, sum(notional) notional, sum(premium) premium,
               sum(taker_premium) taker_premium, min(hour_ts) first_hour, max(hour_ts) last_hour
        from mh group by 1""")
    c.execute("""create table ans0 as
        with x as (
          select h.market_id, h.hour_ts, s.side, h.yes_px_tok / nullif(h.notional, 0) v,
                 case when s.side = 'yes' then h.yes_px_tok / nullif(h.notional, 0) >= 0.99
                      when s.side = 'no' then h.yes_px_tok / nullif(h.notional, 0) <= 0.01 end decided
          from mh h join side s using (market_id) where s.side is not null),
        b as (select market_id, max(hour_ts) filter (where not coalesce(decided, false)) last_bad from x group by 1)
        select x.market_id, any_value(x.side) side, min(x.hour_ts) filter (where b.last_bad is null or x.hour_ts > b.last_bad) answer_ts,
               any_value(b.last_bad) last_bad
        from x join b using (market_id) group by 1""")
    # the run must start with a decisive move: some trade-hour in the 24 hours before it was still a live question
    # (YES VWAP below 0.90 for a Yes answer, above 0.10 for a No answer). A longshot that sat at half a cent for
    # months, or a favourite that drifted slowly from 0.95 to 0.99, has no answer time.
    c.execute("""create table ans as
        select distinct a.market_id, a.answer_ts
        from ans0 a join mh h on h.market_id = a.market_id
         and h.hour_ts >= a.answer_ts - interval 24 hour and h.hour_ts < a.answer_ts
        where (a.side = 'yes' and h.yes_px_tok / nullif(h.notional, 0) < 0.90)
           or (a.side = 'no' and h.yes_px_tok / nullif(h.notional, 0) > 0.10)""")
    c.execute("""create table m_after as
        select h.market_id, sum(h.premium) premium_after99, sum(h.notional) notional_after99
        from mh h join ans a using (market_id) where h.hour_ts >= a.answer_ts group by 1""")


MARKET_DUMP = """
        select s.market_id, s.fills dump_fills, s.notional dump_notional, s.premium dump_premium,
               s.taker_premium dump_taker_premium,
               s.first_hour first_trade_ts, s.last_hour + interval 1 hour last_trade_ts,
               a.answer_ts, case when a.answer_ts is not null then s.side end answer_side,
               coalesce(ma.premium_after99, case when s.side is not null then 0 end) premium_after99,
               coalesce(ma.notional_after99, case when s.side is not null then 0 end) notional_after99,
               w.wash_premium, w.wash_notional, s.trade_hours
        from side s left join ans a using (market_id) left join m_after ma using (market_id)
        left join m_wash w using (market_id) order by s.market_id"""


def main():
    c = duck(threads=3, mem="4GB")
    c.execute(f"create view mh as select * from read_parquet('{D}/mh/*.parquet')")
    c.execute(f"create view md as select * from read_parquet('{D}/md/*.parquet')")
    # one row per (market, hour) is guaranteed by whole-day windows; check
    dup = c.execute("select count(*) from (select market_id, hour_ts from mh group by all having count(*) > 1)").fetchone()[0]
    assert dup == 0, f"duplicate market-hours {dup}"
    market_facts(c)
    c.execute("""create table m_wash as
        select market_id, sum(pair_wash_usd + self_usd) wash_premium, sum(pair_wash_tok + self_tok) wash_notional
        from md group by 1""")
    c.execute(f"copy ({MARKET_DUMP}) to '{DER}/market_dump.parquet' (format parquet, compression zstd)")
    log("market_dump written")
    c.execute(f"""copy (
        select h.market_id, h.hour_ts::date "day", sum(h.premium) premium_after99, sum(h.notional) notional_after99
        from mh h join ans a using (market_id) where h.hour_ts >= a.answer_ts group by all
    ) to '{DER}/market_day_after99.parquet' (format parquet, compression zstd)""")
    # pm_wallet_market_day
    c.execute(f"""copy (
        select 'polymarket' venue, md.market_id, md."day", md.fills, md.takers, md.wallets,
               md.notional, md.premium,
               md.pair_wash_usd + md.self_usd wash_premium, md.pair_wash_tok + md.self_tok wash_notional,
               md.pair_wash_usd pair_wash_premium, md.self_usd self_fill_premium,
               md.wash_pairs, md.pair_wash_fills + md.self_fills wash_fills, md.flagged_wallets,
               coalesce(a.premium_after99, 0) premium_after99, coalesce(a.notional_after99, 0) notional_after99,
               md.top_wallet_usd / nullif(md.premium, 0) top_wallet_share
        from md left join read_parquet('{DER}/market_day_after99.parquet') a
          on a.market_id = md.market_id and a."day" = md."day"
        order by md."day", md.market_id
    ) to '{TABLES}/pm_wallet_market_day.parquet' (format parquet, compression zstd, row_group_size 1000000)""")
    log("pm_wallet_market_day written")
    # pm_wallet_flags: method x month, plus an all-time row per method
    c.execute(f"create view wd as select * from read_parquet('{D}/wd/*.parquet')")
    c.execute("""create table wm as
        select date_trunc('month', "day")::date as "month", wallet_h, sum(usd) usd, sum(flagged_usd) flagged_usd,
               sum(fills)::bigint fills
        from wd group by all""")
    c.execute("""create table wall as select wallet_h, sum(usd) usd, sum(flagged_usd) flagged_usd from wm group by 1""")
    thr_pair = "pair of wallets, same market, same UTC day: >= 2 fills with each other, net of their fills with each other <= 10% of the gross tokens of the pair, and each wallet's own net position change in that market-day <= 10% of its gross tokens; all the pair's fills that day are flagged"
    thr_self = "maker wallet = taker wallet on a fill"
    thr_a99 = "hours from the first trade-hour after which every trade-hour YES VWAP stays >= 0.99 (or <= 0.01) through the last on-chain trade, when some trade-hour in the 24 hours before that run was below 0.90 (above 0.10 for a No): a decisive move to the answer"
    thr_pair, thr_self, thr_a99 = (x.replace("'", "''") for x in (thr_pair, thr_self, thr_a99))
    c.execute(f"""create table flags as
        with mon as (
          select date_trunc('month', "day")::date as "month", sum(premium) premium, sum(notional) notional, sum(fills)::bigint fills,
                 sum(pair_wash_usd) pair_usd, sum(pair_wash_tok) pair_tok, sum(pair_wash_fills)::bigint pair_fills,
                 sum(self_usd) self_usd, sum(self_tok) self_tok, sum(self_fills)::bigint self_fills
          from md group by 1),
        a99 as (select date_trunc('month', "day")::date as "month", sum(premium_after99) a_usd, sum(notional_after99) a_tok
                from read_parquet('{DER}/market_day_after99.parquet') group by 1),
        wmo as (select "month", count(*)::bigint wallets, count(*) filter (where flagged_usd > 0)::bigint w_any,
                       count(*) filter (where flagged_usd >= 0.5 * usd and usd > 0)::bigint w_half from wm group by 1)
        select 'pair_round_trip' method, '{thr_pair}' thresholds, mon."month", mon.premium premium_total, mon.notional notional_total,
               mon.fills fills_total, mon.pair_usd premium_flagged, mon.pair_tok notional_flagged, mon.pair_fills fills_flagged,
               wmo.wallets wallets_active, wmo.w_any wallets_flagged_any, wmo.w_half wallets_flagged_half
        from mon join wmo using ("month")
        union all
        select 'self_fill', '{thr_self}', mon."month", mon.premium, mon.notional, mon.fills, mon.self_usd, mon.self_tok,
               mon.self_fills, wmo.wallets, null, null
        from mon join wmo using ("month")
        union all
        select 'after_99', '{thr_a99}', mon."month", mon.premium, mon.notional, mon.fills, coalesce(a99.a_usd, 0),
               coalesce(a99.a_tok, 0), null, wmo.wallets, null, null
        from mon join wmo using ("month") left join a99 using ("month")""")
    c.execute("""insert into flags
        select method, any_value(thresholds), null, sum(premium_total), sum(notional_total), sum(fills_total),
               sum(premium_flagged), sum(notional_flagged), sum(fills_flagged),
               (select count(*) from wall),
               case when method = 'pair_round_trip' then (select count(*) filter (where flagged_usd > 0) from wall) end,
               case when method = 'pair_round_trip' then (select count(*) filter (where flagged_usd >= 0.5 * usd and usd > 0) from wall) end
        from flags group by method""")
    c.execute(f"""copy (select 'polymarket' venue, *, premium_flagged / nullif(premium_total, 0) share_premium_flagged,
                         'wash and after-99 are screens, not findings about any trader' caveat
                       from flags order by method, "month" nulls first)
                  to '{TABLES}/pm_wallet_flags.parquet' (format parquet)""")
    log("pm_wallet_flags written")
    # pm_whale_2024
    c.execute(f"create view wh as select * from read_parquet('{D}/wh/*.parquet')")
    c.execute(f"""create table top as
        with t as (
          select wallet, sum(usd) usd,
                 abs(sum(case when market_id in ('253591', '253706') then buy_yes_cost - sell_yes_proceeds
                              when market_id in ('253597', '253727') then -(buy_yes_cost - sell_yes_proceeds) else 0 end)) net_abs
          from wh where "day" between date '2024-09-01' and date '2024-11-06' group by 1),
        r as (select *, row_number() over (order by usd desc, hash(wallet)) rank_gross,
                        row_number() over (order by net_abs desc, hash(wallet)) rank_net from t)
        select *, row_number() over (order by least(rank_gross, rank_net), rank_net, hash(wallet)) rk
        from r where rank_gross <= {WHALE_TOP} or rank_net <= {WHALE_TOP}""")
    c.execute(f"""copy (
        select 'polymarket' venue, wh."day", 'w' || lpad(top.rk::varchar, 2, '0') wallet_id, top.rk wallet_rank, top.rank_gross, top.rank_net,
               wh.market_id,
               case wh.market_id when '253591' then 'trump_win' when '253597' then 'harris_win'
                    when '253706' then 'trump_popular_vote' when '253727' then 'harris_popular_vote' else 'other_candidate' end market_key,
               wh.buy_yes_tok, wh.sell_yes_tok, wh.buy_yes_tok - wh.sell_yes_tok net_yes_tok,
               wh.buy_yes_cost, wh.sell_yes_proceeds, wh.buy_yes_cost - wh.sell_yes_proceeds net_yes_usd,
               case when wh.market_id in ('253591', '253706') then wh.buy_yes_cost - wh.sell_yes_proceeds
                    when wh.market_id in ('253597', '253727') then -(wh.buy_yes_cost - wh.sell_yes_proceeds) end trump_side_net_usd,
               wh.usd premium, wh.taker_usd taker_premium, wh.fills
        from wh join top using (wallet) order by wh."day", top.rk, wh.market_id
    ) to '{TABLES}/pm_whale_2024.parquet' (format parquet)""")
    log("pm_whale_2024 written")


if __name__ == "__main__":
    DER.mkdir(exist_ok=True)
    main()
