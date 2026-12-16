"""The daily refresh's settled step: pm_scored rows for the markets each venue settled since the newest stored one.

  run(ctx) -> {"pm_scored": rows}, pm_scored's columns without built_at (the runner stamps it)

Reads back (READBACK, from the published pm_scored, so as fresh as the last load, earlier daily appends included):
- settled_watermark: per venue, the newest settled_ts stored, as text to keep its microseconds (a timestamp read back
  keeps milliseconds, and Kalshi settles many markets within one). A market is new when
  watermark < settled_ts <= the run's day (ctx.today, 00:00 UTC), which is also the newest time the run's data covers,
  and at most MAX_WINDOW past the venue's watermark: a run after missed days catches up in steps.
- settled_base_rates: the share of Yes over the stored scored rows above the floor, per category and horizon. It is
  horizon.py's base_rates over every scored row, the earlier appends included. A row keeps the base rate of the day it
  was scored (the money bands' skill reads it), so rows scored on different days carry slightly different ones; a
  person's full rebuild stamps every row with one. The calibration grid and the records compute theirs live.
- settled_kalshi_spreads: Kalshi's 7-day rows above the floor with a quoted spread, for the median spread per price
  bucket that half_spread falls back on (scored.MED_SQL); run.py reads it a range of settlement days at a time.

Fetches (no local tables; each venue in its own process, side by side unless PM_SETTLED_WORKERS caps them):
- pipeline/daily/settled_kalshi.py, settled_polymarket.py and settled_manifold.py: the window's markets, the other
  markets of their multi-outcome events, and the price inputs, in the laptop tables' shapes, each built by the
  venue builder's own rules.
- The decision times: FOMC statements from the Federal Reserve Board (pipeline/open/fomc.py calendar and
  decisions), CPI release days from the Cleveland Fed's nowcast data and the BLS API v1 (pipeline/open/bls.py
  mom_rows). Election days and game starts come from horizon.py and the Polymarket markets.

Then every rule is the full build's own: horizon.answer_rows, horizon.score_rows (anchors, the answer-time guard,
floors, multi-outcome normalisation), and scored.scored_sql. Only the inputs differ.
"""
from __future__ import annotations

import importlib.util
import multiprocessing as mp
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests

import duck

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent
VENUES = ["kalshi", "polymarket", "manifold"]
FED = "https://www.federalreserve.gov"
CLEVELAND = "https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_month.json"
BLS_V1 = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
# The most settlement time one run scores per venue: Polymarket took 25 minutes for 31.5 hours on a laptop, Kalshi 9
# for 28. A run after missed days so still ends inside its time limit, and the next starts where it stopped. Manifold
# (under a minute a day) is not capped: a venue's watermark moves only when it scores a market, and a capped window
# that scores none would never move on; Kalshi and Polymarket score thousands a day.
MAX_WINDOW = {"kalshi": timedelta(hours=36), "polymarket": timedelta(hours=36)}

READBACK = {
    "settled_watermark": """pm_scored_t -> {
  group_by: venue
  aggregate: settled_through is max(settled_ts)
} -> {
  select: venue, settled_through_text is settled_through::string
  limit: 100
}""",
    "settled_base_rates": """pm_scored_t -> {
  where: not is_thin
  group_by: category, horizon
  aggregate: base_rate is avg(y), base_n is count()
  limit: 100000
}""",
    "settled_kalshi_spreads": """pm_scored_t -> {
  where: venue = 'kalshi' and horizon = 'h7' and not is_thin and price_raw > 0 and spread != null
    and settled_ts::date >= $DAY_FROM::date and settled_ts::date < $DAY_TO::date
  select: venue, horizon, is_thin, price_raw, spread
  limit: 100000
}""",
}


def _load(folder: Path, names: list[str], prefix: str) -> dict:
    """Modules of one pipeline folder under private names, with that folder's `common` (every folder has one)
    visible only while they load."""
    saved = sys.modules.pop("common", None)
    path0 = list(sys.path)
    sys.path.insert(0, str(folder))
    out = {}
    try:
        for n in names:
            spec = importlib.util.spec_from_file_location(f"{prefix}_{n}", folder / f"{n}.py")
            m = importlib.util.module_from_spec(spec)
            if n == "common":
                sys.modules["common"] = m
            spec.loader.exec_module(m)
            out[n] = m
    finally:
        sys.path[:] = path0
        sys.modules.pop("common", None)
        if saved is not None:
            sys.modules["common"] = saved
    return out


