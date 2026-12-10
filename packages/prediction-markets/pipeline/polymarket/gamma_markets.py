"""Sweep every Polymarket market from Gamma /markets/keyset by id blocks (closed=any needs an id filter).

Writes one reduced Parquet chunk per 20,000 ids to data-local/work/polymarket/gamma/. A chunk file is the
checkpoint: a rerun skips chunks already written. Usage: gamma_markets.py [max_id] [threads]
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from common import GAMMA, WORK, RateGate, get_json, log

OUT = WORK / "gamma"
OUT.mkdir(parents=True, exist_ok=True)
CHUNK = 20_000
GATE = RateGate(20)  # /markets limit is 300 per 10s; stay well under

S = pa.string()
F = pa.float64()
B = pa.bool_()
SCHEMA = pa.schema([
    ("market_id", S), ("question", S), ("slug", S), ("condition_id", S), ("question_id", S),
    ("token_yes", S), ("token_no", S), ("outcomes", S), ("outcome_prices", S),
    ("uma_status", S), ("uma_statuses", S), ("resolution_status", S), ("automatically_resolved", B),
    ("neg_risk", B), ("neg_risk_other", B), ("neg_risk_market_id", S), ("group_item_title", S),
    ("start_date", S), ("end_date", S), ("closed_time", S), ("created_at", S), ("uma_end_date", S),
    ("game_start_time", S), ("event_start_time", S), ("updated_at", S),
    ("closed", B), ("active", B), ("archived", B),
    ("volume_num", F), ("volume_clob", F), ("liquidity_num", F), ("best_bid", F), ("best_ask", F),
    ("last_trade_price", F), ("spread", F),
    ("category", S), ("tag_ids", pa.list_(S)), ("tag_slugs", pa.list_(S)), ("tag_labels", pa.list_(S)),
    ("market_type", S), ("sports_market_type", S), ("crypto_config_id", S),
    ("fees_enabled", B), ("fee_type", S), ("restricted", B), ("resolution_source", S), ("desc_5050", B),
    ("n_events", pa.int32()),
    ("event_id", S), ("event_title", S), ("event_slug", S), ("event_ticker", S), ("event_category", S),
    ("event_neg_risk", B), ("event_enable_neg_risk", B), ("event_neg_risk_augmented", B),
    ("event_start_date", S), ("event_end_date", S), ("event_creation_date", S), ("event_created_at", S),
    ("event_closed_time", S), ("event_volume", F), ("event_open_interest", F), ("event_closed", B),
    ("event_us_id", S), ("event_parent_id", S), ("series_slug", S), ("series_title", S), ("series_recurrence", S),
])


def fnum(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fbool(v):
    return None if v is None else bool(v)


def fstr(v):
    if v is None:
        return None
    return v if isinstance(v, str) else json.dumps(v)


def reduce_market(m):
    toks = []
    try:
        toks = json.loads(m.get("clobTokenIds") or "[]")
    except json.JSONDecodeError:
        pass
    evs = m.get("events") or []
    e = evs[0] if evs else {}
    ser = (e.get("series") or [{}])[0] if e.get("series") else {}
    tags = m.get("tags") or []
    desc = (m.get("description") or "").lower()
    cc = m.get("cryptoMarketConfig") or {}
    return {
        "market_id": fstr(m.get("id")), "question": m.get("question"), "slug": m.get("slug"),
        "condition_id": m.get("conditionId"), "question_id": m.get("questionID"),
        "token_yes": toks[0] if len(toks) > 0 else None, "token_no": toks[1] if len(toks) > 1 else None,
        "outcomes": fstr(m.get("outcomes")), "outcome_prices": fstr(m.get("outcomePrices")),
        "uma_status": m.get("umaResolutionStatus"), "uma_statuses": fstr(m.get("umaResolutionStatuses")),
        "resolution_status": m.get("resolutionStatus"), "automatically_resolved": fbool(m.get("automaticallyResolved")),
        "neg_risk": fbool(m.get("negRisk")), "neg_risk_other": fbool(m.get("negRiskOther")),
        "neg_risk_market_id": m.get("negRiskMarketID"), "group_item_title": m.get("groupItemTitle"),
        "start_date": m.get("startDate"), "end_date": m.get("endDate"), "closed_time": m.get("closedTime"),
        "created_at": m.get("createdAt"), "uma_end_date": m.get("umaEndDate"),
        "game_start_time": m.get("gameStartTime"), "event_start_time": m.get("eventStartTime"),
        "updated_at": m.get("updatedAt"),
        "closed": fbool(m.get("closed")), "active": fbool(m.get("active")), "archived": fbool(m.get("archived")),
        "volume_num": fnum(m.get("volumeNum")), "volume_clob": fnum(m.get("volumeClob")),
        "liquidity_num": fnum(m.get("liquidityNum")), "best_bid": fnum(m.get("bestBid")),
        "best_ask": fnum(m.get("bestAsk")), "last_trade_price": fnum(m.get("lastTradePrice")),
        "spread": fnum(m.get("spread")),
        "category": m.get("category"),
        "tag_ids": [fstr(t.get("id")) for t in tags], "tag_slugs": [t.get("slug") for t in tags],
        "tag_labels": [t.get("label") for t in tags],
        "market_type": m.get("marketType"), "sports_market_type": m.get("sportsMarketType"),
        "crypto_config_id": m.get("cryptoMarketConfigId") or cc.get("id"),
        "fees_enabled": fbool(m.get("feesEnabled")), "fee_type": m.get("feeType"),
        "restricted": fbool(m.get("restricted")), "resolution_source": m.get("resolutionSource"),
        "desc_5050": ("50-50" in desc) or ("50/50" in desc),
        "n_events": len(evs),
        "event_id": fstr(e.get("id")), "event_title": e.get("title"), "event_slug": e.get("slug"),
        "event_ticker": e.get("ticker"), "event_category": e.get("category"),
        "event_neg_risk": fbool(e.get("negRisk")), "event_enable_neg_risk": fbool(e.get("enableNegRisk")),
        "event_neg_risk_augmented": fbool(e.get("negRiskAugmented")),
        "event_start_date": e.get("startDate"), "event_end_date": e.get("endDate"),
        "event_creation_date": e.get("creationDate"), "event_created_at": e.get("createdAt"),
        "event_closed_time": e.get("closedTime"), "event_volume": fnum(e.get("volume")),
        "event_open_interest": fnum(e.get("openInterest")), "event_closed": fbool(e.get("closed")),
        "event_us_id": fstr(e.get("usId")), "event_parent_id": fstr(e.get("parentEventId")),
        "series_slug": ser.get("slug"), "series_title": ser.get("title"), "series_recurrence": ser.get("recurrence"),
    }


def fetch_block(lo, hi):
    params = [("limit", "100"), ("closed", "any"), ("include_tag", "true")] + [("id", str(i)) for i in range(lo, hi)]
    rows = []
    cursor = None
    while True:
        p = params + ([("after_cursor", cursor)] if cursor else [])
        st, d = get_json(f"{GAMMA}/markets/keyset", p, gate=GATE)
        if st != 200 or d is None:
            raise RuntimeError(f"block {lo}: status {st}")
        ms = d.get("markets") or []
        rows += [reduce_market(m) for m in ms]
        cursor = d.get("next_cursor")
        if not cursor or not ms:
            break
    return rows


def do_chunk(c0):
    path = OUT / f"chunk_{c0:08d}.parquet"
    if path.exists():
        return c0, -1
    rows = []
    for lo in range(c0, c0 + CHUNK, 100):
        rows += fetch_block(lo, lo + 100)
    t = pa.Table.from_pylist(rows, schema=SCHEMA)
    tmp = path.with_suffix(".tmp")
    pq.write_table(t, tmp, compression="zstd")
    tmp.rename(path)
    return c0, len(rows)


def main():
    max_id = int(sys.argv[1]) if len(sys.argv) > 1 else 7_900_000
    threads = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    starts = list(range(0, max_id, CHUNK))
    # newest first so recent (and still-open) markets land early
    starts.reverse()
    done = 0
    with ThreadPoolExecutor(threads) as ex:
        futs = [ex.submit(do_chunk, s) for s in starts]
        for f in as_completed(futs):
            c0, n = f.result()
            done += 1
            if n >= 0:
                log(f"chunk {c0} rows {n} ({done}/{len(starts)})")
    log("done")


if __name__ == "__main__":
    main()
