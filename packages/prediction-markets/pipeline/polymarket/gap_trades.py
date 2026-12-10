"""Fill the gap after the on-chain dump (2026-10-05 onward) for chosen markets from Data API /v2/trades.

/v2/trades?condition=<id> serves taker-side fills (taker_only defaults to true), newest first, up to 1,000 a page.
Each market is paged back until a fill older than the cutoff appears, and reduced to market-hours in the same shape
as work/dump/mh. Wallets are not kept. Input: work/gap/targets.parquet (market_id, condition_id). Output:
work/gap/mh/<market_id>.parquet (the file is the checkpoint).
"""
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from common import DATA, WORK, RateGate, get_json, log

G = WORK / "gap"
(G / "mh").mkdir(parents=True, exist_ok=True)
CUT = 1791158400  # 2026-10-05 00:00:00 UTC
GATE = RateGate(20)  # /v2/trades 300 per 10 s
MAX_PAGES = 400


def one(row):
    mid, cond = row["market_id"], row["condition_id"]
    out = G / "mh" / f"{mid}.parquet"
    if out.exists():
        return 0
    fills, cursor, pages, complete = [], None, 0, False
    while pages < MAX_PAGES:
        # trades cursors carry only the seek anchor: the filters must be re-sent on every page
        p = {"condition": cond, "limit": 1000} if cursor is None else {"condition": cond, "cursor": cursor}
        st, d = get_json(f"{DATA}/v2/trades", p, gate=GATE, ok_status=(200, 400, 404))
        if st != 200 or not d:
            break
        pages += 1
        rows = d.get("data") or []
        old = False
        for r in rows:
            ts = int(r["timestamp"])
            if ts < CUT:
                old = True
                continue
            yes = int(r.get("outcome_index") or 0) == 0
            price, size = float(r["price"]), float(r["size"])
            yp = price if yes else 1 - price
            tby = (r["side"] == "BUY") == yes
            fills.append((ts, yp, size, price * size, tby, r["side"] == "BUY"))
        cursor = (d.get("pagination") or {}).get("next_cursor")
        if old or not cursor or not rows:
            complete = True
            break
    agg = defaultdict(list)
    for f in fills:
        agg[f[0] // 3600 * 3600].append(f)
    recs = []
    for h, fs in sorted(agg.items()):
        fs.sort(key=lambda x: x[0])
        tok = sum(x[2] for x in fs)
        recs.append({"market_id": mid, "hour_s": h, "fills": len(fs), "notional": tok,
                     "premium": sum(x[3] for x in fs),
                     "taker_premium": sum(x[3] if x[5] else x[2] - x[3] for x in fs),
                     "yes_px_tok": sum(x[1] * x[2] for x in fs), "yes_low": min(x[1] for x in fs),
                     "yes_high": max(x[1] for x in fs), "yes_open": fs[0][1], "yes_close": fs[-1][1],
                     "net_taker_yes_tok": sum(x[2] if x[4] else -x[2] for x in fs),
                     "taker_buy_yes_usd": sum(x[3] for x in fs if x[4]), "complete": complete, "pages": pages})
    sch = pa.schema([("market_id", pa.string()), ("hour_s", pa.int64()), ("fills", pa.int64()), ("notional", pa.float64()),
                     ("premium", pa.float64()), ("taker_premium", pa.float64()), ("yes_px_tok", pa.float64()),
                     ("yes_low", pa.float64()), ("yes_high", pa.float64()), ("yes_open", pa.float64()),
                     ("yes_close", pa.float64()), ("net_taker_yes_tok", pa.float64()), ("taker_buy_yes_usd", pa.float64()),
                     ("complete", pa.bool_()), ("pages", pa.int64())])
    tmp = out.with_suffix(".tmp")
    pq.write_table(pa.Table.from_pylist(recs, schema=sch), tmp)
    tmp.rename(out)
    return len(fills)


def main():
    rows = pq.read_table(G / "targets.parquet").to_pylist()
    log("targets", len(rows))
    n = 0
    with ThreadPoolExecutor(4) as ex:
        for k in ex.map(one, rows):
            n += 1
            if n % 200 == 0:
                log(n, len(rows))
    log("done")


if __name__ == "__main__":
    main()
