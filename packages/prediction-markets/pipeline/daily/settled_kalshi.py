"""Kalshi markets that settled in a window, with their horizon prices, from Kalshi's public API.

  fetch(since, until, data_end, work, log) -> {"markets_kalshi", "horizon_kalshi", "kalshi_candles",
                                               "kalshi_tape_hourly"}: pyarrow tables

Reads nothing local; writes DuckDB spill files under `work` only. Every rule is the laptop builder's own function:
build_markets.category_rows and market_rows (pm_markets_kalshi's columns), horizon.plan_rows (which markets get
horizon rows, and their candle priority) and horizon.horizon_rows (the price at each horizon and its floors). Only
the inputs differ:

- Markets: /markets?status=settled between `since` and `until` (combos excluded), plus the request-for-quote series
  (RFQ_SERIES), which that list leaves out and /events never lists, kept when since < settlement_ts <= until. The
  laptop holds RFQ markets without an event (it found them in the trade tape), so here too they get none. Their events, with every market of each, from /events?status=settled (events with
  a market closing in the window or the two days before) and /events/{ticker} for any event that list misses (one still
  open, or closed earlier). Every other market of a multi-outcome event comes too, settled or not, because the score
  step normalises an event over all its priced markets. Series categories from /series and the exchange-data series
  file, as build_markets reads them.
- The hourly tape: the laptop reduces Kalshi's daily trade files to market-hours; here each hour comes from the
  market's hourly candle (/markets/candlesticks, up to 100 markets and 10,000 candles a call). Contracts match the
  tape exactly; premium is the candle's mean price times its contracts, and Kalshi rounds that mean to 4 decimals,
  so premium and the 24-hour VWAP differ from the tape's by at most about 0.00005 a contract. The candle has no trade
  count: `trades` is null here, and n_trades in the markets table counts traded hours (the plan reads it only as
  more than zero).
- Quotes (bid and ask at a horizon) come from the same candles, but only those the laptop fetched: for plan
  priority 1 to 3 (2026 midterm races; politics, elections, Fed, economy and world with $1,000 or more; culture,
  science and other with $1,000 or more), the candles ending in the two hours up to each planned horizon. Weather, finance, sports and crypto (priorities 4 to 6) were never
  fetched on the laptop, so they keep the 24-hour VWAP here too, and the track records' mix of midpoint and VWAP
  prices holds.
- data_end bounds the plan (no horizon after it) as the newest trade in the data does on the laptop.
"""
from __future__ import annotations

import importlib.util
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pyarrow as pa

KDIR = Path(__file__).resolve().parents[1] / "kalshi"
MAX_QUOTE_PRIORITY = 3  # the laptop's candle fetch covered priorities 1 to 3 (horizon.py fetch 3)
EVENT_LOOKBACK = timedelta(days=2)
CANDLE_CAP = 10_000  # Kalshi's limit on candles per batch call
# the request-for-quote series the laptop holds (every market whose ticker starts KXRFQ, 2026-12-09)
RFQ_SERIES = ["KXRFQRAIN", "KXRFQRAINHOURS", "KXRFQCONCERT", "KXRFQCONCERTC"]
STATS: dict = {}


def _load():
    """kalshi/common, fetch_catalog, build_markets and horizon as private modules: pipeline/kalshi's `common` and
    `horizon` share their names with other folders' modules."""
    saved = {n: sys.modules.pop(n) for n in ("common",) if n in sys.modules}
    path0 = list(sys.path)
    sys.path.insert(0, str(KDIR))
    mods = {}
    try:
        for n in ("common", "fetch_catalog", "build_markets", "horizon"):
            spec = importlib.util.spec_from_file_location(f"kalshi_{n}", KDIR / f"{n}.py")
            m = importlib.util.module_from_spec(spec)
            if n == "common":
                sys.modules["common"] = m
            spec.loader.exec_module(m)
            mods[n] = m
    finally:
        sys.path[:] = path0
        sys.modules.pop("common", None)
        sys.modules.update(saved)
    return mods


