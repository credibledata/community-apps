"""Horizon prices for Kalshi markets.

  horizon.py plan      writes work/kalshi/horizon/plan.parquet: market x horizon x H for the chosen markets,
                       with a fetch priority (1 = midterm races, 2 = other non-sports/crypto with $1,000+,
                       3 = sports and crypto with $10,000+, sampled evenly by month)
  horizon.py fetch [max_priority]
                       fetches the hourly candle ending at or before each H. Live markets: the batch
                       endpoint, up to 100 markets sharing an H per call. Archived markets: one call per
                       market covering its horizons. Checkpoint: one parquet per unit of work under
                       work/kalshi/horizon/candles/, so a stopped run resumes.
  horizon.py build     writes pm_horizon_kalshi from the plan, the candles and the hourly tape.

plan_rows and horizon_rows hold the rules, over inputs passed in as relations; the daily refresh
(pipeline/daily/settled_kalshi.py) calls them on the same shapes built from Kalshi's API.

Horizons, per DESIGN.md: h180, h90, h30, h7, h1 = scheduled close minus 180, 90, 30, 7, 1 days; open_plus_7 = open + 7 days;
last = the last moment the market was open (the earlier of the scheduled and the actual close).
A market is scored at a horizon only if it was open then (open_ts <= H < close_ts), so the plan
keeps only those rows.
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
from common import TABLES, WORK, HttpError, duck, get_json  # noqa: E402

HZ = WORK / "horizon"
CANDLES = HZ / "candles"
for p in (HZ, CANDLES, HZ / "log"):
    p.mkdir(parents=True, exist_ok=True)
TAPE = WORK / "tape"
MIDTERM_SERIES = r"^(KX)?(SENATE|HOUSE|GOV)"  # race-level 2026 Senate, House and governor series


def plan() -> None:
    con = duck("4GB", 3)
    con.execute(f"create temp view mk as select * from read_parquet('{TABLES}/pm_markets_kalshi.parquet')")
    plan_rows(con, "(select max(last_trade_ts) from mk)")
    con.execute(f"copy (select * from plan_out order by market_id, horizon) to '{HZ}/plan.parquet' (format parquet)")
    print(con.execute(f"""select priority, count(distinct market_id), count(*) from '{HZ}/plan.parquet'
        group by 1 order by 1""").fetchall())


def plan_rows(con, through: str) -> None:
    """Temp table plan_out: market x horizon with its fetch priority, for the markets in view mk (pm_markets_kalshi's
    columns), horizons no later than the SQL expression `through` (the newest trade in the data)."""
    # Which markets get horizon rows at all: every traded non-sports, non-crypto market (thin ones are kept
    # and flagged), sports and crypto with $1,000+ premium, and every 2026 midterm race market.
    con.execute(f"""create temp table sel as
        select *, (series_id similar to '{MIDTERM_SERIES}.*' and category = 'elections_us'
                   and scheduled_close_ts between TIMESTAMP '2026-10-01' and TIMESTAMP '2027-01-31') is_midterm
        from mk
        where not is_combo and open_ts is not null and scheduled_close_ts is not null
          and ((category not in ('sports', 'crypto') and n_trades > 0)
               or volume_premium >= 1000
               or (series_id similar to '{MIDTERM_SERIES}.*' and category = 'elections_us'
                   and scheduled_close_ts between TIMESTAMP '2026-10-01' and TIMESTAMP '2027-01-31'))""")
    con.execute(f"""create temp table hz as
        with h as (
          select market_id, 'h180' horizon, scheduled_close_ts - interval 180 day ts from sel union all
          select market_id, 'h90', scheduled_close_ts - interval 90 day from sel union all
          select market_id, 'h30', scheduled_close_ts - interval 30 day from sel union all
          select market_id, 'h7', scheduled_close_ts - interval 7 day from sel union all
          select market_id, 'h1', scheduled_close_ts - interval 1 day from sel union all
          select market_id, 'open_plus_7', open_ts + interval 7 day from sel union all
          select market_id, 'last', least(scheduled_close_ts, coalesce(close_ts, scheduled_close_ts)) - interval 1 second from sel)
        select h.*, s.category, s.catalog_source, s.series_id, s.volume_premium, s.is_midterm, s.close_ts, s.open_ts,
               s.scheduled_close_ts, s.status
        from h join sel s using (market_id)
        where h.ts >= s.open_ts and h.ts < coalesce(s.close_ts, s.scheduled_close_ts)
          and h.ts <= {through}""")
    # Fetch priority. Sports and crypto $10,000+ get a stable pseudo-random rank within each close month,
    # so a partial run is an even sample by month.
    con.execute("""create temp table plan_out as
        select hz.*,
          case when is_midterm then 1
               when category not in ('sports', 'crypto') and volume_premium >= 1000 then
                    case when category in ('politics_us','elections_us','fed','economy','world') then 2
                         when category in ('culture','science_tech','other') then 3
                         when category = 'weather_climate' then 4 else 5 end
               when category in ('sports', 'crypto') and volume_premium >= 10000 then 6
               else null end priority,
          row_number() over (partition by category, date_trunc('month', scheduled_close_ts)
                             order by hash(market_id), market_id) month_rank
        from hz""")


def _num(d: dict | None, *keys):
    if not d:
        return None
    for k in keys:
        v = d.get(k)
        if v is not None:
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
    return None


def _rows(market: str, candles: list[dict]) -> list[dict]:
    out = []
    for c in candles or []:
        out.append({
            "market_id": market,
            "end_ts": int(c["end_period_ts"]),
            "bid": _num(c.get("yes_bid"), "close_dollars", "close"),
            "ask": _num(c.get("yes_ask"), "close_dollars", "close"),
            "price_close": _num(c.get("price"), "close_dollars", "close"),
            "volume": _num(c, "volume_fp", "volume"),
        })
    return out


SCHEMA = pa.schema([("market_id", pa.string()), ("end_ts", pa.int64()), ("bid", pa.float64()), ("ask", pa.float64()),
                    ("price_close", pa.float64()), ("volume", pa.float64())])


def _write(name: str, rows: list[dict]) -> None:
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), CANDLES / f"{name}.parquet")


def fetch_hist(market: str, hs: list[int]) -> None:
    name = "m_" + hashlib.md5(market.encode()).hexdigest()
    if (CANDLES / f"{name}.parquet").exists():
        return
    hs = sorted(hs)
    groups, cur = [], [hs[0]]
    for h in hs[1:]:
        if (h - cur[0]) / 3600 > 4900:
            groups.append(cur)
            cur = [h]
        else:
            cur.append(h)
    groups.append(cur)
    rows = []
    for g in groups:
        try:
            js = get_json(f"/historical/markets/{market}/candlesticks",
                          {"start_ts": g[0] - 2 * 3600, "end_ts": g[-1], "period_interval": 60}, cost=50)
        except HttpError as e:
            if e.status in (400, 404):
                js = {"candlesticks": []}
            else:
                raise
        rows += _rows(market, js.get("candlesticks"))
    _write(name, rows)


def fetch_live(h: int, markets: list[str]) -> None:
    name = "b_" + hashlib.md5((str(h) + ",".join(markets)).encode()).hexdigest()
    if (CANDLES / f"{name}.parquet").exists():
        return
    js = get_json("/markets/candlesticks", {"market_tickers": ",".join(markets), "start_ts": h - 2 * 3600,
                                            "end_ts": h, "period_interval": 60}, cost=50)
    rows = []
    for m in js.get("markets") or []:
        rows += _rows(m.get("market_ticker"), m.get("candlesticks"))
    _write(name, rows)


def fetch(max_priority: int, threads: int = 3, sports_crypto_per_month: int | None = None, which: str = "both") -> None:
    con = duck("2GB", 2)
    cond = f"priority <= {max_priority}"
    if sports_crypto_per_month:
        cond += f" and (priority < 6 or month_rank <= {sports_crypto_per_month})"
    # H rounded down to the hour: the candle ending at or before H is the quote at H.
    con.execute(f"""create temp table p as select market_id, catalog_source,
        (epoch(ts)::bigint // 3600) * 3600 h, min(priority) pr, max(volume_premium) prem
        from '{HZ}/plan.parquet' where {cond} group by all""")
    hist = con.execute("""select market_id, list(distinct h order by h), min(pr), max(prem) from p where catalog_source <> 'live'
        group by 1 order by 3, 4 desc, 1""").fetchall()
    live = con.execute("""select h, list(distinct market_id order by market_id), min(pr), max(prem) from p where catalog_source = 'live'
        group by 1 order by 3, 4 desc, 1""").fetchall()
    jobs = []
    if which == "hist":
        live = []
    if which == "live":
        hist = []
    for h, ms, pr, prem in live:
        for i in range(0, len(ms), 100):
            jobs.append((pr, -prem, "live", h, ms[i:i + 100]))
    for m, hs, pr, prem in hist:
        jobs.append((pr, -prem, "hist", m, hs))
    # live batches first within a priority (cheap: up to 100 markets a call), then archived markets by premium
    jobs.sort(key=lambda j: (j[0], j[2] != "live", j[1]))
    jobs = [(j[0], j[2], j[3], j[4]) for j in jobs]
    print(f"{len(jobs)} jobs ({len(live)} live H groups, {len(hist)} archived markets)", flush=True)
    log = open(HZ / "log" / "fetch.jsonl", "a")
    t0 = time.time()

    def run(j):
        try:
            if j[1] == "live":
                fetch_live(j[2], j[3])
            else:
                fetch_hist(j[2], j[3])
            return None
        except Exception as e:
            return {"job": [j[0], j[1], str(j[2])[:60]], "error": repr(e)[:300], "trace": traceback.format_exc()[-400:]}

    with ThreadPoolExecutor(threads) as ex:
        for i, r in enumerate(ex.map(run, jobs)):
            if r:
                log.write(json.dumps(r) + "\n"); log.flush()
            if i % 1000 == 0:
                print(i, round(time.time() - t0), flush=True)
    print("fetch done", len(jobs), round(time.time() - t0))


def build() -> None:
    con = duck("4GB", 3)
    con.execute(f"create temp table pl as select * from '{HZ}/plan.parquet'")
    horizon_rows(con, f"read_parquet('{CANDLES}/*.parquet')", f"read_parquet('{TAPE}/hourly/*.parquet')")
    out = TABLES / "pm_horizon_kalshi.parquet"
    con.execute(f"copy (select * from hk order by market_id, horizon) to '{out}' (format parquet, compression zstd)")
    n, nk = con.execute(f"select count(*), count(distinct (market_id, horizon)) from '{out}'").fetchone()
    assert n == nk, (n, nk)
    print(con.execute(f"select horizon, price_basis, count(*), count(*) filter (where is_thin) from '{out}' group by all order by all").fetchall())


def horizon_rows(con, candles: str, tape_hourly: str, buckets: int = 8) -> None:
    """Temp table hk (pm_horizon_kalshi's rows) for the plan in temp table pl, from the hourly candles (market_id,
    end_ts in epoch seconds, bid, ask, price_close) and the hourly tape (market_id, hour_ts, trades, contracts,
    premium), the tape in hash buckets to bound memory."""
    con.execute(f"""create temp table c as
        select market_id, to_timestamp(end_ts)::timestamp end_ts, bid, ask, price_close
        from {candles} where bid is not null and ask is not null
        qualify row_number() over (partition by market_id, end_ts order by bid, ask) = 1""")
    # Quote at H: the hourly candle whose end is at or before H (H rounded down to the hour), at most 2 hours old.
    con.execute("""create temp table q as
        select pl.market_id, pl.horizon, c.end_ts quote_ts, c.bid, c.ask
        from pl asof join c on c.market_id = pl.market_id and c.end_ts <= date_trunc('hour', pl.ts)
        where c.end_ts >= date_trunc('hour', pl.ts) - interval 2 hour""")
    # Cumulative premium and trades from the hourly tape, by hash bucket to bound memory.
    parts = []
    for b in range(buckets):
        con.execute(f"""create or replace temp table hb as
            select market_id, hour_ts + interval 1 hour hour_end, sum(trades) trades, sum(contracts) contracts,
                   sum(premium) premium
            from {tape_hourly} h semi join (select distinct market_id from pl) s using (market_id)
            where hash(market_id) % {buckets} = {b} group by all""")
        con.execute("""create or replace temp table cum as
            select market_id, hour_end,
                   sum(premium) over w cum_premium, sum(trades) over w cum_trades, sum(contracts) over w cum_contracts
            from hb window w as (partition by market_id order by hour_end rows unbounded preceding)""")
        # Materialise each side first: the same ASOF joins written as CTEs planned badly and ran for many minutes.
        con.execute(f"create or replace temp table p as select market_id, horizon, ts from pl where hash(market_id) % {buckets} = {b}")
        con.execute("""create or replace temp table a as select p.*, c.cum_premium, c.cum_trades, c.cum_contracts
            from p asof left join cum c on c.market_id = p.market_id and c.hour_end <= p.ts""")
        con.execute("""create or replace temp table p24 as select market_id, horizon, ts - interval 24 hour ts24 from p""")
        con.execute("""create or replace temp table b24 as select p24.market_id, p24.horizon, c.cum_premium cp24, c.cum_contracts cc24
            from p24 asof left join cum c on c.market_id = p24.market_id and c.hour_end <= p24.ts24""")
        con.execute(f"""create or replace temp table part{b} as
            select a.market_id, a.horizon, coalesce(a.cum_premium, 0) premium_to_date,
                   coalesce(a.cum_trades, 0)::bigint trades_to_date, coalesce(a.cum_contracts, 0) contracts_to_date,
                   (coalesce(a.cum_premium,0) - coalesce(b24.cp24,0)) / nullif(coalesce(a.cum_contracts,0) - coalesce(b24.cc24,0), 0) vwap_24h,
                   coalesce(a.cum_contracts,0) - coalesce(b24.cc24,0) contracts_24h
            from a join b24 using (market_id, horizon)""")
        parts.append(f"part{b}")
    con.execute("create temp table agg as " + " union all ".join(f"select * from {p}" for p in parts))
    con.execute("""create temp table hk as
        select 'kalshi' venue, pl.market_id, pl.horizon, pl.ts, pl.category,
               case when q.bid is not null then (q.bid + q.ask) / 2 when a.contracts_24h > 0 then a.vwap_24h end price,
               case when q.bid is not null then 'midpoint' when a.contracts_24h > 0 then 'vwap_24h' else 'none' end price_basis,
               q.ask - q.bid spread, q.bid, q.ask, q.quote_ts, a.vwap_24h, a.contracts_24h,
               a.premium_to_date, a.trades_to_date, a.contracts_to_date,
               (a.premium_to_date < 1000 or coalesce(q.ask - q.bid, 0) > 0.10
                 or (q.bid is null and coalesce(a.contracts_24h, 0) = 0)) is_thin,
               concat_ws(',', case when a.premium_to_date < 1000 then 'premium_under_1000' end,
                              case when q.ask - q.bid > 0.10 then 'spread_over_10c' end,
                              case when q.bid is null and coalesce(a.contracts_24h, 0) = 0 then 'no_price' end) thin_reason,
               date_diff('second', pl.ts, pl.scheduled_close_ts) / 86400.0 days_to_scheduled_close,
               pl.is_midterm, pl.priority fetch_priority
        from pl left join q using (market_id, horizon) left join agg a using (market_id, horizon)""")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "plan":
        plan()
    elif cmd == "fetch":
        fetch(int(sys.argv[2]) if len(sys.argv) > 2 else 5,
              sports_crypto_per_month=int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "0" else None,
              which=sys.argv[4] if len(sys.argv) > 4 else "both")
    elif cmd == "build":
        build()
