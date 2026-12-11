"""The daily refresh's "now" step: the board, the question pages, the movers, the next FOMC meeting, pm_meta and
Kalshi's volume this month, rebuilt from the venues' public APIs on a machine with no local tables.

  run(ctx) -> {table: pyarrow.Table}

Returns the full current snapshot of pm_app_board, pm_app_q_markets, pm_app_q_path, pm_app_spark, pm_app_movers,
pm_app_questions, pm_app_q_news, pm_app_fed_next and pm_meta, and Kalshi's rows of pm_app_volume_month for the month
of the day before ctx.today (the last complete day), with the columns and types the full build writes.

No rule lives here. board.build, fed.meetings and fed.next_meeting, meta.build and volume.volume_month_sql run on
inputs with the names and columns of the local tables they read in the full build; this module only fetches them.
Venue responses become rows the way the venue builders shape them (tracked_questions.question_row,
gamma_markets.reduce_market and categories.sql_case, build_markets.harmonise, gap_trades.taker_hours,
news.rows, pageviews.rows, fomc.calendar).

What it reads, all keyless, at most 4 requests at a time to one host:
- pipeline/daily/questions.json, the tracked questions.
- Kalshi trade-api v2: each tracked event with its markets, every open KXFEDDECISION market, every open market (to
  find the movers), the series catalogue (categories), hourly and daily candlesticks, the newest trade. Kalshi's
  price stays the 24-hour VWAP of trades: a candle's mean is the volume-weighted price of its trades, to 4
  decimals, and its volume the contracts traded. Daily candles close at US Eastern midnight, the tape's reporting
  day. Kalshi's "now" is the end of the last complete Eastern day, as in the full build, whose tape comes by
  Eastern day. Polymarket's "now" is the start of the current UTC hour; its prices and fills stop there.
  A market with no stored lifetime premium (listed since the last full build) has none here, so the thin floor
  counts it thin, as the full build does with an unknown premium.
- Kalshi exchange-data: contracts and dollars per series and US Eastern day, for the month's volume. It gives no
  trade counts and no open interest by series, so trades and open_interest_end are null on those rows.
- Polymarket: Gamma events and markets, Gamma's markets by weekly volume (the movers), data-api /v2/prices-history
  (the order book midpoint; it replaced the CLOB price history the full build read, retired since), /v2/trades
  (taker fills of the tracked markets from midnight 8 days back, enough for the 7-day premium and the 24-hour VWAP).
- Manifold: each tracked market. The Federal Reserve Board's FOMC calendar. GDELT DOC 2.0 and Wikimedia pageviews.

What no API serves comes from the stored tables (READBACK):
- now_q_path_stored: Polymarket's daily premium, and its price on days with no midpoint, before the fills window.
  Those rest on fills the API no longer pages back to cheaply (on-chain before 5 October 2026).
- now_q_markets_stored: each market's outcome key from pm_matches (the full build pairs every market of both
  venues), and Polymarket's lifetime premium (volume_premium, which the thin floor reads), which needs every fill.
- now_q_news_stored: GDELT's counts for a question GDELT refuses today.
- now_meta_stored: pm_meta's market counts (every market each venue lists) and Manifold's data-through time;
  now_scored_h7: scored and thin markets at h7, counted from pm_scored.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent
QUESTIONS = HERE / "questions.json"
ET = ZoneInfo("America/New_York")
EXCHANGE = "https://kalshi-public-docs.s3.amazonaws.com/exchange-data/v1"
FILLS_DAYS = 8
HOURLY_DAYS = 45
MOVER_HOURS_DAYS = 16
GDELT_SECONDS = 420
GDELT_GAP = 6.0

READBACK = {
    "now_q_path_stored": """pm_app_q_path_t -> {
  where: venue = 'polymarket' and `day` >= $DAY_FROM::date and `day` < $DAY_TO::date
  select: question_id, venue, outcome_label, outcome_key, `day`, price, premium
  limit: 100000
}""",
    "now_q_markets_stored": """pm_app_q_markets_t -> {
  select: question_id, venue, market_id, outcome_key, volume_premium
  limit: 100000
}""",
    "now_q_news_stored": """pm_app_q_news_t -> {
  where: news_articles is not null
  select: question_id, `day`, news_articles
  limit: 100000
}""",
    "now_meta_stored": """pm_meta_t -> { select: venue, data_through_ts, markets, settled; limit: 100000 }""",
    "now_scored_h7": """pm_scored_t -> {
  where: horizon = 'h7'
  group_by: venue
  aggregate:
    scored_h7 is count() { where: not is_thin }
    thin_h7 is count() { where: is_thin }
  limit: 100000
}""",
}

TABLES = ["pm_app_board", "pm_app_q_markets", "pm_app_q_path", "pm_app_spark", "pm_app_movers", "pm_app_questions",
          "pm_app_q_news", "pm_app_fed_next", "pm_meta", "pm_app_volume_month"]


def _load(folder: str, name: str):
    """A pipeline module by file. Each builder folder has its own common.py, so the cached one is dropped first."""
    sys.modules.pop("common", None)
    spec = importlib.util.spec_from_file_location(f"pm_{folder.replace('/', '_')}_{name}", PIPE / folder / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules.pop("common", None)
    return mod


def _epoch(t: datetime) -> int:
    return int(t.replace(tzinfo=timezone.utc).timestamp())


def _utc(s: int | float) -> datetime:
    return datetime.fromtimestamp(s, timezone.utc).replace(tzinfo=None)


def _iso(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)


def _f(v) -> float | None:
    try:
        return None if v is None or v == "" else float(v)
    except (TypeError, ValueError):
        return None


def _table(rows: list[dict], schema: list[tuple[str, pa.DataType]]) -> pa.Table:
    s = pa.schema(schema)
    return pa.Table.from_pylist([{k: r.get(k) for k in s.names} for r in rows], schema=s)


class Fetch:
    """The venue clients, loaded once."""

    def __init__(self, log):
        self.log = log
        self.kc = _load("kalshi", "common")
        self.kbm = _load("kalshi", "build_markets")
        self.pc = _load("polymarket", "common")
        self.gm = _load("polymarket", "gamma_markets")
        self.cat = _load("polymarket", "categories")
        self.gap = _load("polymarket", "gap_trades")
        self.oc = _load("open", "common")
        self.tqm = _load("open", "tracked_questions")
        self.news = _load("open", "news")
        self.pv = _load("open", "pageviews")
        self.fomc = _load("open", "fomc")
        self.gw = _load("score/trust", "gamma_week")
        self.board = _load("score/trust", "board")
        self.fed = _load("score/trust", "fed")
        self.meta = _load("score/trust", "meta")
        self.volume = _load("score/business", "volume")
        self.pgate = self.pc.RateGate(15)
        self.olim = self.oc.RateLimiter(240, min_gap=0.1)

    # ---- Kalshi
    def k(self, path, params=None, cost=10):
        return self.kc.get_json(path, params, cost=cost)

    def kalshi_event(self, ticker):
        return self.k(f"/events/{ticker}", {"with_nested_markets": "true"})

    def kalshi_open_markets(self):
        out, cur = [], None
        while True:
            p = {"status": "open", "limit": 1000, "mve_filter": "exclude"}
            if cur:
                p["cursor"] = cur
            d = self.k("/markets", p)
            out += d.get("markets") or []
            cur = d.get("cursor")
            if not cur or not d.get("markets"):
                return out

    def kalshi_candles(self, tickers_start: list[tuple[str, int]], end: int, period: int) -> dict[str, list]:
        """Candles for each (ticker, start) up to end, packed so a call asks for at most 10,000 (Kalshi's cap)."""
        per = period * 60
        todo = sorted(tickers_start, key=lambda x: x[1])
        calls, i = [], 0
        while i < len(todo):
            start = todo[i][1] // per * per
            n = max(1, (end - start) // per + 1)
            k = max(1, min(100, 10000 // n))
            calls.append(([t for t, _ in todo[i:i + k]], start))
            i += k

        def one(c):
            ticks, start = c
            d = self.k("/markets/candlesticks", {"market_tickers": ",".join(ticks), "start_ts": start, "end_ts": end,
                                                  "period_interval": period}, cost=50)
            return {(m.get("market_ticker") or m.get("ticker")): m.get("candlesticks") or [] for m in d.get("markets") or []}

        out = {}
        with ThreadPoolExecutor(4) as ex:
            for r in ex.map(one, calls):
                out.update(r)
        self.log(f"kalshi candles period {period}: {len(todo)} markets in {len(calls)} calls")
        return out

    # ---- Polymarket
    def gamma(self, path, params=None):
        st, d = self.pc.get_json(f"{self.pc.GAMMA}{path}", params, gate=self.pgate, ok_status=(200, 404))
        return d if st == 200 else None

    def gamma_markets(self, ids: list[str]) -> list[dict]:
        """Gamma market rows (gamma_markets.reduce_market) for the given ids, with their tags."""
        ids = sorted(set(ids), key=int)
        blocks = [ids[i:i + 100] for i in range(0, len(ids), 100)]

        def one(b):
            rows, cur = [], None
            while True:
                p = [("limit", "100"), ("closed", "any"), ("include_tag", "true")] + [("id", x) for x in b]
                p += [("after_cursor", cur)] if cur else []
                st, d = self.pc.get_json(f"{self.pc.GAMMA}/markets/keyset", p, gate=self.pgate)
                ms = d.get("markets") or []
                rows += [self.gm.reduce_market(m) for m in ms]
                cur = d.get("next_cursor")
                if not cur or not ms:
                    return rows

        with ThreadPoolExecutor(4) as ex:
            return [r for rs in ex.map(one, blocks) for r in rs]

    def price_history(self, token: str, **params) -> list[tuple[int, float]]:
        out, cur = [], None
        while True:
            p = {"token_id": token, **params}
            if cur:
                p["cursor"] = cur
            st, d = self.pc.get_json(f"{self.pc.DATA}/v2/prices-history", p, gate=self.pgate, ok_status=(200, 400, 404))
            if st != 200 or not d:
                return out
            out += [(int(x["timestamp"]), float(x["price"])) for x in d.get("data") or []]
            pg = d.get("pagination") or {}
            cur = pg.get("next_cursor")
            if not pg.get("has_more") or not cur:
                return out


def run(ctx) -> dict[str, pa.Table]:
    t_start = time.time()
    log = ctx.log
    F = Fetch(log)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cut = now.replace(minute=0, second=0, microsecond=0)
    cut_s = _epoch(cut)
    # Kalshi's tape comes by US Eastern day, so its "now" is the end of the last complete Eastern day, as in the
    # full build; Polymarket's is the start of the current hour
    kcut_s = int(datetime.now(ET).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    fills_since = (cut - timedelta(days=FILLS_DAYS)).replace(hour=0)
    # the month of the last complete day: on the 1st that is the month just ended, so its last day is written
    last_day = (ctx.today - timedelta(days=1)).date()
    month = date(last_day.year, last_day.month, 1)
    questions = json.loads(QUESTIONS.read_text())
    log(f"now: {now:%Y-%m-%d %H:%M} UTC; Polymarket before {cut}, Kalshi before {_utc(kcut_s)}; fills from "
        f"{fills_since}; month {month}")

    # ---- open data in the background: GDELT is slow by its own rule (one request every 5 seconds)
    news_rows, news_failed, pv_rows = [], [], []
    tq_ready = threading.Event()
    tq_box: dict = {}

    def news_job():
        tq_ready.wait()
        yesterday = (cut - timedelta(days=1)).date()
        deadline = t_start + GDELT_SECONDS
        todo = sorted(questions, key=lambda q: q["slug"])
        for attempt in range(2):
            failed = []
            for q in todo:
                if time.time() > deadline:
                    failed.append(q)
                    continue
                params = F.news.request(q["gdelt_query"], F.news.window(tq_box["first"].get(q["slug"])), yesterday)
                time.sleep(GDELT_GAP)
                try:
                    r = F.oc.session().get(F.news.API, params=params, timeout=40)
                    d = r.json() if r.status_code == 200 and r.text.strip().startswith("{") else {}
                except Exception:  # noqa: BLE001 - any failure falls back to the stored counts
                    d = {}
                if d.get("timeline"):
                    news_rows.extend(F.news.rows(q["slug"], q["gdelt_query"], d))
                else:
                    failed.append(q)
            todo = failed
            if not todo:
                break
        news_failed.extend(q["slug"] for q in todo)

    def pv_job():
        tq_ready.wait()
        end = (cut - timedelta(days=1)).strftime("%Y%m%d")
        for q in questions:
            for a in q["wikipedia_articles"]:
                url = F.pv.API.format(a=quote(a, safe=""), s="20150701", e=end)
                r = F.oc.get(url, limiter=F.olim, ok404=True) or {"items": []}
                pv_rows.extend(F.pv.rows(q["slug"], a, F.pv.window(tq_box["first"].get(q["slug"])), r.get("items", [])))

    bg = [threading.Thread(target=news_job, daemon=True), threading.Thread(target=pv_job, daemon=True)]
    for b in bg:
        b.start()

    # ---- the tracked questions as each venue lists them
    with ThreadPoolExecutor(4) as ex:
        kev = dict(zip([q["kalshi_event_ticker"] for q in questions if q["kalshi_event_ticker"]],
                       ex.map(F.kalshi_event, [q["kalshi_event_ticker"] for q in questions if q["kalshi_event_ticker"]])))
        pev = dict(zip([q["polymarket_event_id"] for q in questions if q["polymarket_event_id"]],
                       ex.map(lambda i: F.gamma(f"/events/{i}"), [q["polymarket_event_id"] for q in questions if q["polymarket_event_id"]])))
        mmk = dict(zip([q["manifold_market_id"] for q in questions if q["manifold_market_id"]],
                       ex.map(lambda i: F.oc.get(f"https://api.manifold.markets/v0/market/{i}", limiter=F.olim),
                              [q["manifold_market_id"] for q in questions if q["manifold_market_id"]])))
    tq_rows = [F.tqm.question_row(q, kev.get(q["kalshi_event_ticker"]), pev.get(q["polymarket_event_id"]),
                                  mmk.get(q["manifold_market_id"])) for q in questions]
    tq_box["first"] = {r["slug"]: (r["first_open_ts"].astimezone(timezone.utc).replace(tzinfo=None)
                                   if r["first_open_ts"] else None) for r in tq_rows}
    tq_ready.set()
    log(f"tracked questions: {len(tq_rows)}; kalshi events {len(kev)}, polymarket {len(pev)}, manifold {len(mmk)}")

    con = duckdb.connect(config={"memory_limit": "3GB", "threads": 3, "preserve_insertion_order": False})
    con.execute("set enable_progress_bar=false")
    con.execute("set TimeZone='UTC'")
    con.register("t", pa.Table.from_pylist(tq_rows))
    con.execute(f"create temp table tq_src as {F.tqm.SQL}")
    con.unregister("t")

    # ---- Kalshi markets: the tracked events, the next FOMC meetings, and every open market for the movers
    series = F.k("/series").get("series") or []
    exch_series = F.kc.session().get(f"{EXCHANGE}/series.json", timeout=120).json()
    cmap = {}
    for s in series:
        cmap[s["ticker"]] = (s.get("category"), s.get("tags") or [])
    for k, v in exch_series.items():
        cmap.setdefault(k, (v.get("category"), []))
    cat_rows = [{"series_id": k, "venue_category": v[0], "category": F.kbm.harmonise(k, v[0], v[1])[0]}
                for k, v in cmap.items()]
    con.register("kcat", _table(cat_rows, [("series_id", pa.string()), ("venue_category", pa.string()),
                                           ("category", pa.string())]))
    fed_events = F.k("/events", {"series_ticker": "KXFEDDECISION", "status": "open", "with_nested_markets": "true",
                                 "limit": 200}).get("events") or []
    listing = F.kalshi_open_markets()
    log(f"kalshi: {len(series)} series, {len(fed_events)} open FOMC events, {len(listing)} open markets")

    def kalshi_rows(ev: dict, markets: list[dict]) -> list[dict]:
        ev = ev or {}
        st = _iso(ev.get("strike_date"))
        out = []
        for m in markets:
            o = _iso(m.get("open_time"))
            early = m.get("can_close_early") in (True, "True")
            sid = ev.get("series_ticker") or m["event_ticker"].split("-")[0]
            out.append({
                "market_id": m["ticker"], "event_id": m["event_ticker"], "series_id": sid,
                "question": m.get("title"), "outcome_label": (m.get("yes_sub_title") or None),
                "status": m.get("status"), "open_ts": o,
                "scheduled_close_ts": st if early and st and o and st > o else _iso(m.get("close_time")),
                "volume_notional": _f(m.get("volume_fp")), "open_interest_last": _f(m.get("open_interest_fp")),
                "url": f"https://kalshi.com/markets/{sid.lower()}",
                "is_multi": bool(ev.get("mutually_exclusive")) and len(markets) > 1 if ev else None,
                "rules_primary": m.get("rules_primary"), "floor_strike": _f(m.get("floor_strike")),
                "strike_type": m.get("strike_type")})
        return out

    km = {}
    for e in fed_events:
        for r in kalshi_rows(e, e.get("markets") or []):
            km[r["market_id"]] = r
    for t, e in kev.items():
        ev = e.get("event", e)
        for r in kalshi_rows(ev, e.get("markets") or ev.get("markets") or []):
            km[r["market_id"]] = r
    tracked_k = {m for m, r in km.items() if r["status"] == "active"}
    cand = {m["ticker"]: m for m in listing if _f(m.get("volume_fp")) and _f(m.get("volume_fp")) >= 100000
            and m["ticker"] not in km}

    # hourly candles: 45 days for the tracked markets, 16 for the movers' candidates (now, 7 days ago, 24 hours each)
    h1 = F.kalshi_candles([(m, kcut_s - HOURLY_DAYS * 86400) for m in tracked_k], kcut_s, 60)
    h2 = F.kalshi_candles([(m, kcut_s - MOVER_HOURS_DAYS * 86400) for m in cand], kcut_s, 60)
    kh = []
    for m, cs in {**h2, **h1}.items():
        for c in cs:
            v, p = _f(c.get("volume_fp")), _f((c.get("price") or {}).get("mean_dollars"))
            if v and p is not None and c["end_period_ts"] <= kcut_s:
                kh.append({"market_id": m, "hour_ts": _utc(c["end_period_ts"] - 3600), "contracts": v, "premium": v * p})
    con.register("kh_raw", _table(kh, [("market_id", pa.string()), ("hour_ts", pa.timestamp("us")),
                                       ("contracts", pa.float64()), ("premium", pa.float64())]))
    con.execute("create temp table kh as select * from kh_raw")
    kend = con.execute("select max(hour_ts) + interval 1 hour from kh").fetchall()[0][0]
    # the movers' candidates: $100,000 or more premium in the last 7 days (board.build applies the rule itself)
    big = [r[0] for r in con.execute(f"""select market_id from kh where hour_ts >= TIMESTAMP '{kend}' - interval 7 day
        group by 1 having sum(premium) >= 100000""").fetchall() if r[0] in cand]
    evs = sorted({cand[m]["event_ticker"] for m in big})
    with ThreadPoolExecutor(4) as ex:
        evd = dict(zip(evs, ex.map(lambda t: F.k(f"/events/{t}"), evs)))
    ev_k = [{"event_id": t, "title": (d.get("event") or d).get("title")} for t, d in evd.items()]
    ev_k += [{"event_id": t, "title": (e.get("event") or e).get("title")} for t, e in kev.items()]
    ev_k += [{"event_id": e["event_ticker"], "title": e.get("title")} for e in fed_events if e["event_ticker"] not in kev]
    for m in big:
        e = evd.get(cand[m]["event_ticker"]) or {}
        for r in kalshi_rows(e.get("event") or e, [cand[m]]):
            r["is_multi"] = None
            km[m] = r
    log(f"kalshi: {len(tracked_k)} tracked open markets, {len(cand)} candidates, {len(big)} over $100,000 in 7 days")

    # daily candles (the tape's US Eastern day): full history for the tracked and FOMC markets (their q_path, their
    # lifetime premium), 31 days for the movers' candidates (the sparkline)
    fedm = {r["market_id"] for r in km.values() if r["series_id"] == "KXFEDDECISION" and r["status"] == "active"}
    full = [(m, _epoch(km[m]["open_ts"]) if km[m]["open_ts"] else kcut_s - 3 * 365 * 86400) for m in tracked_k | fedm]
    d1 = F.kalshi_candles(full, kcut_s, 1440)
    d2 = F.kalshi_candles([(m, kcut_s - 32 * 86400) for m in big], kcut_s, 1440)
    pd_k, life = [], {}
    for m, cs in {**d2, **d1}.items():
        for c in cs:
            v, p = _f(c.get("volume_fp")), _f((c.get("price") or {}).get("mean_dollars"))
            if v and p is not None and c["end_period_ts"] <= kcut_s:
                day = datetime.fromtimestamp(c["end_period_ts"] - 1, ET).date()
                pd_k.append({"market_id": m, "day": day, "vwap": p, "premium": v * p})
                life[m] = life.get(m, 0.0) + v * p
    con.register("pd_k", _table(pd_k, [("market_id", pa.string()), ("day", pa.date32()), ("vwap", pa.float64()),
                                       ("premium", pa.float64())]))
    for m, r in km.items():
        r["volume_premium"] = life.get(m, 0.0) if m in d1 else None
    con.register("km_raw", _table(list(km.values()), [
        ("market_id", pa.string()), ("event_id", pa.string()), ("series_id", pa.string()), ("question", pa.string()),
        ("outcome_label", pa.string()), ("status", pa.string()), ("open_ts", pa.timestamp("us")),
        ("scheduled_close_ts", pa.timestamp("us")), ("volume_notional", pa.float64()), ("volume_premium", pa.float64()),
        ("open_interest_last", pa.float64()), ("url", pa.string()), ("is_multi", pa.bool_()),
        ("rules_primary", pa.string()), ("floor_strike", pa.float64()), ("strike_type", pa.string())]))
    con.execute("""create temp table mk_k as
        select m.* exclude (rules_primary), c.venue_category, coalesce(c.category, 'other') category,
               null::double settled_value
        from km_raw m left join kcat c using (series_id)""")
    # pm_market_rules_kalshi keeps a market's own rules only from $1,000 of premium (kalshi/build_markets.py)
    con.execute("""create temp table rules_k as select market_id, rules_primary from km_raw
                   where rules_primary is not null and volume_premium >= 1000""")
    con.register("ev_k", _table(ev_k, [("event_id", pa.string()), ("title", pa.string())]))
    ktrade = F.k("/markets/trades", {"limit": 1, "max_ts": kcut_s - 1}).get("trades") or []
    kalshi_through = _iso(ktrade[0]["created_time"]) if ktrade else None

    # ---- Polymarket markets: the tracked events, the FOMC events, and Gamma's week list for the movers
    fed_pev = F.gamma("/events", {"closed": "false", "tag_slug": "fed-rates", "limit": 100}) or []
    week = F.gw.fetch()
    gw_rows = [{"market_id": str(r["id"]), "volume1wk": float(r["volume1wk"])} for r in week]
    ids = [str(m["id"]) for e in list(pev.values()) + fed_pev if e for m in e.get("markets") or []]
    ids += [r["market_id"] for r in gw_rows if r["volume1wk"] >= 250000]
    g = F.gamma_markets(ids)
    con.register("g", pa.Table.from_pylist(g, schema=F.gm.SCHEMA))
    legacy = "trim(coalesce(nullif(trim(category), ''), event_category), ' -')"
    # the columns of pm_markets_polymarket that the builds read, shaped as polymarket/build_markets.py shapes them
    con.execute(f"""create temp table mp0 as
        select g.*, {F.cat.sql_case('tag_slugs', legacy, "coalesce(question, '')")} category_h,
               try_cast(json_extract_string(outcome_prices, '$[0]') as double) op0,
               try_cast(json_extract_string(outcome_prices, '$[1]') as double) op1,
               json_extract_string(outcomes, '$[0]') outcome_a,
               count(*) over (partition by event_id) n_mk
        from g""")
    con.execute("""alter table mp0 add column p0 double; alter table mp0 add column p1 double;
        update mp0 set p0 = case when op0 <= 0.001 then 0 when op0 >= 0.999 then 1 else op0 end,
                       p1 = case when op1 <= 0.001 then 0 when op1 >= 0.999 then 1 else op1 end""")
    con.execute("""update mp0 set category_h = 'elections_us'
        where category_h = 'politics_us' and list_has_any(tag_slugs, ['elections', 'midterms', 'primaries'])
          and regexp_matches(lower(question || ' ' || coalesce(event_title, '')),
              '(senate|house|governor|congress|district|primary|nominee|presidential|electoral|mayor|win .* (race|election))')""")

    def ts(col):
        return f"try_cast(regexp_replace({col}, '\\+00$', '+00:00') as timestamptz)::timestamp"

    stored_qm = ctx.readback("now_q_markets_stored")
    con.register("qm_stored", _table(stored_qm, [("question_id", pa.string()), ("venue", pa.string()),
                                                 ("market_id", pa.string()), ("outcome_key", pa.string()),
                                                 ("volume_premium", pa.float64())]))
    con.execute(f"""create temp table mk_p as
        select m.market_id, m.event_id, coalesce(m.group_item_title, m.outcome_a) outcome_label, m.question,
               m.category_h category,
               case when not coalesce(m.closed, false) then 'open'
                    when m.uma_status = 'resolved' or coalesce(m.automatically_resolved, false) then 'resolved'
                    when m.p0 in (0, 1, 0.5) and m.p0 + m.p1 = 1 then 'resolved'
                    else 'closed_unresolved' end status,
               least({ts('m.start_date')}, {ts('m.created_at')}) open_ts, {ts('m.end_date')} scheduled_close_ts,
               case when coalesce(m.volume_num, 0) > 0 then m.volume_num end volume_notional,
               s.volume_premium, 'https://polymarket.com/event/' || m.event_slug || '/' || m.slug url,
               m.resolution_source, coalesce(m.neg_risk, false) and m.n_mk > 1 is_multi,
               null::double premium_onchain_to_cutoff, m.tag_slugs venue_tags, null::double settled_value,
               m.token_yes, m.condition_id
        from mp0 m left join (select market_id, any_value(volume_premium) volume_premium from qm_stored
                              where venue = 'polymarket' group by 1) s using (market_id)""")
    con.execute("create temp table ev_p as select distinct event_id, event_title title from g where event_id is not null")
    con.register("gamma_week", _table(gw_rows, [("market_id", pa.string()), ("volume1wk", pa.float64())]))
    tracked_p = [r[0] for r in con.execute("""select m.market_id from mk_p m join tq_src q on q.polymarket_event_id = m.event_id
                                               where m.status = 'open'""").fetchall()]
    fed_p = [r[0] for r in con.execute("""select market_id from mk_p where category = 'fed' and status = 'open'
                                           and regexp_matches(lower(question), 'meeting')""").fetchall()]
    mov_p = [r[0] for r in con.execute("select market_id from gamma_week where volume1wk >= 250000").fetchall()]
    tok = dict(con.execute("select market_id, token_yes from mk_p where token_yes is not null").fetchall())
    cond = dict(con.execute("select market_id, condition_id from mk_p where condition_id is not null").fetchall())
    bigp = {r[0] for r in con.execute("select market_id from mk_p where volume_notional >= 10000").fetchall()}
    log(f"polymarket: {len(g)} markets, {len(tracked_p)} tracked open, {len(fed_p)} FOMC, {len(mov_p)} movers' candidates")

    # midpoints: hourly for the last 14 days (the most the API serves) (markets with $10,000 or more notional, as the full build keeps hourly
    # prices), and the 12-hour series over each market's whole life for the daily close
    hourly_ids = sorted((set(tracked_p) | set(mov_p) | set(fed_p)) & bigp & set(tok))
    daily_ids = sorted((set(tracked_p) | set(mov_p) | set(fed_p)) & set(tok))
    with ThreadPoolExecutor(4) as ex:
        hh = dict(zip(hourly_ids, ex.map(lambda m: F.price_history(tok[m], start=cut_s - 14 * 86400, end=cut_s, bucket_seconds=3600),
                                         hourly_ids)))
        dd = dict(zip(daily_ids, ex.map(lambda m: F.price_history(tok[m], interval="max", bucket_seconds=43200), daily_ids)))
    ch = [{"market_id": m, "t": t, "p": p} for m, xs in hh.items() for t, p in xs if t < cut_s]
    cd = [{"market_id": m, "t": t, "p": p} for m, xs in dd.items() for t, p in xs if t < cut_s]
    tp = [("market_id", pa.string()), ("t", pa.int64()), ("p", pa.float64())]
    con.register("ch", _table(ch, tp))
    con.register("cd", _table(cd, tp))
    # fills: the tracked markets' taker fills from midnight 8 days back, complete hours only
    since_s = _epoch(fills_since)

    def fills(m):
        rows, complete, pages = F.gap.trades(cond[m], stop_before=since_s, max_pages=200)
        return m, complete, F.gap.taker_hours(m, rows, complete, pages, since=since_s)

    with ThreadPoolExecutor(4) as ex:
        fl = list(ex.map(fills, sorted(set(tracked_p) & set(cond))))
    mh = [r for _, _, rs in fl for r in rs if r["hour_s"] < cut_s]
    known = [{"market_id": m} for m, complete, _ in fl if complete]
    con.register("mh_raw", _table(mh, [(f.name, f.type) for f in F.gap.FILL_SCHEMA]))
    con.register("known", _table(known, [("market_id", pa.string())]))
    log(f"polymarket: {len(ch)} hourly and {len(cd)} 12-hour midpoints; {len(mh)} fill hours, "
        f"{len(known)} of {len(fl)} markets' fills complete")
    # the daily and hourly price tables, as polymarket/build_prices.py builds them from the same three sources
    con.execute(f"""create temp table mid_eod as
        with u as (
          select market_id, (to_timestamp(t) - interval 1 hour)::date "day", arg_max(p, t) midpoint, 1 pr from ch group by all
          union all
          select market_id, (to_timestamp(t) - interval 1 hour)::date, arg_max(p, t), 2 from cd group by all)
        select market_id, "day", arg_min(midpoint, pr) midpoint from u group by all""")
    con.execute("""create temp table mh as select market_id, to_timestamp(hour_s)::timestamp hour_ts, fills, notional,
                   premium, yes_px_tok from mh_raw""")
    con.execute(f"""create temp table pd_p as
        with tr as (select market_id, hour_ts::date "day", sum(fills)::bigint trades, sum(notional) notional,
                           sum(premium) premium, sum(yes_px_tok) / nullif(sum(notional), 0) vwap from mh group by all)
        select coalesce(tr.market_id, m.market_id) market_id, coalesce(tr."day", m."day") "day", m.midpoint, tr.vwap,
               coalesce(tr.premium, case when k.known then 0 end) premium, k.known trades_known
        from tr full join mid_eod m on m.market_id = tr.market_id and m."day" = tr."day",
        lateral (select coalesce(tr.market_id, m.market_id) in (select market_id from known)
                        and coalesce(tr."day", m."day") >= DATE '{fills_since.date()}' known) k""")
    con.execute(f"""create temp table ph_src as
        with mid_h as (select market_id, to_timestamp((t // 3600) * 3600)::timestamp hour_ts, arg_min(p, t) midpoint
                       from ch group by all)
        select coalesce(h.market_id, m.market_id) market_id, coalesce(h.hour_ts, m.hour_ts) hour_ts, m.midpoint,
               h.yes_px_tok / nullif(h.notional, 0) vwap,
               coalesce(h.fills, case when k.known then 0 end)::bigint trades,
               coalesce(h.notional, case when k.known then 0 end) notional,
               coalesce(h.premium, case when k.known then 0 end) premium, k.known trades_known
        from mh h full join mid_h m on m.market_id = h.market_id and m.hour_ts = h.hour_ts,
        lateral (select coalesce(h.market_id, m.market_id) in (select market_id from known)
                        and coalesce(h.hour_ts, m.hour_ts) >= TIMESTAMP '{fills_since}' known) k""")
    pend = con.execute("select max(hour_ts) from ph_src where midpoint is not null").fetchall()[0][0]

    # ---- outcome keys the full build matched (pm_matches), as stored
    okeys = [r for r in stored_qm if r["outcome_key"] and not r["outcome_key"].startswith(("q:", r["venue"] + ":"))]
    kal = {r["outcome_key"]: r["market_id"] for r in okeys if r["venue"] == "kalshi"}
    pairs = [{"kalshi_market_id": kal.get(r["outcome_key"], r["outcome_key"].upper()),
              "polymarket_market_id": r["market_id"] if r["venue"] == "polymarket" else None,
              "same_contract": True, "kalshi_side": "yes"} for r in okeys]
    con.register("matches", _table(pairs, [("kalshi_market_id", pa.string()), ("polymarket_market_id", pa.string()),
                                           ("same_contract", pa.bool_()), ("kalshi_side", pa.string())]))

    # ---- pm_meta first: the board's "today" is its newest time
    stored_meta = ctx.readback("now_meta_stored")
    scored = ctx.readback("now_scored_h7")
    poly_through = con.execute("""select greatest(max(hour_ts) filter (where midpoint is not null),
                                  max(hour_ts + interval 1 hour) filter (where trades > 0)) from ph_src""").fetchall()[0][0]
    sm = {r["venue"]: r for r in stored_meta}
    thr = [{"venue": "kalshi", "ts": kalshi_through}, {"venue": "polymarket", "ts": poly_through},
           {"venue": "manifold", "ts": (sm.get("manifold") or {}).get("data_through_ts")}]
    con.register("thr", _table(thr, [("venue", pa.string()), ("ts", pa.timestamp("us"))]))
    con.register("mk", _table(stored_meta, [("venue", pa.string()), ("markets", pa.int64()), ("settled", pa.int64())]))
    con.register("sc", _table(scored, [("venue", pa.string()), ("scored_h7", pa.int64()), ("thin_h7", pa.int64())]))
    out: dict[str, pa.Table] = {}

    def emitter(c):
        def emit(sql: str, name: str, key: list[str]) -> None:
            t = c.execute(sql).to_arrow_table()
            c.register(f"out_{name}_arrow", t)
            c.execute(f"create or replace temp table out_{name} as select * from out_{name}_arrow")
            k = ", ".join(f'"{x}"' for x in key)
            n, nk = c.execute(f"select count(*), count(distinct ({k})) from out_{name}").fetchall()[0]
            if n != nk:
                raise SystemExit(f"{name}: {n} rows but {nk} keys ({k})")
            out[name] = t
        return emit

    emit = emitter(con)

    F.meta.build(con, emit)
    app_today = con.execute("select max(data_through_ts)::timestamp from out_pm_meta").fetchall()[0][0]

    # ---- the open data the background threads fetched
    for b in bg:
        b.join(timeout=max(1.0, t_start + GDELT_SECONDS + 60 - time.time()))
    if news_failed:
        stored_news = [r for r in ctx.readback("now_q_news_stored") if r["question_id"] in set(news_failed)]
        news_rows += [{"slug": r["question_id"], "day_utc": r["day"], "articles": r["news_articles"]} for r in stored_news]
    log(f"GDELT: {len(news_rows)} rows; {len(news_failed)} questions refused, kept as stored: {sorted(news_failed)}; "
        f"pageviews: {len(pv_rows)} rows")
    con.register("news_src", _table(news_rows, [("slug", pa.string()), ("day_utc", pa.date32()), ("articles", pa.int64())]))
    con.register("pv_src", _table(pv_rows, [("slug", pa.string()), ("article", pa.string()), ("day_utc", pa.date32()),
                                            ("views", pa.int64())]))

    # ---- the board and the question pages
    F.board.build(con, kend, pend, app_today, emit, log=log)

    # Polymarket's days before the fills window: premium, and the price on a day with no midpoint, as stored
    stored_qp = ctx.readback("now_q_path_stored")
    pq.write_table(out["pm_app_q_path"], ctx.work / "q_path_api.parquet")
    con.register("qp_stored", _table(stored_qp, [("question_id", pa.string()), ("venue", pa.string()),
                                                 ("outcome_label", pa.string()), ("outcome_key", pa.string()),
                                                 ("day", pa.date32()), ("price", pa.float64()), ("premium", pa.float64())]))
    qp = con.execute(f"""
        with api as (select * from out_pm_app_q_path),
        cur as (select distinct question_id, venue, outcome_label, outcome_key from api),
        old as (select s.question_id, s.venue, c.outcome_label, s."day", s.price, s.premium, s.outcome_key
                from qp_stored s join cur c using (question_id, venue, outcome_key)
                where s.venue = 'polymarket' and s."day" < DATE '{fills_since.date()}')
        select a.question_id, a.venue, a.outcome_label, a."day", coalesce(a.price, o.price) price,
               case when o.question_id is not null then o.premium else a.premium end premium, a.outcome_key, a.is_sample
        from api a left join old o using (question_id, venue, outcome_key, "day")
        union all
        select o.question_id, o.venue, o.outcome_label, o."day", o.price, o.premium, o.outcome_key, false
        from old o anti join api a using (question_id, venue, outcome_key, "day")
        order by all""").to_arrow_table()
    out["pm_app_q_path"] = qp.cast(out["pm_app_q_path"].schema)

    # ---- the next FOMC meeting
    page = F.oc.get(F.fomc.BASE + "/monetarypolicy/fomccalendars.htm", limiter=F.olim, as_json=False)
    fomc = [{"meeting_date": m["end"], "decision": None, "change_bp": None, "statement_ts": None,
             "is_notation_vote": m["notation"]} for m in F.fomc.calendar(page) if m["year"] >= 2021]
    con.register("fomc_src", _table(fomc, [("meeting_date", pa.date32()), ("decision", pa.string()),
                                           ("change_bp", pa.int32()), ("statement_ts", pa.timestamp("us")),
                                           ("is_notation_vote", pa.bool_())]))
    after = con.execute("select max(hour_ts)::date from ph_src").fetchall()[0][0]
    fcon = duckdb.connect()
    fcon.execute("set TimeZone='UTC'")
    for name in ("fomc_src", "mk_k", "mk_p", "pd_k", "pd_p"):
        fcon.register(name, con.execute(f"select * from {name}").to_arrow_table())
    F.fed.meetings(fcon, log=log)
    F.fed.next_meeting(fcon, after, emitter(fcon), log=log)

    # ---- Kalshi's volume this month from exchange-data, per series and US Eastern day
    def shard(i):
        r = F.kc.session().get(f"{EXCHANGE}/series/shard-{i:02d}.json", timeout=120)
        r.raise_for_status()
        return [{"series_id": s, "day": date.fromisoformat(x[0]), "contracts": float(x[1]), "dollars": float(x[2])}
                for s, xs in r.json().items() for x in xs if x[0] >= month.isoformat()]

    n_shards = int(F.kc.session().get(f"{EXCHANGE}/meta.json", timeout=60).json()["series_shards"])
    with ThreadPoolExecutor(4) as ex:
        sh = [r for rs in ex.map(shard, range(n_shards)) for r in rs]
    con.register("kser", _table(sh, [("series_id", pa.string()), ("day", pa.date32()), ("contracts", pa.float64()),
                                     ("dollars", pa.float64())]))
    con.execute("""create temp table kday as
        select s."day", coalesce(c.category, case when s.series_id like 'KXMVE%' then 'combos' else 'other' end) category,
               null::bigint trades, sum(s.contracts) notional, sum(s.dollars) premium, null::double open_interest
        from kser s left join kcat c using (series_id) group by all""")
    con.execute("""create temp table pday as select null::date "day", null::varchar category, null::bigint trades,
                   null::double notional, null::double premium, null::double premium_wash where false""")
    vm = con.execute(f"""select * from ({F.volume.volume_month_sql('kday', 'pday')})
                         where venue = 'kalshi' and month = DATE '{month}' order by venue, month, category""").to_arrow_table()
    out["pm_app_volume_month"] = vm
    log(f"exchange-data: {len(sh)} series-days this month, through {max((r['day'] for r in sh), default=None)}")

    pq.write_table(out["pm_app_board"], ctx.work / "board.parquet")
    log(f"now: done in {time.time() - t_start:.0f}s; " + ", ".join(f"{k} {v.num_rows}" for k, v in out.items()))
    return {k: out[k] for k in TABLES}
