"""pm_trades_taker_sample: the taker side of trades near each scored horizon, for scored politics,
elections, economy and Fed markets.

The public tape has only the Yes price and no side. Kalshi's trades endpoints carry
taker_outcome_side (which outcome the taker bought) and the price each side paid. For each market
in work/kalshi/horizon/plan.parquet with category politics_us, elections_us, economy or fed and
$10,000+ premium (the sample is bounded by the rate limit), and for each of its h30, h7 and h1 horizons, this takes up to 1,000 trades from the
24 hours before H (the newest first, as the API returns them).

Trades created before the archive cutoff come from /historical/trades (10 tokens a call), later
ones from /markets/trades (50 tokens). One parquet per market under work/kalshi/taker/ is the
checkpoint. `build` writes the table.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, WORK, duck, get_json  # noqa: E402

TK = WORK / "taker"
(TK / "m").mkdir(parents=True, exist_ok=True)
HZ = WORK / "horizon"
CATS = ("politics_us", "elections_us", "economy", "fed")
FIELDS = ["trade_id", "ticker", "created_time", "yes_price_dollars", "no_price_dollars", "count_fp",
          "taker_outcome_side", "taker_book_side", "taker_side", "is_block_trade"]
SCHEMA = pa.schema([(f, pa.string()) for f in FIELDS] + [("horizon", pa.string()), ("window_end", pa.int64()),
                                                          ("endpoint", pa.string())])


def cutoff_ts() -> int:
    js = get_json("/historical/cutoff", {})
    (RAW / "catalog" / "historical_cutoff.json").write_text(json.dumps(js))
    from datetime import datetime
    return int(datetime.fromisoformat(js["trades_created_ts"].replace("Z", "+00:00")).timestamp())


def one(market: str, hs: list[tuple[str, int]], cut: int) -> None:
    dest = TK / "m" / (hashlib.md5(market.encode()).hexdigest() + ".parquet")
    if dest.exists():
        return
    rows = []
    for hz, h in hs:
        lo = h - 86400
        hist = h <= cut
        path, cost = ("/historical/trades", 10) if hist else ("/markets/trades", 50)
        js = get_json(path, {"ticker": market, "min_ts": lo, "max_ts": h, "limit": 1000}, cost=cost)
        for t in js.get("trades") or []:
            r = {f: (None if t.get(f) is None else str(t.get(f))) for f in FIELDS}
            r.update(horizon=hz, window_end=h, endpoint=path)
            rows.append(r)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), dest)


def fetch(threads: int = 3) -> None:
    cut = cutoff_ts()
    con = duck("2GB", 2)
    todo = con.execute(f"""select market_id, list(horizon order by horizon), list(epoch(ts)::bigint order by horizon)
        from '{HZ}/plan.parquet' where category in {CATS} and volume_premium >= 10000
          and horizon in ('h30','h7','h1') group by 1 order by 1""").fetchall()
    print(len(todo), "markets", flush=True)
    log = open(TK / "fetch.jsonl", "a")
    t0 = time.time()

    def run(x):
        m, hz, ts = x
        try:
            one(m, list(zip(hz, ts)), cut)
        except Exception as e:
            return {"market": m, "error": repr(e)[:300], "trace": traceback.format_exc()[-300:]}

    with ThreadPoolExecutor(threads) as ex:
        for i, r in enumerate(ex.map(run, todo)):
            if r:
                log.write(json.dumps(r) + "\n"); log.flush()
            if i % 500 == 0:
                print(i, round(time.time() - t0), flush=True)


def build() -> None:
    con = duck("4GB", 3)
    out = TABLES / "pm_trades_taker_sample.parquet"
    con.execute(f"""copy (
        select 'kalshi' venue, trade_id, ticker market_id, try_cast(created_time as timestamptz)::timestamp created_ts,
               try_cast(yes_price_dollars as double) yes_price, try_cast(no_price_dollars as double) no_price,
               try_cast(count_fp as double) contracts, taker_outcome_side, taker_book_side,
               case taker_outcome_side when 'yes' then try_cast(yes_price_dollars as double)
                                       when 'no' then try_cast(no_price_dollars as double) end taker_price,
               try_cast(count_fp as double) * case taker_outcome_side when 'yes' then try_cast(yes_price_dollars as double)
                                       when 'no' then try_cast(no_price_dollars as double) end taker_premium,
               is_block_trade = 'True' is_block_trade, horizon sample_horizon,
               to_timestamp(window_end)::timestamp sample_window_end, endpoint source_endpoint
        from read_parquet('{TK}/m/*.parquet')
        qualify row_number() over (partition by trade_id order by horizon) = 1
        order by market_id, created_ts, trade_id) to '{out}' (format parquet, compression zstd)""")
    n, nk = con.execute(f"select count(*), count(distinct trade_id) from '{out}'").fetchone()
    assert n == nk
    print(n, con.execute(f"select taker_outcome_side, count(*), sum(taker_premium) from '{out}' group by 1").fetchall())


if __name__ == "__main__":
    {"fetch": fetch, "build": build}[sys.argv[1]]()
