"""Polymarket markets that settled in a window, with their horizon prices, from the venue's public APIs.

  fetch(since, until, data_end, work, log) -> {"markets_polymarket", "horizon_polymarket",
                                               "price_hourly_polymarket", "price_daily_polymarket"}

Reads nothing local. Writes nothing outside `work` (DuckDB spill files). Every rule is the laptop builder's own
function in pipeline/polymarket, called on tables built from the APIs instead of the local work files:

- Markets: Gamma /markets/keyset, newest close first, back to `since`; a market is in the window when
  since < settled_ts <= until (settled_ts is Gamma's closedTime, as in pm_markets_polymarket). Every other market of
  a multi-outcome event in the window comes too (settled or not), because the score step normalises an event over
  all its priced markets. Columns: build_markets.markets, with resolution checks from Data API /v2/resolutions
  (resolutions.CONDITIONS and ask).
- Fills: the laptop's on-chain dump ends 2026-10-04. For markets created before then, every maker fill before the
  cutoff comes from Data API /v2/trades (all rows minus taker rows: one row per maker fill, the dump's grain) and is
  reduced by dump_pass's own statements; answer time and totals by derive_dump.market_facts. After the cutoff only
  the laptop's gap markets have fills (gap_trades.targets_sql: US politics, elections, Fed and economy with
  $100,000 or more, world, culture, tech and finance with $1,000,000 or more), reduced by gap_trades.taker_hours.
- CLOB midpoints: plan_prices' plan. Tier 1 (not sports, crypto or weather) in full; tier 2 (weather) not
  fetched, as on the laptop; tier 3 (sports and crypto): the laptop took the 400 largest per month of scheduled
  close among the markets its sweep saw, a rank that needs the whole month. A market the laptop's sweep could have
  seen (created before SWEEP_SEEN) is decided as the laptop decided: volume at or above its month's 400th largest
  (SPORTS_CRYPTO_CUT), or any volume in a month that had fewer than 400. A market created later qualifies at the
  median of the complete 2026 months' cuts, about 400 a month. Plus tail_hourly's three-day hourly tail. Fetched
  with clob_prices.series and tail_hourly.one (now Data API /v2/prices-history, which keeps hourly buckets for
  about 90 days: older horizons fall back to the daily snapshot).
- Tables: build_prices' daily, hourly and horizon rules, with `thru` = data_end.

Not reproduced: wash premium per market (needs every wallet's fills; null here), and the open and close price of a
market-hour before the cutoff (the API has no log index to order fills within a second; not used in scoring).
"""
from __future__ import annotations

import importlib
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import duckdb
import pyarrow as pa

PKG = Path(__file__).resolve().parents[2]
PM = PKG / "pipeline" / "polymarket"
CUT = 1791158400  # 2026-10-05 00:00:00 UTC, the first instant the on-chain dump does not cover
MAX_TRADE_PAGES = 1500
# 400th largest Gamma volume among sports and crypto markets per month of scheduled close (None: no end date), for
# the months where the laptop's plan (work/polymarket/clob/plan.parquet, 2026-12-09) held 400; other months held
# fewer and the laptop took every one.
SPORTS_CRYPTO_CUT = {
    "2024-09": 20716.042526, "2024-10": 21920.513213, "2024-11": 46838.247688, "2024-12": 199098.774262,
    "2025-01": 285257.256058, "2025-02": 151168.132271, "2025-03": 231869.764296, "2025-04": 355190.474065,
    "2025-05": 440535.383217, "2025-06": 312552.494541, "2025-07": 315969.02746, "2025-08": 359312.805134,
    "2025-09": 452106.13319, "2025-10": 842495.567768, "2025-11": 1044374.569887, "2025-12": 1308554.46755,
    "2026-01": 1508216.130238, "2026-02": 1374939.994998, "2026-03": 729541.938022, "2026-04": 1367879.0288350051,
    "2026-05": 1196681.9863269976, "2026-06": 2353825.4473970053, "2026-07": 2055134.7099930053,
    "2026-08": 1123371.474922, "2026-09": 1043415.9195370002, "2026-10": 1401737.0800670004,
    "2026-11": 1284216.970537, "2026-12": 557311.2839429999, "2027-01": 173228.6647420001, "2027-02": 1978.7123800000002,
    "2027-06": 1518.0, "2027-07": 1822.351, "None": 35997.64761300002,
}
SPORTS_CRYPTO_CUT_LATER = 1367879.0288350051  # median of the complete 2026 months' cuts
SWEEP_SEEN = "2026-12-09 17:45:19"  # UTC; the newest market the laptop's Gamma sweep holds was created just before
STATS: dict = {}  # the last fetch's wall time, API calls and markets whose fills were not paged to the end
MODS = ["common", "categories", "gamma_markets", "clob_prices", "tail_hourly", "gap_trades", "plan_prices",
        "resolutions", "dump_pass", "derive_dump", "build_markets", "build_prices"]


