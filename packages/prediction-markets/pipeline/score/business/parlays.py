"""pm_app_parlays: Kalshi combo prices against the product of their legs' prices at the same minute.

Combos and their trades come from the Kalshi builder's sample (pm_combo_trades_kalshi, pm_combo_legs_kalshi). Leg
prices come from Kalshi's 1-minute candles (/markets/candlesticks, batch, 50 tickers a call): the leg's Yes bid/ask
midpoint from the latest candle ending at or before the end of the combo trade's minute, at most 30 minutes old,
1 minus that for a No leg. A combo minute is kept only if every leg has such a midpoint with a spread of 10 cents or
less. One row per combo: the minute with the most contracts (ties: earliest).

  fetch   one call per (hour, chunk of 50 legs); resumable, one Parquet per call under work/score-business/combo_candles
  build   writes pm_app_parlays
"""
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from common import WORK, connect, t, write

CAND = WORK / "combo_candles"
CAND.mkdir(parents=True, exist_ok=True)
SCHEMA = pa.schema([("market_id", pa.string()), ("end_ts", pa.int64()), ("bid", pa.float64()), ("ask", pa.float64()),
                    ("price_close", pa.float64())])


def _num(d, k):
    if not d or d.get(k) is None:
        return None
    try:
        return float(d[k])
    except (TypeError, ValueError):
        return None


def jobs(c):
    rows = c.execute(f"""
      select epoch(date_trunc('hour', tr.created_ts))::bigint h, list(distinct l.leg_market_id order by l.leg_market_id)
      from {t('pm_combo_trades_kalshi')} tr join {t('pm_combo_legs_kalshi')} l using (combo_id)
      group by 1 order by 1""").fetchall()
    out = []
    for h, legs in rows:
        for i in range(0, len(legs), 50):
            out.append((h, legs[i:i + 50]))
    return out


def fetch(c):
    import importlib.util
    spec = importlib.util.spec_from_file_location("kcommon", Path(__file__).resolve().parents[2] / "kalshi" / "common.py")
    kc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kc)
    js = jobs(c)
    print(len(js), "calls")

    def run(job):
        h, legs = job
        name = hashlib.md5((str(h) + ",".join(legs)).encode()).hexdigest()
        f = CAND / f"{name}.parquet"
        if f.exists():
            return 0
        res = kc.get_json("/markets/candlesticks", {"market_tickers": ",".join(legs), "start_ts": h - 1800,
                                                    "end_ts": h + 3600, "period_interval": 1}, cost=50)
        rows = []
        for m in res.get("markets") or []:
            for cd in m.get("candlesticks") or []:
                rows.append({"market_id": m.get("market_ticker"), "end_ts": int(cd["end_period_ts"]),
                             "bid": _num(cd.get("yes_bid"), "close_dollars"),
                             "ask": _num(cd.get("yes_ask"), "close_dollars"),
                             "price_close": _num(cd.get("price"), "close_dollars")})
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), f)
        return len(rows)

    done = 0
    with ThreadPoolExecutor(3) as ex:
        for i, n in enumerate(ex.map(run, js)):
            done += n
            if i % 100 == 0:
                print(i, done, flush=True)
    print("candles", done)


def build(c):
    sql = f"""
    with tr as (
      select combo_id, date_trunc('minute', created_ts) as minute, sum(contracts) contracts,
             sum(contracts * yes_price) / sum(contracts) as combo_price, sum(contracts * yes_price) as premium
      from {t('pm_combo_trades_kalshi')} where contracts > 0 group by all),
    legs as (select combo_id, leg_market_id, side from {t('pm_combo_legs_kalshi')}),
    nlegs as (select combo_id, count(*) n_legs from legs group by 1),
    cand as (select distinct market_id, end_ts, bid, ask from '{CAND}/*.parquet'
             where bid is not null and ask is not null and ask >= bid),
    lp as (  -- each leg's latest quote at or before the end of the trade minute, at most 30 minutes old
      select tr.combo_id, tr.minute, legs.leg_market_id, legs.side,
             arg_max((cand.bid + cand.ask) / 2, cand.end_ts) as mid, arg_max(cand.ask - cand.bid, cand.end_ts) as spread
      from tr join legs using (combo_id)
      left join cand on cand.market_id = legs.leg_market_id
        and cand.end_ts <= epoch(tr.minute)::bigint + 60 and cand.end_ts > epoch(tr.minute)::bigint + 60 - 1800
      group by all),
    agg as (
      select combo_id, minute, count(*) n_legs_seen,
             count(*) filter (where mid is not null and spread <= 0.10) as n_priced,
             product(case when side = 'no' then 1 - mid else mid end) as legs_product
      from lp group by all),
    ok as (
      select tr.*, n.n_legs, agg.legs_product from tr join agg using (combo_id, minute) join nlegs n using (combo_id)
      where agg.n_priced = n.n_legs and agg.n_legs_seen = n.n_legs and agg.legs_product > 0),
    one as (
      select *, row_number() over (partition by combo_id order by contracts desc, minute) rn from ok)
    select combo_id, n_legs::bigint as n_legs, combo_price, legs_product, minute::timestamp as ts, premium,
           contracts, combo_price / legs_product as markup, false as is_sample
    from one where rn = 1
    """
    c.execute(f"create or replace temp table p as {sql}")
    n = c.execute("select count(*) from p").fetchone()[0]
    print("combos priced", n)
    # under the 2,000-row ceiling: keep a deterministic hash sample if needed
    keep = "select * from p" if n <= 2000 else "select * from p order by hash(combo_id) limit 2000"
    write(c, keep, "pm_app_parlays", ["combo_id"], 2000)


if __name__ == "__main__":
    c = connect()
    what = sys.argv[1] if len(sys.argv) > 1 else "build"
    if what == "fetch":
        fetch(c)
    else:
        build(c)
