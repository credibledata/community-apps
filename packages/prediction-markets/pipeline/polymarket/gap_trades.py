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


def targets_sql(src):
    """(market_id, condition_id) of the gap markets, over a relation with pm_markets_polymarket's columns: open or
    closing after the dump, and US elections, US politics, Fed or economy with $100,000 or more Gamma notional, or
    world, culture, tech or finance with $1,000,000 or more. targets.parquet was chosen by this rule on 2026-12-09
    while the Gamma sweep was still landing, so it misses some markets listed later and holds 22 whose category
    changed once the sweep finished."""
    return f"""
        select market_id, condition_id from {src}
        where condition_id is not null
          and (status = 'open' or coalesce(settled_ts, scheduled_close_ts) >= to_timestamp({CUT}))
          and ((category in ('elections_us', 'politics_us', 'fed', 'economy') and volume_notional >= 100000)
               or (category in ('world', 'culture', 'science_tech', 'markets_finance') and volume_notional >= 1000000))
        order by market_id"""

FILL_SCHEMA = pa.schema([("market_id", pa.string()), ("hour_s", pa.int64()), ("fills", pa.int64()), ("notional", pa.float64()),
                         ("premium", pa.float64()), ("taker_premium", pa.float64()), ("yes_px_tok", pa.float64()),
                         ("yes_low", pa.float64()), ("yes_high", pa.float64()), ("yes_open", pa.float64()),
                         ("yes_close", pa.float64()), ("net_taker_yes_tok", pa.float64()),
                         ("taker_buy_yes_usd", pa.float64()), ("complete", pa.bool_()), ("pages", pa.int64())])


def trades(cond, stop_before=CUT, max_pages=MAX_PAGES, taker_only=True):
    """Raw /v2/trades rows for one condition, newest first, paged back until a fill older than stop_before appears.
    Returns (rows, complete, pages)."""
    out, cursor, pages, complete = [], None, 0, False
    while pages < max_pages:
        # trades cursors carry only the seek anchor: the filters must be re-sent on every page
        p = {"condition": cond, "limit": 1000} if cursor is None else {"condition": cond, "cursor": cursor}
        if not taker_only:
            p["taker_only"] = "false"
        st, d = get_json(f"{DATA}/v2/trades", p, gate=GATE, ok_status=(200, 400, 404))
        if st != 200 or not d:
            break
        pages += 1
        rows = d.get("data") or []
        out += rows
        old = any(int(r["timestamp"]) < stop_before for r in rows)
        cursor = (d.get("pagination") or {}).get("next_cursor")
        if old or not cursor or not rows:
            complete = True
            break
    return out, complete, pages


def taker_hours(mid, rows, complete, pages, since=CUT):
    """Taker fills at or after `since` reduced to market-hours in the shape of work/dump/mh."""
    fills = []
    for r in rows:
        ts = int(r["timestamp"])
        if ts < since:
            continue
        yes = int(r.get("outcome_index") or 0) == 0
        price, size = float(r["price"]), float(r["size"])
        yp = price if yes else 1 - price
        tby = (r["side"] == "BUY") == yes
        fills.append((ts, yp, size, price * size, tby, r["side"] == "BUY"))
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
    return recs


def one(row):
    mid, cond = row["market_id"], row["condition_id"]
    out = G / "mh" / f"{mid}.parquet"
    if out.exists():
        return 0
    rows, complete, pages = trades(cond)
    recs = taker_hours(mid, rows, complete, pages)
    tmp = out.with_suffix(".tmp")
    pq.write_table(pa.Table.from_pylist(recs, schema=FILL_SCHEMA), tmp)
    tmp.rename(out)
    return sum(r["fills"] for r in recs)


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