def _load():
    """The Polymarket builder modules, imported under their own `common` and with sys.path, sys.argv and
    sys.modules left as they were (the other venues' builders also have a module named common)."""
    path, argv = list(sys.path), sys.argv
    saved = {n: sys.modules.pop(n) for n in MODS if n in sys.modules}
    sys.path.insert(0, str(PM))
    sys.argv = ["settled_polymarket"]
    try:
        return {n: importlib.import_module(n) for n in MODS}
    finally:
        for n in MODS:
            sys.modules.pop(n, None)
        sys.modules.update(saved)
        sys.path[:], sys.argv = path, argv


M = _load()


def _gamma_window(since: datetime, log) -> list[dict]:
    gm, cm = M["gamma_markets"], M["common"]
    rows, cursor, pages = [], None, 0
    p = [("limit", "100"), ("closed", "true"), ("order", "closedTime"), ("ascending", "false"), ("include_tag", "true")]
    while True:
        st, d = cm.get_json(f"{cm.GAMMA}/markets/keyset", p + ([("after_cursor", cursor)] if cursor else []), gate=gm.GATE)
        if st != 200 or d is None:
            raise RuntimeError(f"gamma keyset status {st}")
        ms = d.get("markets") or []
        pages += 1
        rows += [gm.reduce_market(m) for m in ms]
        cursor = d.get("next_cursor")
        last = _ts(ms[-1].get("closedTime")) if ms else None
        if pages % 200 == 0:
            log(f"polymarket gamma pages {pages}, back to {last}")
        if not cursor or not ms or (last is not None and last <= since):
            break
    log(f"polymarket gamma: {pages} pages, {len(rows)} closed markets")
    return rows


