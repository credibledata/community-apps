"""Manifold contracts resolved in a window, built from the public API into the laptop's Manifold table shapes.

  fetch(since, until, data_end, work, log) -> {'markets_manifold', 'events_manifold', 'horizon_manifold',
                                               'price_hourly_manifold', 'price_daily_manifold'}: pyarrow tables
  fetch is download() (the API calls, written under work) then build() (the rules over what was written).

Reads only api.manifold.markets (no key), at most 420 calls a minute and 4 at once:
- /v0/search-markets sorted by resolution date, resolved only: the contracts resolved after `since`. The search
  pages at most 2,000 contracts deep (about two weeks of resolutions); a window deeper than that stops the run.
- /v0/market/{id} for each mana contract of a scored type (binary, multiple choice, pseudo-numeric) with 20 or
  more traders: the fields of the listing, the answers, their resolutions and the contract's topics.
- /v0/bets?contractId=..., paged back to the first bet by time, reduced by manifold_bets_api.reduce_bet.
- /v0/group/{slug} and /v0/search-markets per topic of the laptop's topic sweep (manifold_topics.TOPICS, those that
  exist), the same membership the sweep recorded, for contracts resolved in the window.
Writes the responses as gzipped JSON lines under `work`/manifold/<since>-<until>, never data-local/tables.

A contract counts once it has resolved as a whole: since < its resolutionTime <= until. Every market row of it
comes back, every answer of a multiple-choice contract, because the laptop scores an answer only once its contract
has resolved and normalises a contract's answers together. An answer's own settled_ts can be earlier than the
contract's (an answer resolved early); `events_manifold.settled_ts` is the contract's.

Every rule (market rows, outcomes, categories, the target set, the paths, the horizons and their floors) is
pipeline/open/manifold_build.py's own function; only the loading differs. The inputs are given the laptop's shape:
- topics: contracts created before the July 2024 markets dump took their topics from that dump on the laptop; here
  they take their current topics. Later contracts take the laptop sweep's topics when they are in any swept topic,
  their full topic list when they are multiple choice or in none, as the laptop's detail fetch did.
- details (answers, sum-to-one) are kept for the contracts the laptop fetched details for: multiple choice, or
  created after the markets dump and in no swept topic.
- bets come from the API from the first bet; the laptop took bets before 4 July 2024 from the bulk dump.
data_end: no horizon and no bet after it.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow as pa

OPEN = Path(__file__).resolve().parents[1] / "open"
API = "https://api.manifold.markets/v0"
TYPES = ("BINARY", "MULTIPLE_CHOICE", "PSEUDO_NUMERIC")
SEARCH_DEPTH = 2000


def _open_modules():
    """manifold_build, manifold_bets_api, manifold_topics and their common, without leaving pipeline/open's
    `common` in sys.modules or on sys.path for the other venues' modules of the same name."""
    saved = sys.modules.pop("common", None)
    path0 = list(sys.path)
    sys.path.insert(0, str(OPEN))
    try:
        import common as oc
        import manifold_bets_api as mba
        import manifold_build as mb
        import manifold_detail as md
        import manifold_topics as mt
    finally:
        sys.path[:] = path0
        sys.modules.pop("common", None)
        if saved is not None:
            sys.modules["common"] = saved
    return mb, mba, md, mt, oc


def _ms(dt: datetime) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp() * 1000)


def _search(get, lim, since_ms: int, topic: str | None = None) -> list[dict]:
    """Resolved contracts, newest resolution first, back to since_ms."""
    out = []
    for offset in range(0, SEARCH_DEPTH, 1000):
        p = {"term": "", "sort": "resolve-date", "filter": "resolved", "contractType": "ALL", "limit": 1000,
             "offset": offset}
        if topic:
            p["topicSlug"] = topic
        page = get(f"{API}/search-markets", p, limiter=lim)
        out += page
        if len(page) < 1000 or (page[-1].get("resolutionTime") or 0) <= since_ms:
            return out
    if topic is None:
        raise RuntimeError(f"Manifold search reaches only {SEARCH_DEPTH} resolved contracts back, to "
                           f"{out[-1].get('resolutionTime')} ms, not to {since_ms}: run the window in shorter pieces")
    return out


