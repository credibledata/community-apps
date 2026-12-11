"""One streaming pass over the SII-WANGZJ trades.parquet on Hugging Face, read remotely by column and row group.

trades.parquet has one row per maker fill (the taker-order summary events are dropped), so each row counts a
matched trade once: summing it is taker-side volume. Nothing of the file is stored; each window of whole UTC days
is read with a timestamp filter (DuckDB prunes row groups by their min/max) and reduced to:

  mh/ market x hour: fills, notional (tokens), premium (USDC in the fill), taker premium, YES-side VWAP parts,
      open/high/low/close YES price, net taker YES tokens.
  md/ market x day: wallets, top wallet participation, self-fill and round-trip pair volume (the wash screen).
  wd/ wallet (hashed) x day: participation, flagged volume, fills. Hashed, never an address.
  wh/ wallet x market x day for the 2024 presidential winner and popular-vote markets (net YES buys).

Usage: dump_pass.py <start YYYY-MM-DD> <end YYYY-MM-DD exclusive>
Checkpoint: data-local/work/polymarket/dump/done/<window start>.
"""
import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, duck, log

U = "hf://datasets/SII-WANGZJ/Polymarket_data/trades.parquet"
OUT = WORK / "dump"
for k in ("mh", "md", "wd", "wh", "done"):
    (OUT / k).mkdir(parents=True, exist_ok=True)

# Wash screen thresholds
PAIR_MATCHED_BACK = 0.90  # a pair's fills with each other in a market-day net to at most 10% of their gross
WALLET_FLAT = 0.10  # and each of the two wallets is itself flat in that market-day: |net| <= 10% of gross
PAIR_MIN_FILLS = 2

# 2024 presidential winner (event 903193) and popular-vote (event 903216) markets, from Gamma
WHALE_MARKETS = [
    "253591", "253592", "253593", "253594", "253595", "253596", "253597", "253598", "253609", "253610", "253634",
    "253635", "253639", "253640", "253641", "253642", "253643",
    "253706", "253722", "253723", "253724", "253725", "253726", "253727", "253728", "253729", "253730", "253731",
    "253732", "253733", "253734", "253735", "253736", "253737",
]
TARGET_ROWS = 6_000_000


# One row per maker fill in table f (ts, ord, market_id, maker, taker, price, usd, tok, tby, tbuy, yp) to market-hours.
# The daily refresh builds f from Data API maker fills and runs the same two statements.
FX = """create or replace temp view fx as
        select *, (ts // 86400) dnum, case when tby then tok else -tok end sgn,
               case when tbuy then usd else tok - usd end tprem
        from f"""
MH = """
        select market_id, to_timestamp((ts // 3600) * 3600)::timestamp hour_ts,
               count(*)::bigint fills, sum(tok) notional, sum(usd) premium, sum(tprem) taker_premium,
               sum(yp * tok) yes_px_tok, min(yp) yes_low, max(yp) yes_high,
               arg_min(yp, ord) yes_open, arg_max(yp, ord) yes_close,
               sum(sgn) net_taker_yes_tok, sum(case when tby then usd else 0 end) taker_buy_yes_usd,
               count(distinct taker)::bigint takers
        from fx group by all order by market_id, hour_ts"""


def windows(start, end):
    rgs = json.load(open(WORK / "trades_rowgroups.json"))
    per_day = {}
    for _, n, a, b, _ in rgs:
        da, db = a // 86400, b // 86400
        span = db - da + 1
        for d in range(da, db + 1):
            per_day[d] = per_day.get(d, 0) + n / span
    d0 = (dt.date.fromisoformat(start) - dt.date(1970, 1, 1)).days
    d1 = (dt.date.fromisoformat(end) - dt.date(1970, 1, 1)).days
    out, cur, acc = [], d0, 0
    for d in range(d0, d1):
        r = per_day.get(d, 0)
        if d > cur and acc + r > TARGET_ROWS:
            out.append((cur, d))
            cur, acc = d, 0
        acc += r
    if cur < d1:
        out.append((cur, d1))
    return out