def _epoch(d: datetime) -> int:
    return int(d.replace(tzinfo=timezone.utc).timestamp())


def _ts(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None) if s else None


def fetch(since: datetime, until: datetime, data_end: datetime, work: Path, log=print) -> dict[str, pa.Table]:
    t0 = time.time()
    M = _load()
    kc, fc, bm, hz = M["common"], M["fetch_catalog"], M["build_markets"], M["horizon"]
    calls = Counter()

    def get(path, params, cost=50, base=None):
        calls[path.split("?")[0] if not path.startswith("/events/") else "/events/{ticker}"] += 1
        return kc.get_json(path, params, cost=cost, **({"base": base} if base is not None else {}))

    def pages(path, params, key, keep=lambda x: True):
        out, cur = [], None
        while True:
            p = dict(params, **({"cursor": cur} if cur else {}))
            js = get(path, p)
            out += [x for x in js.get(key) or [] if keep(x)]
            cur = js.get("cursor")
            if not cur:
                return out

    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    # ---- markets settled in the window
    settled = pages("/markets", {"status": "settled", "min_settled_ts": _epoch(since), "max_settled_ts": _epoch(until) + 1,
                                 "mve_filter": "exclude", "limit": 1000}, "markets")
    for sr in RFQ_SERIES:
        settled += pages("/markets", {"series_ticker": sr, "status": "settled", "min_settled_ts": _epoch(since),
                                      "max_settled_ts": _epoch(until) + 1, "limit": 1000}, "markets")
    settled = [m for m in settled if (s := _ts(m.get("settlement_ts"))) and since < s <= until]
    # ---- their events, with every market of each
    events = {}
    wanted = {m["event_ticker"] for m in settled}
    for e in pages("/events", {"status": "settled", "min_close_ts": _epoch(since - EVENT_LOOKBACK),
                               "with_nested_markets": "true", "limit": 200}, "events",
                   keep=lambda e: e.get("event_ticker") in wanted):
        events[e["event_ticker"]] = e
    need = sorted({m["event_ticker"] for m in settled if not m["ticker"].startswith("KXRFQ")} - set(events))

    def one_event(tk):
        try:
            js = get(f"/events/{tk}", {"with_nested_markets": "true"})
        except kc.HttpError as err:
            if err.status == 404:
                return None
            raise
        e = js.get("event") or {}
        e["markets"] = js.get("markets") or e.get("markets") or []
        return e

    with ThreadPoolExecutor(3) as ex:
        for e in ex.map(one_event, need):
            if e and e.get("event_ticker"):
                events[e["event_ticker"]] = e
    log(f"kalshi: {len(settled)} markets settled in the window, {len(events)} events ({len(need)} one at a time) "
        f"({round(time.time() - t0)}s)")
    series = get("/series", {}, cost=50).get("series") or []
    exch = get(kc.EXCHANGE + "/series.json", {}, cost=1, base="")

    con = duckdb.connect(config={"memory_limit": "3GB", "threads": 3, "temp_directory": str(work / "tmp"),
                                 "preserve_insertion_order": False})
    con.execute("set TimeZone='UTC'")
    win = {m["ticker"] for m in settled}
    wev = {m["event_ticker"] for m in settled}
    mrows = [fc.mrow(m, "live", now) for m in settled]
    erows = []
    for tk in wev:
        e = events.get(tk)
        if not e:
            continue
        erows.append(fc.erow(e, now))
        mrows += [fc.mrow(m, "live", now) for m in e.get("markets") or []]
    con.register("mk_py", pa.Table.from_pylist(mrows, schema=fc.MSCHEMA))
    con.register("ev_py", pa.Table.from_pylist(erows, schema=fc.ESCHEMA))
    # the newest copy of a market (the event's nested copy and the settled list's can differ in age)
    con.execute("""create temp table mk as select * from mk_py qualify row_number() over (partition by ticker
        order by updated_time desc nulls last, fetched_at desc) = 1""")
    con.execute("""create temp table ev as select * from ev_py qualify row_number() over (partition by event_ticker
        order by last_updated_ts desc nulls last, fetched_at desc) = 1""")
    con.execute("create temp table em as select event_ticker, count(*) n_markets from mk group by 1")
    ev_cats = con.execute("select series_ticker, any_value(category order by event_ticker) from ev group by 1").fetchall()
    con.register("cmap_py", pa.Table.from_pylist(bm.category_rows(series, exch, ev_cats)))
    con.execute("create temp table cmap as select * from cmap_py")
    # the window's markets and the other markets of their multi-outcome events; candles for those that can enter the
    # plan (any trade outside sports and crypto, else premium of $1,000 or more, which needs 1,000 contracts)
    con.register("win_py", pa.table({"ticker": sorted(win)}))
    con.execute(f"""create temp table cand as
        select mk.ticker market_id, try_cast(mk.open_time as timestamptz)::timestamp open_ts,
               least(coalesce(try_cast(mk.close_time as timestamptz)::timestamp, TIMESTAMP '{data_end:%Y-%m-%d %H:%M:%S}'),
                     TIMESTAMP '{data_end:%Y-%m-%d %H:%M:%S}') end_ts
        from mk left join ev on ev.event_ticker = mk.event_ticker
        left join cmap on cmap.series_id = coalesce(ev.series_ticker, split_part(mk.event_ticker, '-', 1))
        left join em on em.event_ticker = mk.event_ticker
        where (mk.ticker in (select ticker from win_py)
               or (coalesce(ev.mutually_exclusive = 'True', false) and coalesce(em.n_markets, 1) > 1))
          and coalesce(try_cast(mk.volume_fp as double), try_cast(mk.volume as double), 0)
              >= case when coalesce(cmap.category, 'other') in ('sports', 'crypto') then 900 else 0.01 end
          and try_cast(mk.open_time as timestamptz) is not null""")
    cand = con.execute("select market_id, epoch(open_ts)::bigint, epoch(end_ts)::bigint from cand where end_ts > open_ts order by 2, 3").fetchall()
    candles = _candles(get, cand, M["horizon"])
    log(f"kalshi: candles for {len(cand)} markets, {len(candles)} hours ({calls['/markets/candlesticks']} batch calls, {round(time.time() - t0)}s)")
    con.register("cd_py", pa.Table.from_pylist(candles, schema=CANDLE_SCHEMA))
    con.execute("create temp table cd as select * from cd_py")
    # the hourly tape, from the candles of hours with trades
    con.execute("""create temp table tape as
        select market_id, to_timestamp(end_ts - 3600)::timestamp hour_ts, null::bigint trades, volume contracts,
               mean * volume premium, mean vwap
        from cd where volume > 0 and mean is not null""")
    con.execute("""create temp table vol as
        select market_id, count(*)::bigint trades, sum(contracts) contracts, sum(premium) premium,
               min(hour_ts) first_trade_ts, max(hour_ts) + interval 1 hour last_trade_ts,
               count(distinct hour_ts::date) trade_days
        from tape group by 1""")
    con.execute("create temp table oil (market_id varchar, oi_last double, oi_last_day date)")
    bm.market_rows(con)
    # the plan over the window's markets and their multi-outcome siblings
    con.execute("drop table mk")
    con.execute(f"""create temp view mk as select {bm.MARKET_COLS} from m2
        where market_id in (select ticker from win_py)
           or (is_multi and event_id in (select event_id from m2 where market_id in (select ticker from win_py)))""")
    horizons(con, hz, data_end)
    out = {
        "markets_kalshi": con.sql(f"select {bm.MARKET_COLS} from mk order by market_id").to_arrow_table(),
        "horizon_kalshi": con.sql("select * from hk order by market_id, horizon").to_arrow_table(),
        "kalshi_candles": con.sql("select * from kc order by market_id, end_ts").to_arrow_table(),
        "kalshi_tape_hourly": con.sql("select * from tape order by market_id, hour_ts").to_arrow_table(),
    }
    STATS.clear()
    STATS.update(seconds=round(time.time() - t0), calls=dict(calls), settled=len(settled), events=len(events),
                 candle_markets=len(cand), plan_markets=con.execute("select count(distinct market_id) from pl").fetchone()[0])
    log(f"kalshi: {STATS}")
    return out