def _bets(get, lim, reduce_bet, cid: str) -> list[dict]:
    """Every bet of a contract. Pages overlap by one millisecond (beforeTime = the oldest time seen plus 1), because
    paging by bet id skips bets that share the boundary's millisecond."""
    rows, before_time = {}, None
    while True:
        p = [("contractId", cid), ("limit", 1000)] + ([("beforeTime", before_time)] if before_time else [])
        page = get(f"{API}/bets", p, limiter=lim)
        for b in page:
            rows.setdefault(b["id"], b)
        if len(page) < 1000:
            return [reduce_bet(b) for b in rows.values()]
        oldest = page[-1]["createdTime"]
        before_time = oldest + 1 if before_time != oldest + 1 else oldest


def _jsonl(path: Path, rows) -> None:
    with gzip.open(path, "wt") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


MK_SCHEMA = pa.schema([
    ("id", pa.string()), ("question", pa.string()), ("url", pa.string()), ("slug", pa.string()),
    ("outcome_type", pa.string()), ("mechanism", pa.string()), ("createdTime", pa.int64()),
    ("closeTime", pa.int64()), ("isResolved", pa.bool_()), ("resolution", pa.string()),
    ("resolutionTime", pa.int64()), ("resolutionProbability", pa.float64()), ("uniqueBettorCount", pa.int64()),
    ("volume", pa.float64()), ("lastBetTime", pa.int64()), ("sportsLeague", pa.string()), ("token", pa.string()),
    ("listing_source", pa.string())])


def fetch(since: datetime, until: datetime, data_end: datetime, work: Path, log) -> dict[str, pa.Table]:
    """Download the contracts resolved in (since, until] and build their tables; see the module docstring."""
    return build(download(since, until, work, log), data_end, log)


def download(since: datetime, until: datetime, work: Path, log) -> Path:
    """Write details.jsonl.gz, swept.json and bets.jsonl.gz for the window under work; returns that folder."""
    mb, mba, md, mt, oc = _open_modules()
    t0 = time.time()
    lim = oc.RateLimiter(420)
    calls = {"n": 0}

    def get(url, params=None, limiter=None, ok404=False):
        calls["n"] += 1
        return oc.get(url, params, limiter=limiter, ok404=ok404)

    since_ms, until_ms = _ms(since), _ms(until)
    raw = work / "manifold" / f"{since:%Y%m%dT%H%M}-{until:%Y%m%dT%H%M}"
    raw.mkdir(parents=True, exist_ok=True)

    found = _search(get, lim, since_ms)
    cand = sorted({m["id"] for m in found
                   if since_ms < (m.get("resolutionTime") or 0) <= until_ms and m.get("outcomeType") in TYPES
                   and (m.get("token") or "MANA") == "MANA" and (m.get("uniqueBettorCount") or 0) >= mb.MIN_TRADERS})
    log(f"manifold: {len(found)} resolved contracts listed, {len(cand)} to build")
    with ThreadPoolExecutor(4) as ex:
        details = [md.slim(d) for d in ex.map(lambda i: get(f"{API}/market/{i}", limiter=lim, ok404=True), cand) if d]
        topics = [t for t, g in zip(mt.TOPICS, ex.map(lambda t: get(f"{API}/group/{t}", limiter=lim, ok404=True),
                                                         mt.TOPICS)) if g is not None]
        swept = {}
        for t, ms in zip(topics, ex.map(lambda t: _search(get, lim, since_ms, t), topics)):
            for m in ms:
                if m["createdTime"] >= mt.STOP:
                    swept.setdefault(m["id"], []).append(t)
        bets = [b for bs in ex.map(lambda i: _bets(get, lim, mba.reduce_bet, i), [d["id"] for d in details]) for b in bs]
    _jsonl(raw / "details.jsonl.gz", details)
    _jsonl(raw / "bets.jsonl.gz", bets)
    (raw / "swept.json").write_text(json.dumps(swept))
    log(f"manifold: {len(details)} contracts, {len(bets)} bets, {calls['n']} calls, {time.time() - t0:.0f}s")
    return raw


def build(raw: Path, data_end: datetime, log) -> dict[str, pa.Table]:
    """The laptop's Manifold rules over what download() wrote, for the contracts it found."""
    mb, mba, md, mt, oc = _open_modules()
    t0 = time.time()
    end_ms = _ms(data_end)
    with gzip.open(raw / "details.jsonl.gz", "rt") as f:
        details = [json.loads(x) for x in f]
    swept = json.loads((raw / "swept.json").read_text())
    keep_det = {d["id"] for d in details
                if d.get("outcomeType") == "MULTIPLE_CHOICE"
                or (d["createdTime"] >= mb.MARKETS_DUMP_CUT and d["id"] not in swept)}
    mtopic = []
    for d in details:
        slugs = set(d.get("groupSlugs") or [])
        if d["createdTime"] >= mt.STOP:
            slugs = set(swept.get(d["id"], [])) | (slugs if d["id"] in keep_det else set())
        mtopic += [{"id": d["id"], "slug": s} for s in sorted(slugs)]
    _jsonl(raw / "detail_kept.jsonl.gz", [d for d in details if d["id"] in keep_det])

    con = duckdb.connect(config={"memory_limit": "2GB", "threads": 3, "temp_directory": str(raw),
                                 "preserve_insertion_order": False})
    con.execute("set TimeZone='UTC'")
    mk_rows = [{"id": d["id"], "question": d.get("question"), "url": d.get("url"), "slug": d.get("slug"),
                "outcome_type": d.get("outcomeType"), "mechanism": d.get("mechanism"),
                "createdTime": d.get("createdTime"),
                "closeTime": int(d["closeTime"]) if d.get("closeTime") is not None else None,
                "isResolved": d.get("isResolved"), "resolution": d.get("resolution"),
                "resolutionTime": d.get("resolutionTime"), "resolutionProbability": d.get("resolutionProbability"),
                "uniqueBettorCount": d.get("uniqueBettorCount"), "volume": d.get("volume"),
                "lastBetTime": d.get("lastBetTime"), "sportsLeague": d.get("sportsLeague"),
                "token": d.get("token") or "MANA", "listing_source": "api listing"} for d in details]
    con.register("mk_py", pa.Table.from_pylist(mk_rows, schema=MK_SCHEMA))
    con.execute("create table mk as select * from mk_py")
    mb.keep_mana(con)
    con.execute(f"""create table det as select * from read_json('{raw}/detail_kept.jsonl.gz', format='newline_delimited',
        union_by_name=true, columns={mb.DET_COLUMNS}) qualify row_number() over (partition by id order by id) = 1""")
    con.register("mt_py", pa.Table.from_pylist(mtopic, schema=pa.schema([("id", pa.string()), ("slug", pa.string())])))
    con.execute("create table mtopic as select distinct id, slug from mt_py where slug is not null")
    con.execute(f"""create table bets_all as select * from read_json('{raw}/bets.jsonl.gz', format='newline_delimited',
        columns={mb.BET_COLUMNS}) where createdTime <= {end_ms}
        qualify row_number() over (partition by id order by id) = 1""")
    mb.categories(con)
    mb.answers(con)
    mb.market_rows(con)
    mb.bets(con)
    mb.targets(con)
    out = {
        "markets_manifold": con.sql(f"select * from ({mb.markets_sql()}) where has_paths order by market_id").to_arrow_table(),
        "events_manifold": con.sql(f"""select * from ({mb.events_sql()})
            where event_id in (select event_id from tgt) order by event_id""").to_arrow_table(),
    }
    mb.daily_paths(con)
    out["price_daily_manifold"] = con.sql("select * from daily order by market_id, day_utc").to_arrow_table()
    out["price_hourly_manifold"] = con.sql(f"select * from ({mb.hourly_sql(con)}) order by market_id, hour_utc").to_arrow_table()
    out["horizon_manifold"] = con.sql(f"select * from ({mb.horizon_sql(con, end_ms)}) order by market_id, horizon").to_arrow_table()
    log("manifold: " + ", ".join(f"{k} {v.num_rows}" for k, v in out.items()) + f"; built in {time.time() - t0:.0f}s")
    return out