def _venue(name: str, since: datetime, until: datetime, data_end: datetime, work: Path) -> dict:
    """One venue's fetch, in its own process: its tables written to work/<name>/<key>.parquet."""
    sys.path[:0] = [str(HERE)]
    mod = __import__(f"settled_{name}")
    out = work / name
    (out / "tmp").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tabs = mod.fetch(since, until, data_end, out, lambda *a: print(*a, flush=True))
    paths = {}
    for k, t in tabs.items():
        pq.write_table(t, out / f"{k}.parquet")
        paths[k] = str(out / f"{k}.parquet")
    return {"paths": paths, "seconds": round(time.time() - t0), "stats": getattr(mod, "STATS", {})}


def anchors(log) -> tuple[pa.Table, pa.Table]:
    """pm_fomc's and pm_bls_releases' columns the anchors read, from the Board's pages, the Cleveland Fed's data and
    the BLS API, by fomc.py's and bls.py's own functions."""
    M = _load(PIPE / "open", ["common", "fomc", "bls"], "open")
    oc, fomc, bls = M["common"], M["fomc"], M["bls"]
    lim = oc.RateLimiter(30, min_gap=1.0)

    def page(path, name):
        return oc.get(FED + path, limiter=lim, as_json=False)

    ms = [m for m in fomc.calendar(page("/monetarypolicy/fomccalendars.htm", "fomccalendars.html")) if m["year"] >= 2021]
    rows = fomc.decisions(ms, page)
    utc = lambda d: d.astimezone(timezone.utc).replace(tzinfo=None) if d else None  # noqa: E731
    f = pa.Table.from_pylist([{"meeting_date": r["meeting_date"], "decision": r["decision"],
                               "statement_ts": utc(r["statement_ts"]), "is_notation_vote": r["is_notation_vote"],
                               "status": r["status"]} for r in rows],
                             schema=pa.schema([("meeting_date", pa.date32()), ("decision", pa.string()),
                                               ("statement_ts", pa.timestamp("us")), ("is_notation_vote", pa.bool_()),
                                               ("status", pa.string())]))
    cle = bls.cleveland_actuals(oc.get(CLEVELAND))
    year = datetime.now(timezone.utc).year
    try:
        r = requests.post(BLS_V1, json={"seriesid": ["CUSR0000SA0", "CUSR0000SA0L1E"], "startyear": str(max(2019, year - 9)),
                                         "endyear": str(year)}, timeout=60, headers={"User-Agent": oc.UA})
        s = bls.bls_series(r.json())
    except Exception as e:  # the API allows 25 calls a day without a key; without it no month is dropped
        log(f"BLS API unavailable ({e!r:.200}): CPI release days from the Cleveland Fed alone")
        months = sorted({m for (_, m) in cle})
        s = {sid: {m: (1.0, "") for m in months} | {bls.prev_month(months[0]): (1.0, "")}
             for sid in ("CUSR0000SA0", "CUSR0000SA0L1E")}
    b = pa.Table.from_pylist([{"series": x["series"], "reference_month": x["reference_month"],
                               "release_ts": utc(x["release_ts"])} for x in bls.mom_rows(s, cle)],
                             schema=pa.schema([("series", pa.string()), ("reference_month", pa.date32()),
                                               ("release_ts", pa.timestamp("us"))]))
    log(f"anchors: {f.num_rows} FOMC meetings, {b.num_rows} CPI months")
    return f, b