def horizons(con, hz, data_end: datetime) -> None:
    """Temp tables pl (the plan), kc (the candles a quote may come from) and hk (pm_horizon_kalshi's rows), from view
    mk (pm_markets_kalshi's columns), cd (hourly candles over each market's life) and tape (the hourly tape).
    The laptop fetched candles for priority 1 to 3 only, and for a live market only the candles ending in the two
    hours up to each planned horizon (horizon.py fetch_live), so kc keeps exactly those: a horizon the score step
    moves (re-anchored) finds a quote only where the laptop's would."""
    hz.plan_rows(con, f"TIMESTAMP '{data_end:%Y-%m-%d %H:%M:%S}'")
    con.execute("create temp table pl as select * from plan_out")
    con.execute(f"""create temp table kc as
        select distinct cd.market_id, cd.end_ts, cd.bid, cd.ask, cd.price_close, cd.volume
        from cd join (select market_id, (epoch(ts)::bigint // 3600) * 3600 h from pl where priority <= {MAX_QUOTE_PRIORITY}) p
          on p.market_id = cd.market_id and cd.end_ts between p.h - 7200 and p.h""")
    hz.horizon_rows(con, "kc", "tape", buckets=1)


CANDLE_SCHEMA = pa.schema([("market_id", pa.string()), ("end_ts", pa.int64()), ("bid", pa.float64()),
                           ("ask", pa.float64()), ("price_close", pa.float64()), ("volume", pa.float64()),
                           ("mean", pa.float64())])


