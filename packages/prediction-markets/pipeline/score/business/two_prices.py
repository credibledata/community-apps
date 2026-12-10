"""pm_app_two_prices: Kalshi minus Polymarket on contracts hand-checked as the same (pm_matches.same_contract), at
the same moment.

Polymarket: the CLOB midpoint snapshot at the start of the hour (pm_price_hourly_polymarket.midpoint; markets of
$100,000 or more, in the windows the Polymarket builder fetched). Kalshi: the Yes bid/ask midpoint from Kalshi's
hourly candle ending at that same instant (fetched here: /markets/candlesticks for live-side markets,
/historical/markets/{t}/candlesticks for archived ones; resumable, one Parquet per market under
work/score-business/pair_candles). Kalshi's price is turned to Polymarket's side where Kalshi's No is the match.

One observation per pair per UTC day: the 16:00 UTC hour if both venues have a price then, else the latest hour that
day with both. Kept when both prices are between 5 and 95 cents and Kalshi's spread is 10 cents or less.

Fee band, per observation, in cents: Kalshi's taker fee 0.07 x p x (1 - p), plus Polymarket's taker fee
feeRate x p x (1 - p) from 30 March 2026 on fee-enabled markets (rates from docs.polymarket.com/trading/fees,
read 9 Dec 2026: sports and elections 0.05, other politics and economics 0.01, crypto 0.01, BTC 5 and 15 minute
0.05; markets with another fee type are left out of the band), plus half of Kalshi's spread, plus half a cent for
Polymarket's half-spread (its one-cent tick is the smallest spread; the true spread is not in the history, so this
is a floor). The table repeats the median over observations, rounded to a tenth of a cent.

  fetch | build
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import importlib.util

import pyarrow as pa
import pyarrow.parquet as pq

from common import WORK, connect, t, write

CAND = WORK / "pair_candles"
CAND.mkdir(parents=True, exist_ok=True)
SCHEMA = pa.schema([("market_id", pa.string()), ("end_ts", pa.int64()), ("bid", pa.float64()), ("ask", pa.float64())])


def kc():
    spec = importlib.util.spec_from_file_location("kcommon", Path(__file__).resolve().parents[2] / "kalshi" / "common.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _num(d, k="close_dollars"):
    try:
        return float(d[k]) if d and d.get(k) is not None else None
    except (TypeError, ValueError):
        return None


def plan(c):
    return c.execute(f"""
      with m as (select * from {t('pm_matches')} where same_contract),
      h as (select market_id, min(hour_ts) h0, max(hour_ts) h1 from {t('pm_price_hourly_polymarket')}
            where midpoint between 0.05 and 0.95 and market_id in (select polymarket_market_id from m) group by 1)
      select m.kalshi_market_id, k.catalog_source, epoch(min(h.h0))::bigint, epoch(max(h.h1))::bigint
      from m join h on h.market_id = m.polymarket_market_id
      join {t('pm_markets_kalshi')} k on k.market_id = m.kalshi_market_id
      group by 1, 2 order by 1""").fetchall()


def fetch(c):
    K = kc()
    jobs = plan(c)
    print(len(jobs), "markets")

    def run(job):
        mid, src, s, e = job
        f = CAND / f"{mid}.parquet"
        if f.exists():
            return 0
        rows = []
        a = s - 3600
        while a < e:
            b = min(e + 3600, a + 4500 * 3600)
            try:
                if src == "historical":
                    js = K.get_json(f"/historical/markets/{mid}/candlesticks",
                                    {"start_ts": a, "end_ts": b, "period_interval": 60}, cost=50)
                    cs = js.get("candlesticks") or []
                else:
                    js = K.get_json("/markets/candlesticks", {"market_tickers": mid, "start_ts": a, "end_ts": b,
                                                              "period_interval": 60}, cost=50)
                    cs = (js.get("markets") or [{}])[0].get("candlesticks") or []
            except K.HttpError as ex:
                if ex.status in (400, 404):
                    cs = []
                else:
                    raise
            for cd in cs:
                rows.append({"market_id": mid, "end_ts": int(cd["end_period_ts"]),
                             "bid": _num(cd.get("yes_bid")), "ask": _num(cd.get("yes_ask"))})
            a = b
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), f)
        return len(rows)

    n = 0
    with ThreadPoolExecutor(3) as ex:
        for i, k in enumerate(ex.map(run, jobs)):
            n += k
            if i % 100 == 0:
                print(time.strftime("%H:%M:%S"), i, n, flush=True)
    print("candles", n)


FEE_RATE = """case
  when not coalesce(p.fees_enabled, false) then 0.0
  when p.fee_type like 'sports%' then 0.05
  when p.fee_type = 'politics_elections_fees' then 0.05
  when p.fee_type in ('politics_fees', 'economics_fees') then 0.01
  when p.fee_type = 'crypto_btc_5m_15m_fees' then 0.05
  when p.fee_type like 'crypto%' then 0.01
  when p.fee_type = 'zero_fees' then 0.0
  else null end"""


def build(c):
    c.execute(f"""
    create or replace temp table obs as
    with m as (select * from {t('pm_matches')} where same_contract),
    ph as (select market_id, hour_ts, midpoint from {t('pm_price_hourly_polymarket')}
           where midpoint is not null and market_id in (select polymarket_market_id from m)),
    kc as (select distinct market_id, end_ts, bid, ask from '{CAND}/*.parquet' where bid is not null and ask is not null and ask >= bid and ask > 0),
    j as (
      select m.match_id, m.family, m.kalshi_side, ph.hour_ts,
             case when m.kalshi_side = 'no' then 1 - (kc.bid + kc.ask) / 2 else (kc.bid + kc.ask) / 2 end as k_price,
             kc.ask - kc.bid as k_spread, ph.midpoint as p_price, m.polymarket_market_id
      from m join ph on ph.market_id = m.polymarket_market_id
      join kc on kc.market_id = m.kalshi_market_id and kc.end_ts = epoch(ph.hour_ts)::bigint),
    ok as (select * from j where k_price between 0.05 and 0.95 and p_price between 0.05 and 0.95 and k_spread <= 0.10),
    pick as (select *, row_number() over (partition by match_id, hour_ts::date
                     order by (hour(hour_ts) = 16) desc, hour_ts desc) rn from ok)
    select pick.*, (k_price - p_price) * 100 as gap_cents,
           100 * (0.07 * k_price * (1 - k_price)
                  + case when hour_ts >= timestamp '2026-03-30' then {FEE_RATE} else 0.0 end * p_price * (1 - p_price)
                  + k_spread / 2 + 0.005) as band_cents
    from pick join {t('pm_markets_polymarket')} p on p.market_id = pick.polymarket_market_id
    where rn = 1""")
    c.sql("""select family, count(*) n, count(distinct match_id) pairs, round(median(abs(gap_cents)), 2) med_abs_gap,
               round(avg((abs(gap_cents) <= band_cents)::int), 3) inside_own_band, round(median(band_cents), 2) med_band
             from obs group by rollup(family) order by 1""").show()
    band = c.execute("select round(median(band_cents), 1) from obs where band_cents is not null").fetchone()[0]
    print("fee band cents", band)
    sql = f"""
    with b as (select greatest(-20, least(19, floor(gap_cents)))::double as gap_lo, match_id from obs),
    grid as (select (i - 20)::double as gap_lo from range(40) r(i))
    select grid.gap_lo, count(b.gap_lo)::bigint as n_pairs,
           (select count(distinct match_id) from obs)::bigint as n_contracts,
           count(distinct b.match_id)::bigint as n_contracts_in_bin, {band}::double as fee_band_cents,
           (grid.gap_lo >= -{band} and grid.gap_lo + 1 <= {band}) as inside_fee_band, false as is_sample
    from grid left join b using (gap_lo) group by all"""
    write(c, sql, "pm_app_two_prices", ["gap_lo"], 50)
    c.sql(f"""select count(*) n, round(avg((abs(gap_cents) < {band})::int), 3) share_inside_band,
               round(median(abs(gap_cents)), 2) median_abs_gap, round(quantile_cont(abs(gap_cents), 0.9), 2) p90_abs_gap,
               round(avg(gap_cents), 2) mean_gap, count(distinct match_id) pairs from obs""").show()


if __name__ == "__main__":
    c = connect()
    (fetch if (sys.argv[1:] or ["build"])[0] == "fetch" else build)(c)