def _ts(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    if s.endswith("+00"):
        s += ":00"
    try:
        return datetime.fromisoformat(s).replace(tzinfo=None)
    except ValueError:
        return None


def _gamma_ids(ids: list[str]) -> list[dict]:
    gm, cm = M["gamma_markets"], M["common"]
    out = []
    for i in range(0, len(ids), 100):
        params = [("limit", "100"), ("closed", "any"), ("include_tag", "true")] + [("id", x) for x in ids[i:i + 100]]
        cursor = None
        while True:
            st, d = cm.get_json(f"{cm.GAMMA}/markets/keyset", params + ([("after_cursor", cursor)] if cursor else []),
                                gate=gm.GATE)
            if st != 200 or d is None:
                raise RuntimeError(f"gamma ids status {st}")
            ms = d.get("markets") or []
            out += [gm.reduce_market(m) for m in ms]
            cursor = d.get("next_cursor")
            if not cursor or not ms:
                break
    return out


def _event_market_ids(event_id: str) -> list[str]:
    gm, cm = M["gamma_markets"], M["common"]
    st, d = cm.get_json(f"{cm.GAMMA}/events/{event_id}", gate=gm.GATE, ok_status=(200, 404))
    return [str(m["id"]) for m in (d or {}).get("markets") or []] if st == 200 else []


def _maker_rows(mid: str, cond: str):
    """Maker fills before the cutoff, as rows of dump_pass's table f, plus whether paging reached the start."""
    gt = M["gap_trades"]
    taker, c1, _ = gt.trades(cond, stop_before=0, max_pages=MAX_TRADE_PAGES)
    both, c2, _ = gt.trades(cond, stop_before=0, max_pages=MAX_TRADE_PAGES, taker_only=False)

    def key(r):
        return (r.get("transaction_hash"), r.get("proxy_wallet"), r.get("token_id"), r.get("side"),
                r.get("size"), r.get("price"), r.get("timestamp"))

    left = Counter(key(r) for r in taker)
    out, n = [], len(both)
    for i, r in enumerate(both):
        k = key(r)
        if left[k] > 0:
            left[k] -= 1
            continue
        ts = int(r["timestamp"])
        if ts >= CUT:
            continue
        yes = int(r.get("outcome_index") or 0) == 0
        price, size = float(r["price"]), float(r["size"])
        tbuy = r.get("side") == "SELL"
        out.append({"ts": ts, "ord": ts * 1_000_000 + (n - i), "market_id": mid, "maker": r.get("proxy_wallet"),
                    "taker": None, "price": price, "usd": price * size, "tok": size, "tby": tbuy == yes,
                    "tbuy": tbuy, "yp": price if yes else 1 - price})
    return out, c1 and c2, [r for r in taker if int(r["timestamp"]) >= CUT]


F_SCHEMA = pa.schema([("ts", pa.int64()), ("ord", pa.int64()), ("market_id", pa.string()), ("maker", pa.string()),
                      ("taker", pa.string()), ("price", pa.float64()), ("usd", pa.float64()), ("tok", pa.float64()),
                      ("tby", pa.bool_()), ("tbuy", pa.bool_()), ("yp", pa.float64())])
CLOB_SCHEMA = pa.schema([("market_id", pa.string()), ("t", pa.int64()), ("p", pa.float64())])


def _markets(c):
    for t in ("m0", "pm_markets"):
        c.execute(f"drop table if exists {t}")
    M["build_markets"].markets(c)


def fetch(since: datetime, until: datetime, data_end: datetime, work: Path, log=print) -> dict[str, pa.Table]:
    t0 = time.time()
    calls = Counter()
    (work / "pm_tmp").mkdir(parents=True, exist_ok=True)
    c = duckdb.connect(config={"memory_limit": "3GB", "threads": 3, "temp_directory": str(work / "pm_tmp")})
    c.execute("set TimeZone='UTC'")
    c.execute("set enable_progress_bar=false")
    gm = M["gamma_markets"]

    # ---- the window and its siblings
    closed = _gamma_window(since, log)
    c.register("g_window", pa.Table.from_pylist(closed, schema=gm.SCHEMA))
    c.execute("create table g as select * from g_window qualify row_number() over (partition by market_id order by updated_at desc nulls last) = 1")
    c.execute("create table r (condition_id varchar, v2_status varchar, v2_was_disputed boolean, v2_price double, v2_extended_review boolean)")
    c.execute("""create table d (market_id varchar, dump_fills bigint, dump_notional double, dump_premium double,
                 dump_taker_premium double, first_trade_ts timestamp, last_trade_ts timestamp, answer_ts timestamp,
                 answer_side varchar, premium_after99 double, notional_after99 double, wash_premium double)""")
    c.execute("create table gp2 (market_id varchar, gap_premium double, gap_notional double, gap_fills bigint)")
    _markets(c)
    c.execute(f"""create table win as select market_id from pm_markets
        where settled_ts > TIMESTAMP '{since:%Y-%m-%d %H:%M:%S.%f}' and settled_ts <= TIMESTAMP '{until:%Y-%m-%d %H:%M:%S.%f}'""")
    # a market can only get horizon rows from CLOB prices (Gamma volume $1,000 or more) or from fills (traded
    # before the cutoff, or a gap market)
    cand = f"""(g.volume_num >= 1000 or least(try_cast(g.start_date as timestamptz), try_cast(g.created_at as timestamptz))
                < to_timestamp({CUT}))"""
    events = [r[0] for r in c.execute(f"""select distinct g.event_id from g join win using (market_id)
        where coalesce(g.neg_risk, false) and g.event_id is not null and {cand} order by 1""").fetchall()]
    log(f"polymarket window markets {c.execute('select count(*) from win').fetchone()[0]}, multi-outcome events {len(events)}")
    with ThreadPoolExecutor(4) as ex:
        ev_ids = list(ex.map(_event_market_ids, events))
    calls["gamma_events"] += len(events)
    have = {r[0] for r in c.execute("select market_id from g").fetchall()}
    need = sorted({m for ids in ev_ids for m in ids} - have)
    sib = _gamma_ids(need)
    calls["gamma_id_batches"] += (len(need) + 99) // 100
    c.register("g_sib", pa.Table.from_pylist(sib, schema=gm.SCHEMA))
    c.execute("insert into g select * from g_sib qualify row_number() over (partition by market_id order by updated_at desc nulls last) = 1")
    c.execute(f"""create table keep as
        select market_id from g join win using (market_id) where {cand}
        union select g.market_id from g where g.event_id in (select g2.event_id from g g2 join win using (market_id)
                                                             where coalesce(g2.neg_risk, false) and {cand.replace('g.', 'g2.')})""")
    c.execute("delete from g where market_id not in (select market_id from keep)")
    _markets(c)
    log(f"polymarket markets kept {c.execute('select count(*) from g').fetchone()[0]} ({len(need)} siblings fetched)")

    # ---- resolution checks
    rs = M["resolutions"]
    conds = [r[0] for r in c.execute(rs.CONDITIONS.format(src="pm_markets")).fetchall()]
    with ThreadPoolExecutor(4) as ex:
        res = [x for xs in ex.map(rs.ask, [conds[i:i + 20] for i in range(0, len(conds), 20)]) for x in xs]
    calls["resolutions"] += (len(conds) + 19) // 20
    c.register("r_rows", pa.Table.from_pylist(res, schema=rs.SCH))
    c.execute("drop table r")
    c.execute(f"create table r as {rs.COLLAPSE.format(src='r_rows')}")

    # ---- fills: maker fills before the cutoff, taker fills after it for the gap markets
    gt = M["gap_trades"]
    targets = c.execute(gt.targets_sql("pm_markets")).fetchall()
    tset = {m for m, _ in targets}
    pre = c.execute(f"""select market_id, condition_id from g
        where condition_id is not null and coalesce(volume_num, 0) > 0
          and least(try_cast(start_date as timestamptz), try_cast(created_at as timestamptz)) < to_timestamp({CUT})
        order by market_id""").fetchall()
    pre_ids = {m for m, _ in pre}
    jobs = sorted(set(pre) | set(targets))

    def fills(job):
        mid, cond = job
        if mid in pre_ids:
            mrows, complete, post = _maker_rows(mid, cond)
            gap = gt.taker_hours(mid, post, complete, 0) if mid in tset else []
            return mrows, gap, complete
        rows, complete, pages = gt.trades(cond)
        return [], gt.taker_hours(mid, rows, complete, pages), complete

    f_rows, gap_rows, incomplete = [], [], []
    with ThreadPoolExecutor(4) as ex:
        for job, (mr, gr, ok) in zip(jobs, ex.map(fills, jobs)):
            f_rows += mr
            gap_rows += gr
            if not ok:
                incomplete.append(job[0])
    calls["trades_markets"] += len(jobs)
    log(f"polymarket fills: {len(pre)} markets before the cutoff, {len(targets)} gap markets, "
        f"{len(f_rows)} maker fills, {len(incomplete)} not paged to the end")
    c.register("f_rows", pa.Table.from_pylist(f_rows, schema=F_SCHEMA))
    c.execute("create table f as select * from f_rows")
    dp = M["dump_pass"]
    c.execute(dp.FX)
    c.execute(f"create table mh_dump as {dp.MH}")
    c.register("gap_arrow", pa.Table.from_pylist(gap_rows, schema=gt.FILL_SCHEMA))
    c.execute("create table gap_mh as select * from gap_arrow")
    c.execute("create view mh as select * from mh_dump")
    dd = M["derive_dump"]
    dd.market_facts(c)
    c.execute("create table m_wash (market_id varchar, wash_premium double, wash_notional double)")
    c.execute("drop table d")
    c.execute(f"create table d as {dd.MARKET_DUMP}")
    c.execute(f"""create table gp as select market_id, sum(premium) gap_premium, sum(notional) gap_notional, sum(fills) gap_fills
                  from gap_mh where hour_s >= {CUT} group by 1
                  union all select t.market_id, 0, 0, 0 from (select unnest(?::varchar[]) market_id) t
                  where t.market_id not in (select market_id from gap_mh)
                    and exists (select 1 from gap_mh limit 1)""", [sorted(tset)])
    c.execute("drop table gp2")
    c.execute("create table gp2 as select market_id, sum(gap_premium) gap_premium, sum(gap_notional) gap_notional, sum(gap_fills)::bigint gap_fills from gp group by 1")
    _markets(c)

    # ---- CLOB midpoints: the laptop's plan and its three-day tail
    pp, cp, th = M["plan_prices"], M["clob_prices"], M["tail_hourly"]
    now = int(data_end.timestamp()) if data_end.tzinfo else int((data_end - datetime(1970, 1, 1)).total_seconds())
    c.execute(f"create table m as {pp.markets_sql('g', now)}")
    cuts = ", ".join(f"('{k}', {v})" for k, v in SPORTS_CRYPTO_CUT.items())
    c.execute(f"create table cuts as select * from (values {cuts}) t(mo, cut)")
    c.execute(f"""create table seen as select market_id from g
        where try_cast(created_at as timestamptz) < TIMESTAMPTZ '{SWEEP_SEEN}+00'""")
    sample = f"""((market_id in (select market_id from seen)
                   and vol >= coalesce((select cut from cuts where cuts.mo = coalesce(substr(end_date, 1, 7), 'None')), 0))
                  or vol >= {SPORTS_CRYPTO_CUT_LATER})"""
    c.execute(f"create table plan as {pp.plan_sql(sample)}")
    plan = [dict(zip(["market_id", "token_yes", "start_s", "end_s", "want_daily", "want_hourly", "prio"], r))
            for r in c.execute("""select market_id, token_yes, start_s, end_s, want_daily, want_hourly, prio from plan
                                  where prio in (1, 3) order by market_id""").fetchall()]
    tail = c.execute(th.targets_sql("pm_markets", f"TIMESTAMP '{data_end:%Y-%m-%d %H:%M:%S}'")).fetchall()
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(cp.series, plan))
        tails = list(ex.map(th.one, tail))
        # an empty answer is also what a market with no history gets, so ask once more before taking it
        again = [i for i, (r, (d_, h_)) in enumerate(zip(plan, got)) if (r["want_daily"] and not d_) or (r["want_hourly"] and not h_)]
        for i, g_ in zip(again, ex.map(cp.series, [plan[i] for i in again])):
            got[i] = g_
        again_t = [i for i, x in enumerate(tails) if not x]
        for i, x in zip(again_t, ex.map(th.one, [tail[i] for i in again_t])):
            tails[i] = x
    calls["clob_asked_twice"] += len(again) + len(again_t)
    daily = [x for d_, _ in got for x in d_]
    hourly = [x for _, h_ in got for x in h_] + [x for xs in tails for x in xs]
    calls["clob_plan_markets"] += len(plan)
    calls["clob_tail_markets"] += len(tail)
    log(f"polymarket clob: {len(plan)} planned markets, {len(tail)} tails, {len(daily)} daily and {len(hourly)} hourly points")
    c.register("cd_rows", pa.Table.from_pylist(daily, schema=CLOB_SCHEMA))
    c.register("ch_rows", pa.Table.from_pylist(hourly, schema=CLOB_SCHEMA))

    # ---- the laptop's tables, by build_prices' rules
    bp = M["build_prices"]
    c.execute("drop view mh")
    cols = ("market_id, hour_ts, fills, notional, premium, taker_premium, yes_px_tok, yes_low, yes_high, yes_open, "
            "yes_close, net_taker_yes_tok, taker_buy_yes_usd")
    c.execute(f"""create table mh as select {cols} from mh_dump
        union all select {cols.replace('hour_ts', 'to_timestamp(hour_s)::timestamp hour_ts')} from gap_mh
        where hour_s >= epoch({bp.CUTOFF})""")
    c.execute("create table gapm as select distinct market_id from gap_mh")
    c.execute("create table mk as select * from pm_markets")
    c.execute("create table ch as select distinct market_id, t, p from ch_rows")
    c.execute("create table cd as select distinct market_id, t, p from cd_rows")
    c.execute(f"create table thru as select TIMESTAMP '{data_end:%Y-%m-%d %H:%M:%S}' ts")
    bp.prepare_daily(c)
    bp.prepare_hourly(c)
    bp.prepare_horizon(c)
    out = {
        "horizon_polymarket": c.sql(bp.HORIZON).to_arrow_table(),
        "price_daily_polymarket": c.sql(f"select * from ({bp.DAILY}) where market_id in (select market_id from hzm)").to_arrow_table(),
        "price_hourly_polymarket": c.sql(f"select * from ({bp.HOURLY}) where market_id in (select market_id from hzm)").to_arrow_table(),
        "markets_polymarket": c.sql("""select * from pm_markets
            where market_id in (select market_id from win) or is_multi
            order by try_cast(market_id as bigint)""").to_arrow_table(),
    }
    log(f"polymarket done in {time.time() - t0:.0f} s: " + ", ".join(f"{k} {v.num_rows}" for k, v in out.items())
        + "; calls " + ", ".join(f"{k} {v}" for k, v in calls.items()))
    STATS.clear()
    STATS.update(seconds=round(time.time() - t0), calls=dict(calls), incomplete_fills=incomplete)
    return out
