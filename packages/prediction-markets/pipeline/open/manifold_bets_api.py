"""Fetch Manifold bets from GET /v0/bets for the markets the bulk dump cannot cover.

Targets: resolved mana markets (binary and multiple choice) with at least MIN_TRADERS unique traders whose
trading or resolution reaches past the dump's end (2024-07-04). Markets created before the dump's end are
fetched only after DUMP_CUT minus a day (overlap is removed by bet id later).

Several small markets share one request (contractId may repeat); every batch is paged with `before` until a
short page. Output: data-local/raw/open/manifold/bets_api/chunk-NNNNN.jsonl.gz, one reduced bet per line.
Checkpoint: data-local/work/open/manifold_bets_api.done (one finished market id per line).
"""
import gzip
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, WORK, RateLimiter, db, get  # noqa: E402

API = "https://api.manifold.markets/v0/bets"
OUT = RAW / "manifold" / "bets_api"
OUT.mkdir(parents=True, exist_ok=True)
DONE = WORK / "manifold_bets_api.done"
DUMP_CUT = 1720051200000  # 2024-07-04 00:00 UTC, the bets dump's last day
OVERLAP = 86_400_000
MIN_TRADERS = 20
lim = RateLimiter(420)
wlock = threading.Lock()


def reduce_bet(b):
    ct = b.get("createdTime")
    fills = b.get("fills")
    if fills:
        at_create = [f for f in fills if f.get("timestamp") is not None and f["timestamp"] <= ct + 1000]
        amt0 = sum(f.get("amount") or 0 for f in at_create)
        sh0 = sum(f.get("shares") or 0 for f in at_create)
    else:
        amt0, sh0 = b.get("amount"), b.get("shares")
    return {
        "id": b["id"], "contractId": b["contractId"], "answerId": b.get("answerId"), "createdTime": ct,
        "amount": b.get("amount"), "shares": b.get("shares"), "amount_at_create": amt0, "shares_at_create": sh0,
        "outcome": b.get("outcome"), "probBefore": b.get("probBefore"), "probAfter": b.get("probAfter"),
        "isRedemption": b.get("isRedemption"), "isCancelled": b.get("isCancelled"), "isFilled": b.get("isFilled"),
        "limitProb": b.get("limitProb"), "orderAmount": b.get("orderAmount"), "userId": b.get("userId"),
        "isApi": b.get("isApi"), "betGroupId": b.get("betGroupId"),
    }


def targets():
    con = db()
    rows = con.execute(f"""
        select id, uniqueBettorCount, createdTime
        from '{WORK}/manifold_api_markets.parquet'
        where isResolved and uniqueBettorCount >= {MIN_TRADERS}
          and outcomeType in ('BINARY', 'MULTIPLE_CHOICE', 'PSEUDO_NUMERIC')
          and coalesce(token, 'MANA') = 'MANA'
          and (createdTime >= {DUMP_CUT} or resolutionTime >= {DUMP_CUT} or lastBetTime >= {DUMP_CUT})
        order by uniqueBettorCount, id""").fetchall()
    return rows


def batches(rows):
    """Group new small markets so one page usually holds them all; big or old markets go alone."""
    out, cur, est = [], [], 0
    for mid, n, created in rows:
        old = created < DUMP_CUT
        if old or n >= 60:
            out.append(([mid], DUMP_CUT - OVERLAP if old else None))
            continue
        e = n * 8
        if cur and (est + e > 1000 or len(cur) >= 8):
            out.append((cur, None))
            cur, est = [], 0
        cur.append(mid)
        est += e
    if cur:
        out.append((cur, None))
    return out


def fetch_batch(ids, after_time, chunk_no):
    params = [("contractId", i) for i in ids] + [("limit", 1000)]
    if after_time:
        params.append(("afterTime", after_time))
    before = None
    rows = []
    while True:
        p = params + ([("before", before)] if before else [])
        page = get(API, p, limiter=lim)
        rows.extend(reduce_bet(b) for b in page)
        if len(page) < 1000:
            break
        before = page[-1]["id"]
    path = OUT / f"chunk-{chunk_no:06d}.jsonl.gz"
    with gzip.open(path, "wt") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with wlock, open(DONE, "a") as f:
        for i in ids:
            f.write(i + "\n")
    return len(rows)


def main():
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    rows = [r for r in targets() if r[0] not in done]
    bs = batches(rows)
    start = max([int(p.stem.split("-")[1].split(".")[0]) for p in OUT.glob("chunk-*.jsonl.gz")] + [-1]) + 1
    print(f"{len(rows)} markets left in {len(bs)} batches; chunk numbers from {start}", flush=True)
    total = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_batch, ids, at, start + k): ids for k, (ids, at) in enumerate(bs)}
        for k, fu in enumerate(as_completed(futs)):
            try:
                total += fu.result()
            except Exception as e:  # keep going; the market stays out of the done file and is retried next run
                print("FAILED", futs[fu], e, flush=True)
            if k % 200 == 0:
                print(k, "batches,", total, "bets", flush=True)
    print("done", total)


if __name__ == "__main__":
    main()