def _candles(get, cand: list[tuple], hz) -> list[dict]:
    """Hourly candles over each market's life (open to the earlier of its close and data_end), packed into batch
    calls of at most 100 markets and 10,000 candles; a market longer than that alone, in windows."""
    jobs, cur, lo, hi = [], [], None, None
    for mid, o, e in cand:
        s, f = o - 3600, e + 3600
        if (f - s) // 3600 + 1 >= CANDLE_CAP:
            step = (CANDLE_CAP - 10) * 3600
            jobs += [([mid], a, min(a + step, f)) for a in range(s, f, step)]
            continue
        nlo, nhi = (s, f) if lo is None else (min(lo, s), max(hi, f))
        if cur and (len(cur) >= 100 or (len(cur) + 1) * ((nhi - nlo) // 3600 + 1) >= CANDLE_CAP):
            jobs.append((cur, lo, hi))
            cur, nlo, nhi = [], s, f
        cur.append(mid)
        lo, hi = nlo, nhi
    if cur:
        jobs.append((cur, lo, hi))

    def one(job):
        ms, a, b = job
        js = get("/markets/candlesticks", {"market_tickers": ",".join(ms), "start_ts": a, "end_ts": b,
                                            "period_interval": 60})
        rows = []
        for m in js.get("markets") or []:
            cs = m.get("candlesticks") or []
            for c, r in zip(cs, hz._rows(m.get("market_ticker"), cs)):
                r["mean"] = hz._num(c.get("price"), "mean_dollars", "mean")
                rows.append(r)
        return rows

    out = []
    with ThreadPoolExecutor(3) as ex:
        for rows in ex.map(one, jobs):
            out += rows
    seen, uniq = set(), []
    for r in out:
        k = (r["market_id"], r["end_ts"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq
