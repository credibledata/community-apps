"""Every Kalshi event and market (combos excluded), paged in two global chains.

Anonymous callers get about 200 rate-limit tokens a second and /events, /markets and
/historical/markets cost 50 each, so the cheapest full pull is two cursor chains:

  events     GET /events?with_nested_markets=true&limit=200
             every non-combo event, plus the markets of events still on the live side
  historical GET /historical/markets?mve_filter=exclude&limit=1000
             every non-combo market settled before the archive cutoff

(An earlier per-series design needed three calls for each of 18,000 series, most of them
empty, and was stopped.) Pages are reduced to Parquet as they arrive:
  work/kalshi/catalog/<chain>/pNNNNNN.parquet  (markets; events chain also writes events/)
and the next cursor is saved after each page in work/kalshi/catalog/<chain>.cursor.json,
so a stopped run resumes.

A third mode, `tickers`, fetches named markets (traded in the tape but missing from both
chains) from /historical/markets?tickers= and /markets?tickers=.

Usage: fetch_catalog.py events|historical|tickers
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, get_json, write_json  # noqa: E402

CAT = WORK / "catalog"

MARKET_FIELDS = [
    "ticker", "event_ticker", "market_type", "title", "subtitle", "yes_sub_title", "no_sub_title",
    "created_time", "open_time", "close_time", "expected_expiration_time", "expiration_time",
    "latest_expiration_time", "settlement_ts", "status", "result", "settlement_value_dollars",
    "settlement_value", "expiration_value", "last_price_dollars", "last_price", "yes_bid_dollars",
    "yes_ask_dollars", "previous_price_dollars", "volume_fp", "volume", "open_interest_fp", "open_interest",
    "liquidity_dollars", "can_close_early", "strike_type", "floor_strike", "cap_strike",
    "notional_value_dollars", "is_provisional", "updated_time", "rules_primary", "mve_collection_ticker",
    "occurrence_datetime", "early_close_condition",
]
EVENT_FIELDS = ["event_ticker", "series_ticker", "title", "sub_title", "category", "mutually_exclusive",
                "collateral_return_type", "strike_date", "strike_period", "last_updated_ts"]
RULES_MIN_CONTRACTS = 1000.0
MSCHEMA = pa.schema([(f, pa.string()) for f in MARKET_FIELDS + ["source", "fetched_at"]])
ESCHEMA = pa.schema([(f, pa.string()) for f in EVENT_FIELDS + ["n_nested", "fetched_at"]])


def as_str(v):
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        return json.dumps(v)
    return str(v)


def vol(m: dict) -> float:
    for k in ("volume_fp", "volume"):
        try:
            return float(m.get(k))
        except (TypeError, ValueError):
            pass
    return 0.0


def mrow(m: dict, src: str, now: str) -> dict:
    r = {f: as_str(m.get(f)) for f in MARKET_FIELDS}
    if vol(m) < RULES_MIN_CONTRACTS:
        r["rules_primary"] = None  # keep settlement rules only for markets that traded
    r["source"] = src
    r["fetched_at"] = now
    return r


def erow(e: dict, now: str) -> dict:
    r = {f: as_str(e.get(f)) for f in EVENT_FIELDS}
    r["n_nested"] = str(len(e.get("markets") or []))
    r["fetched_at"] = now
    return r


def chain(name: str, path: str, params: dict, key: str) -> None:
    out = CAT / name
    out.mkdir(parents=True, exist_ok=True)
    if name == "events":
        (CAT / "events_meta").mkdir(parents=True, exist_ok=True)
    cpath = CAT / f"{name}.cursor.json"
    state = json.loads(cpath.read_text()) if cpath.exists() else {"page": 0, "cursor": None, "done": False, "rows": 0}
    if state["done"]:
        print(name, "already done", state)
        return
    t0 = time.time()
    while True:
        p = dict(params)
        if state["cursor"]:
            p["cursor"] = state["cursor"]
        js = get_json(path, p, cost=50, timeout=120)
        items = js.get(key) or []
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if name == "events":
            mrows, erows = [], []
            for e in items:
                nested = e.get("markets") or []
                erows.append(erow(e, now))
                mrows.extend(mrow(m, "live", now) for m in nested)
            pq.write_table(pa.Table.from_pylist(erows, schema=ESCHEMA), CAT / "events_meta" / f"p{state['page']:06d}.parquet")
        else:
            mrows = [mrow(m, "historical", now) for m in items]
        pq.write_table(pa.Table.from_pylist(mrows, schema=MSCHEMA), out / f"p{state['page']:06d}.parquet", compression="zstd")
        state["page"] += 1
        state["rows"] += len(items)
        state["cursor"] = js.get("cursor") or None
        state["done"] = not state["cursor"]
        write_json(cpath, state)
        if state["page"] % 100 == 0:
            print(name, state["page"], state["rows"], round(time.time() - t0), flush=True)
        if state["done"]:
            print(name, "done", state, flush=True)
            return


def tickers() -> None:
    """Markets named in work/kalshi/catalog/missing_tickers.txt, 100 per call, both sides."""
    src = CAT / "missing_tickers.txt"
    names = [x for x in src.read_text().split() if x]
    out = CAT / "tickers"
    out.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(names), 100):
        dest = out / f"b{i // 100:06d}.parquet"
        if dest.exists():
            continue
        batch = ",".join(names[i:i + 100])
        rows = []
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for path, tag in (("/historical/markets", "historical"), ("/markets", "live")):
            js = get_json(path, {"tickers": batch, "limit": 1000}, cost=50)
            rows.extend(mrow(m, tag, now) for m in js.get("markets") or [])
        pq.write_table(pa.Table.from_pylist(rows, schema=MSCHEMA), dest, compression="zstd")
    print("tickers done", len(names))


def main() -> None:
    mode = sys.argv[1]
    if mode == "events":
        chain("events", "/events", {"with_nested_markets": "true", "limit": 200}, "events")
    elif mode == "historical":
        chain("historical", "/historical/markets", {"mve_filter": "exclude", "limit": 1000}, "markets")
    elif mode == "tickers":
        tickers()
    else:
        raise SystemExit("mode: events|historical|tickers")


if __name__ == "__main__":
    main()