def run_window(c, d0, d1):
    a, b = d0 * 86400, d1 * 86400
    tag = dt.date.fromordinal(dt.date(1970, 1, 1).toordinal() + d0).isoformat()
    if (OUT / "done" / tag).exists():
        return None
    t = time.time()
    c.execute("drop table if exists f")
    c.execute(f"""
        create temp table f as
        select timestamp::bigint ts, block_number::bigint * 100000 + log_index::bigint ord,
               market_id, maker, taker, price, usd_amount usd, token_amount tok,
               (taker_direction = 'BUY') = (nonusdc_side = 'token1') tby, taker_direction = 'BUY' tbuy,
               case when nonusdc_side = 'token1' then price else 1 - price end yp
        from read_parquet('{U}') where timestamp >= {a} and timestamp < {b}""")
    n = c.execute("select count(*) from f").fetchone()[0]
    t_read = time.time() - t
    c.execute(FX)
    mh = OUT / "mh" / f"{tag}.parquet"
    c.execute(f"copy ({MH}) to '{mh}' (format parquet, compression zstd)")
    # wallet participation per market-day (both roles; a self-fill counts once and nets to zero)
    c.execute("""create or replace temp table w as
        select dnum, market_id, wallet, sum(usd) usd, sum(tok) gross_tok, sum(s) net_tok, count(*)::bigint n,
               sum(tk_usd) taker_usd
        from (select dnum, market_id, taker wallet, usd, tok, case when maker = taker then 0 else sgn end s, usd tk_usd from fx
              union all
              select dnum, market_id, maker, usd, tok, -sgn, 0 from fx where maker <> taker)
        group by all""")
    c.execute(f"""create or replace temp table p as
        select dnum, market_id, least(maker, taker) wa, greatest(maker, taker) wb,
               sum(tok) g, sum(case when taker < maker then sgn else -sgn end) net_a, sum(usd) usd, count(*)::bigint n
        from fx where maker <> taker group by all
        having count(*) >= {PAIR_MIN_FILLS} and abs(sum(case when taker < maker then sgn else -sgn end)) <= {1 - PAIR_MATCHED_BACK} * sum(tok)""")
    c.execute(f"""create or replace temp table pf as
        select p.* from p
        join w a on a.dnum = p.dnum and a.market_id = p.market_id and a.wallet = p.wa
        join w b on b.dnum = p.dnum and b.market_id = p.market_id and b.wallet = p.wb
        where abs(a.net_tok) <= {WALLET_FLAT} * a.gross_tok and abs(b.net_tok) <= {WALLET_FLAT} * b.gross_tok""")
    c.execute("""create or replace temp table sf as
        select dnum, market_id, taker wallet, sum(usd) usd, sum(tok) tok, count(*)::bigint n from fx where maker = taker group by all""")
    md = OUT / "md" / f"{tag}.parquet"
    c.execute(f"""copy (
        with base as (select dnum, market_id, sum(usd) premium, sum(tok) notional, count(*)::bigint fills,
                             count(distinct taker)::bigint takers from fx group by all),
             ww as (select dnum, market_id, count(*)::bigint wallets, max(usd) top_wallet_usd from w group by all),
             pp as (select dnum, market_id, sum(usd) pair_usd, sum(g) pair_tok, count(*)::bigint pairs, sum(n)::bigint pair_fills
                    from pf group by all),
             ss as (select dnum, market_id, sum(usd) self_usd, sum(tok) self_tok, sum(n)::bigint self_fills from sf group by all),
             fw as (select dnum, market_id, count(distinct wallet)::bigint flagged_wallets from
                      (select dnum, market_id, wa wallet from pf union all select dnum, market_id, wb from pf
                       union all select dnum, market_id, wallet from sf) group by all)
        select to_timestamp(base.dnum * 86400)::date as "day", base.market_id, base.fills, base.notional, base.premium,
               base.takers, ww.wallets, ww.top_wallet_usd,
               coalesce(pp.pair_usd, 0) pair_wash_usd, coalesce(pp.pair_tok, 0) pair_wash_tok,
               coalesce(pp.pairs, 0) wash_pairs, coalesce(pp.pair_fills, 0) pair_wash_fills,
               coalesce(ss.self_usd, 0) self_usd, coalesce(ss.self_tok, 0) self_tok, coalesce(ss.self_fills, 0) self_fills,
               coalesce(fw.flagged_wallets, 0) flagged_wallets
        from base join ww using (dnum, market_id)
        left join pp using (dnum, market_id) left join ss using (dnum, market_id) left join fw using (dnum, market_id)
        order by "day", market_id
    ) to '{md}' (format parquet, compression zstd)""")
    wd = OUT / "wd" / f"{tag}.parquet"
    c.execute(f"""copy (
        with fl as (select dnum, wallet, sum(usd) fusd from
                      (select dnum, wa wallet, usd from pf union all select dnum, wb, usd from pf
                       union all select dnum, wallet, usd from sf) group by all)
        select to_timestamp(w.dnum * 86400)::date as "day", hash(w.wallet) wallet_h,
               sum(w.usd) usd, sum(w.taker_usd) taker_usd, sum(w.n)::bigint fills, count(*)::bigint markets,
               coalesce(max(fl.fusd), 0) flagged_usd
        from w left join fl on fl.dnum = w.dnum and fl.wallet = w.wallet
        group by all order by "day", wallet_h
    ) to '{wd}' (format parquet, compression zstd)""")
    ids = ",".join(f"'{m}'" for m in WHALE_MARKETS)
    wh = OUT / "wh" / f"{tag}.parquet"
    c.execute(f"""copy (
        select to_timestamp(dnum * 86400)::date as "day", market_id, wallet,
               sum(case when s > 0 then s else 0 end) buy_yes_tok, sum(case when s < 0 then -s else 0 end) sell_yes_tok,
               sum(case when s > 0 then s * yp else 0 end) buy_yes_cost, sum(case when s < 0 then -s * yp else 0 end) sell_yes_proceeds,
               sum(usd) usd, sum(case when role = 'taker' then usd else 0 end) taker_usd, count(*)::bigint fills
        from (select dnum, market_id, taker wallet, sgn s, yp, usd, 'taker' role from fx where market_id in ({ids}) and maker <> taker
              union all
              select dnum, market_id, maker, -sgn, yp, usd, 'maker' from fx where market_id in ({ids}) and maker <> taker)
        group by all order by "day", market_id, wallet
    ) to '{wh}' (format parquet, compression zstd)""")
    (OUT / "done" / tag).write_text(json.dumps({"rows": n, "a": a, "b": b, "read_s": round(t_read, 1),
                                                "total_s": round(time.time() - t, 1)}))
    return n, t_read, time.time() - t


def main():
    start, end = sys.argv[1], sys.argv[2]
    c = duck(threads=3, mem="4GB")
    c.execute("install httpfs; load httpfs")
    c.execute("set enable_http_metadata_cache=true")
    c.execute("set parquet_metadata_cache=true")
    c.execute("set http_retries=8")
    c.execute("set http_retry_wait_ms=2000")
    c.execute("set http_timeout=120000")
    for d0, d1 in windows(start, end):
        for attempt in range(5):
            try:
                r = run_window(c, d0, d1)
                break
            except Exception as e:  # network hiccup: retry the window from scratch
                log(f"window {d0} attempt {attempt} failed: {e!r}"[:400])
                time.sleep(30 * (attempt + 1))
        else:
            raise SystemExit(f"window {d0} failed 5 times")
        if r:
            log(f"window {dt.date(1970,1,1) + dt.timedelta(d0)}..{dt.date(1970,1,1) + dt.timedelta(d1)} rows {r[0]} read {r[1]:.0f}s total {r[2]:.0f}s")
    log("done")


if __name__ == "__main__":
    main()
