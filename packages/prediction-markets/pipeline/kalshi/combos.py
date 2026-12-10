"""Kalshi combos (multivariate markets, KXMVE* series): daily totals for every combo collection,
and a sample of settled combos with their legs and trades for the parlay chart.

  combos.py day       pm_combo_day_kalshi from the reduced tape (series and mdsum files)
  combos.py sample    fetch: one page of up to 1,000 settled combos for each day since the archive
                      cutoff (/markets?mve_filter=only&status=settled), then the trades of up to
                      N traded combos per day (default 40)
  combos.py build     pm_combo_sample_kalshi, pm_combo_legs_kalshi, pm_combo_trades_kalshi and
                      pm_combo_vs_legs_kalshi (each combo trade hour against the product of its legs'
                      hourly closes from the tape)
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, WORK, duck, get_json  # noqa: E402

CB = WORK / "combos"
for p in ("pages", "trades"):
    (CB / p).mkdir(parents=True, exist_ok=True)
TAPE = WORK / "tape"


def day_table() -> None:
    con = duck("4GB", 3)
    con.execute(f"""copy (
        with s as (select report_ticker collection, day, sum(trades) trades, sum(contracts) contracts,
                          sum(premium) premium, sum(markets_traded) markets_traded
                   from read_parquet('{TAPE}/series/*.parquet') where is_combo group by all),
             m as (select report_ticker collection, day, sum(markets_listed) markets_listed,
                          sum(markets_active) markets_active, sum(oi_not_final) open_interest
                   from read_parquet('{TAPE}/mdsum/*.parquet') where is_combo group by all)
        select 'kalshi' venue, coalesce(s.collection, m.collection) collection, coalesce(s.day, m.day) as day,
               coalesce(s.trades, 0)::bigint trades, coalesce(s.contracts, 0) notional, coalesce(s.premium, 0) premium,
               coalesce(s.markets_traded, 0)::bigint markets_traded, m.markets_listed, m.markets_active, m.open_interest
        from s full outer join m on m.collection = s.collection and m.day = s.day
        order by day, collection) to '{TABLES}/pm_combo_day_kalshi.parquet' (format parquet, compression zstd)""")
    print(con.execute(f"select count(*), sum(trades), sum(premium) from '{TABLES}/pm_combo_day_kalshi.parquet'").fetchall())


def sample(per_day: int = 40) -> None:
    cut = json.loads((RAW / "catalog" / "historical_cutoff.json").read_text())["market_settled_ts"][:10]
    d0 = dt.date.fromisoformat(cut)
    d1 = dt.date(2026, 12, 8)
    d = d0
    while d <= d1:
        dest = CB / "pages" / f"{d}.json"
        if not dest.exists():
            lo = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
            js = get_json("/markets", {"mve_filter": "only", "status": "settled", "min_close_ts": lo,
                                       "max_close_ts": lo + 86400 - 1, "limit": 1000}, cost=50)
            keep = [{k: m.get(k) for k in ("ticker", "event_ticker", "mve_collection_ticker", "mve_selected_legs",
                                           "result", "settlement_value_dollars", "last_price_dollars", "volume_fp",
                                           "open_time", "close_time", "settlement_ts")}
                    for m in js.get("markets") or []]
            dest.write_text(json.dumps(keep))
        # trades for the most traded combos of the day (ties by ticker)
        ms = json.loads(dest.read_text())
        ms = sorted((m for m in ms if float(m.get("volume_fp") or 0) > 0),
                    key=lambda m: (-float(m["volume_fp"]), m["ticker"]))[:per_day]
        for m in ms:
            tdest = CB / "trades" / f"{m['ticker']}.json"
            if tdest.exists():
                continue
            js = get_json("/markets/trades", {"ticker": m["ticker"], "limit": 1000}, cost=50)
            tdest.write_text(json.dumps(js.get("trades") or []))
        d += dt.timedelta(days=1)
        print(d, flush=True)


def build() -> None:
    con = duck("4GB", 3)
    combos, legs, trades = [], [], []
    for p in sorted((CB / "pages").glob("*.json")):
        for m in json.loads(p.read_text()):
            lg = m.get("mve_selected_legs") or []
            combos.append({"combo_id": m["ticker"], "event_id": m.get("event_ticker"),
                           "collection": m.get("mve_collection_ticker"), "n_legs": len(lg),
                           "result": m.get("result"), "settled_value": m.get("settlement_value_dollars"),
                           "last_price": m.get("last_price_dollars"), "volume_contracts": m.get("volume_fp"),
                           "open_ts": m.get("open_time"), "close_ts": m.get("close_time"),
                           "settled_ts": m.get("settlement_ts"), "sample_day": p.stem})
            for i, l in enumerate(lg):
                legs.append({"combo_id": m["ticker"], "leg_index": i, "leg_market_id": l.get("market_ticker"),
                             "leg_event_id": l.get("event_ticker"), "side": l.get("side")})
    for p in sorted((CB / "trades").glob("*.json")):
        for t in json.loads(p.read_text()):
            trades.append({k: (None if t.get(k) is None else str(t.get(k))) for k in
                           ("trade_id", "ticker", "created_time", "yes_price_dollars", "no_price_dollars", "count_fp",
                            "taker_outcome_side")})
    con.register("c", pa.Table.from_pylist(combos))
    con.register("l", pa.Table.from_pylist(legs))
    con.register("t", pa.Table.from_pylist(trades))
    con.execute(f"""copy (select 'kalshi' venue, combo_id, event_id, collection, n_legs, result,
            try_cast(settled_value as double) settled_value, try_cast(last_price as double) last_price,
            try_cast(volume_contracts as double) volume_contracts, try_cast(open_ts as timestamptz)::timestamp open_ts,
            try_cast(close_ts as timestamptz)::timestamp close_ts, try_cast(settled_ts as timestamptz)::timestamp settled_ts,
            sample_day::date sample_day
        from c qualify row_number() over (partition by combo_id order by sample_day) = 1 order by combo_id)
        to '{TABLES}/pm_combo_sample_kalshi.parquet' (format parquet, compression zstd)""")
    con.execute(f"""copy (select distinct combo_id, leg_index, leg_market_id, leg_event_id, side from l order by 1, 2)
        to '{TABLES}/pm_combo_legs_kalshi.parquet' (format parquet, compression zstd)""")
    con.execute(f"""copy (select distinct trade_id, ticker combo_id, try_cast(created_time as timestamptz)::timestamp created_ts,
            try_cast(yes_price_dollars as double) yes_price, try_cast(count_fp as double) contracts, taker_outcome_side
        from t order by combo_id, created_ts, trade_id)
        to '{TABLES}/pm_combo_trades_kalshi.parquet' (format parquet, compression zstd)""")
    # Combo price per hour against the product of its legs' latest hourly close at or before that hour.
    con.execute(f"""create temp table hl as select market_id, hour_ts, close
        from read_parquet('{TAPE}/hourly/2026-*.parquet') h
        semi join (select distinct leg_market_id from '{TABLES}/pm_combo_legs_kalshi.parquet') x on x.leg_market_id = h.market_id""")
    con.execute(f"""copy (
        with ct as (select combo_id, date_trunc('hour', created_ts) hour_ts, sum(contracts*yes_price)/nullif(sum(contracts),0) combo_vwap,
                           sum(contracts) contracts
                    from '{TABLES}/pm_combo_trades_kalshi.parquet' group by all),
             lg as (select ct.combo_id, ct.hour_ts, l.leg_index, l.side, h.close leg_close
                    from ct join '{TABLES}/pm_combo_legs_kalshi.parquet' l using (combo_id)
                    asof left join hl h on h.market_id = l.leg_market_id and h.hour_ts <= ct.hour_ts)
        select ct.combo_id, ct.hour_ts, ct.combo_vwap, ct.contracts, count(*) n_legs, count(lg.leg_close) n_legs_priced,
               case when count(*) = count(lg.leg_close) then
                 exp(sum(ln(greatest(case when lg.side = 'no' then 1 - lg.leg_close else lg.leg_close end, 1e-9)))) end legs_product
        from ct join lg using (combo_id, hour_ts) group by all order by 1, 2)
        to '{TABLES}/pm_combo_vs_legs_kalshi.parquet' (format parquet, compression zstd)""")
    for t in ("pm_combo_sample_kalshi", "pm_combo_legs_kalshi", "pm_combo_trades_kalshi", "pm_combo_vs_legs_kalshi"):
        print(t, con.execute(f"select count(*) from '{TABLES}/{t}.parquet'").fetchone())


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "day":
        day_table()
    elif cmd == "sample":
        sample(int(sys.argv[2]) if len(sys.argv) > 2 else 40)
    elif cmd == "build":
        build()