def score(tabs: dict[str, pa.Table], fomc: pa.Table, bls: pa.Table, since: dict[str, datetime], until: dict[str, datetime],
          data_end: dict[str, datetime], base_rates: list[dict], spreads: list[dict], work: Path) -> pa.Table:
    """pm_scored rows (without built_at) for the window's markets, from the venue tables by the full build's rules."""
    T = _load(PIPE / "score" / "trust", ["common", "horizon", "scored"], "trust")
    hz, sc = T["horizon"], T["scored"]
    (work / "tmp").mkdir(parents=True, exist_ok=True)
    con = duck.connect(memory_limit="3GB", threads=3, temp_directory=str(work / "tmp"), preserve_insertion_order=False)
    con.execute("set TimeZone='UTC'")
    con.execute("set enable_progress_bar=false")
    src = {}
    for k, t in [*tabs.items(), ("fomc", fomc), ("bls_releases", bls)]:
        con.register(f"in_{k}", t)
        con.execute(f"create temp table src_{k} as select * from in_{k}")
        src[k] = f"src_{k}"
    hz.answer_rows(con, src)
    src["answers"] = "ans_out"
    hz.score_rows(con, src, {v: f"{data_end[v]:%Y-%m-%d %H:%M:%S}" for v in VENUES})
    con.register("br_py", pa.Table.from_pylist(base_rates, schema=pa.schema(
        [("category", pa.string()), ("horizon", pa.string()), ("base_rate", pa.float64()), ("base_n", pa.int64())])))
    con.register("sp_py", pa.Table.from_pylist(spreads, schema=pa.schema(
        [("venue", pa.string()), ("horizon", pa.string()), ("is_thin", pa.bool_()), ("price_raw", pa.float64()),
         ("spread", pa.float64())])))
    con.execute(f"create temp table med as {sc.MED_SQL.format(rel='sp_py')}")
    win = " or ".join(f"""(j3.venue = '{v}' and st.settled_ts > TIMESTAMP '{since[v]:%Y-%m-%d %H:%M:%S.%f}'
                          and st.settled_ts <= TIMESTAMP '{until[v]:%Y-%m-%d %H:%M:%S.%f}')""" for v in VENUES)
    con.execute(f"""create temp table st as
        select 'kalshi' venue, market_id, settled_ts from {src['markets_kalshi']}
        union all select 'polymarket', market_id, settled_ts from {src['markets_polymarket']}
        union all select 'manifold', m.market_id, e.settled_ts from {src['markets_manifold']} m
                  join {src['events_manifold']} e using (event_id)""")
    con.execute(f"""create temp table scored_in as
        select j3.*, br.base_rate, st.settled_ts from j3 join st using (venue, market_id)
        left join br_py br using (category, horizon)
        where j3.is_scored and ({win})""")
    return con.sql(f"select * from ({sc.scored_sql('scored_in', 'med')}) order by venue, market_id, horizon").to_arrow_table()


def _utc(text: str) -> datetime:
    """A watermark's text as a UTC time without a zone, whether the database wrote it with one ("+00") or not."""
    t = datetime.fromisoformat(text.strip().replace(" ", "T", 1))
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


def run(ctx) -> dict[str, pa.Table]:
    today = ctx.today.replace(tzinfo=None)
    wm = {r["venue"]: _utc(r["settled_through_text"]) for r in ctx.readback("settled_watermark")
          if r["settled_through_text"]}
    missing = [v for v in VENUES if wm.get(v) is None]
    if missing:
        raise SystemExit(f"settled: no stored settled_ts for {missing}; a full build must load pm_scored first")
    since = {v: wm[v] for v in VENUES}
    # each venue at most MAX_WINDOW past its watermark; prices are read through today either way
    until = {v: min(today, since[v] + MAX_WINDOW[v]) if v in MAX_WINDOW else today for v in VENUES}
    capped = [v for v in VENUES if until[v] < today]
    ctx.log(f"settled: watermarks {since}, through {until}" + (f"; capped {capped}, today is {today}" if capped else ""))
    return {"pm_scored": settle(since, until, today, ctx.work, ctx.log,
                                ctx.readback("settled_base_rates"), ctx.readback("settled_kalshi_spreads"))}


def settle(since: dict[str, datetime], until: dict[str, datetime], data_end: datetime, work: Path, log, base_rates: list[dict],
           spreads: list[dict]) -> pa.Table:
    t0 = time.time()
    # PM_SETTLED_WORKERS fetches fewer venues at once (daily_job.sh sets 2 on the agent computer): each is a process with
    # its own DuckDB connection, so all three at once is the step's peak. VENUES' order starts Kalshi and Polymarket
    # first; with 2, Manifold starts when Kalshi ends. 0 or less is taken as 1.
    workers = max(1, int(os.environ.get("PM_SETTLED_WORKERS") or len(VENUES)))
    with ProcessPoolExecutor(min(workers, len(VENUES)), mp_context=mp.get_context("spawn")) as ex:
        futs = {v: ex.submit(_venue, v, since[v], until[v], data_end, work) for v in VENUES}
        fomc, bls = anchors(log)
        res = {v: f.result() for v, f in futs.items()}
    for v, r in res.items():
        log(f"settled: {v} fetched in {r['seconds']}s {r['stats']}")
    tabs = {k: pq.read_table(p) for r in res.values() for k, p in r["paths"].items()}
    out = score(tabs, fomc, bls, since, until, {v: data_end for v in VENUES}, base_rates, spreads, work)
    log(f"settled: {out.num_rows} rows in {round(time.time() - t0)}s, "
        f"{dict(zip(*[c.to_pylist() for c in out.group_by('venue').aggregate([('market_id', 'count')]).columns]))}")
    return out
