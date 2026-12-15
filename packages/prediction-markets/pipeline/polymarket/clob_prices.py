"""Fetch CLOB /prices-history for planned markets (YES token only).

The CLOB series is the order-book midpoint sampled at each bucket (checked 2026-12-09 on 15 live markets: every
last point equalled /midpoint, not /last-trade-price). Daily: interval=max&fidelity=1440 (snapshots near 00:00 UTC).
Hourly: fidelity=60 in explicit windows of at most 15 days (longer windows return nothing).

After the laptop build (2026-12-10) the CLOB endpoint answered 410, retired for Data API /v2/prices-history
(token_id, bucket_seconds 86400 with interval=max, or 3600 in start/end windows of at most 15 days). That series
gives the same prices stamped at the bucket's start, where the CLOB stamped its snapshot a few seconds after it
(7 to 50 seconds in the laptop's files), so `hist` stamps each point one second after its bucket starts: a horizon
falling exactly on a boundary then reads the previous bucket, as it did. Its closing point with
resolution_seconds 0 (the settlement price) was not in the CLOB series and is dropped.

Input plan: data-local/work/polymarket/clob/plan.parquet with market_id, token_yes, start_s, end_s, want_daily,
want_hourly, prio (lower first). Output: clob/daily/*.parquet and clob/hourly/*.parquet rows (market_id, t, p),
plus clob/done.txt (one market_id per line) as the checkpoint. Usage: clob_prices.py [threads] [max_prio]
"""
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from common import DATA, WORK, RateGate, get_json, log

D = WORK / "clob"
(D / "daily").mkdir(parents=True, exist_ok=True)
(D / "hourly").mkdir(parents=True, exist_ok=True)
DONE = D / "done.txt"
GATE = RateGate(40)  # published: 1,000 per 10 s for /prices-history; we stay far below
WIN = 15 * 86400
LONG = 45 * 86400
SCH = pa.schema([("market_id", pa.string()), ("t", pa.int64()), ("p", pa.float64())])

lock = threading.Lock()
buf = {"daily": [], "hourly": []}
done_buf = []
seq = [0]


def flush(force=False):
    with lock:
        n = len(done_buf)
        if not force and n < 500:
            return
        for k in ("daily", "hourly"):
            if buf[k]:
                seq[0] += 1
                t = pa.Table.from_pylist(buf[k], schema=SCH)
                path = D / k / f"part_{threading.get_ident() % 100000:05d}_{seq[0]:06d}_{len(list((D / k).iterdir())):06d}.parquet"
                pq.write_table(t, path, compression="zstd")
                buf[k] = []
        with open(DONE, "a") as f:
            f.write("".join(f"{m}\n" for m in done_buf))
        done_buf.clear()


def hist(params):
    """Points {t, p} for the CLOB-style params (market, and interval=max or startTs and endTs), from the Data API."""
    q = {"token_id": params["market"]}
    if params.get("interval") == "max":
        q.update(interval="max", bucket_seconds=86400)
    else:
        q.update(start=params["startTs"], end=params["endTs"], bucket_seconds=3600)
    out, cursor = [], None
    while True:
        st, d = get_json(f"{DATA}/v2/prices-history", dict(q, cursor=cursor) if cursor else q, gate=GATE,
                         ok_status=(200, 400, 404))
        if st != 200 or not d:
            break
        out += [{"t": int(x["timestamp"]) + 1, "p": x["price"]} for x in d.get("data") or [] if x.get("resolution_seconds")]
        cursor = (d.get("pagination") or {}).get("next_cursor")
        if not cursor:
            break
    return out


def series(row):
    """The daily and hourly CLOB rows (market_id, t, p) one plan row asks for."""
    mid, tok = row["market_id"], row["token_yes"]
    daily, hourly = [], []
    if row["want_daily"]:
        daily = [{"market_id": mid, "t": int(x["t"]), "p": float(x["p"])} for x in hist({"market": tok, "interval": "max", "fidelity": 1440})]
    if row["want_hourly"] and row["start_s"] and row["end_s"]:
        s0, e0 = int(row["start_s"]) - 3600, int(row["end_s"]) + 3600
        if e0 - s0 > LONG:
            # long markets: hourly only where horizons fall (first 8 days, last 35 days); the daily series covers the rest
            spans = [(s0, s0 + 8 * 86400), (max(s0 + 8 * 86400, e0 - 35 * 86400), e0)]
        else:
            spans = [(s0, e0)]
        seen = set()
        for a, end in spans:
            while a < end:
                b = min(a + WIN, end)
                for x in hist({"market": tok, "startTs": a, "endTs": b, "fidelity": 60}):
                    t = int(x["t"])
                    if t not in seen:
                        seen.add(t)
                        hourly.append({"market_id": mid, "t": t, "p": float(x["p"])})
                a = b
    return daily, hourly


def one(row):
    daily, hourly = series(row)
    mid = row["market_id"]
    with lock:
        buf["daily"] += daily
        buf["hourly"] += hourly
        done_buf.append(mid)
    flush()
    return len(daily), len(hourly)


def main():
    threads = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    max_prio = int(sys.argv[2]) if len(sys.argv) > 2 else 99
    min_prio = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    plan = pq.read_table(D / "plan.parquet").to_pylist()
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    todo = [r for r in plan if r["market_id"] not in done and min_prio <= r["prio"] <= max_prio]
    todo.sort(key=lambda r: (r["prio"], r.get("order") or 0))
    log(f"plan {len(plan)} done {len(done)} todo {len(todo)}")
    n = 0
    with ThreadPoolExecutor(threads) as ex:
        for _ in ex.map(one, todo):
            n += 1
            if n % 5000 == 0:
                log(f"{n}/{len(todo)}")
    flush(force=True)
    log("done")


if __name__ == "__main__":
    main()
