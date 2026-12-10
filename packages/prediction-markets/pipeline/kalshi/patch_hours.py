"""Fill the hours Kalshi's daily reporting files leave out.

When US Eastern time falls back (2025-11-02 and 2026-11-01), the reporting file for that Eastern day
stops at 03:59:59 UTC and the next one starts at 05:00:00 UTC, so the trades of 04:00 to 05:00 UTC
are in neither file (and so not in Kalshi's own exchange-data totals either). This fetches every trade
in those hours from the trades API, by time window and no ticker, and writes them in the tape's
column shape to work/kalshi/tape/patch/<Eastern day>.parquet. tape.py adds them to that day.

(The opposite fault, 2026-03-08's file repeating 04:00 to 05:00 UTC of 2026-03-09, is handled in
tape.py by keeping only trades inside each day's own Eastern window.)
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, get_json  # noqa: E402

PATCH = WORK / "tape" / "patch"
PATCH.mkdir(parents=True, exist_ok=True)
# Eastern day -> (UTC hour start, endpoint)
GAPS = {
    "2025-11-02": (dt.datetime(2025, 11, 3, 4, tzinfo=dt.timezone.utc), "/historical/trades", 10),
    "2026-11-01": (dt.datetime(2026, 11, 2, 4, tzinfo=dt.timezone.utc), "/markets/trades", 50),
}


def main() -> None:
    for day, (start, path, cost) in GAPS.items():
        dest = PATCH / f"{day}.parquet"
        if dest.exists():
            continue
        lo = int(start.timestamp())
        rows, cursor, pages = [], None, 0
        while True:
            p = {"min_ts": lo, "max_ts": lo + 3599, "limit": 1000}
            if cursor:
                p["cursor"] = cursor
            js = get_json(path, p, cost=cost)
            for t in js.get("trades") or []:
                tk = t["ticker"]
                rows.append({"trade_id": t["trade_id"], "ticker_name": tk, "report_ticker": tk.split("-")[0],
                             "date": day, "create_ts": t["created_time"],
                             "contracts_traded": float(t["count_fp"]), "price": float(t["yes_price_dollars"])})
            cursor = js.get("cursor")
            pages += 1
            if pages % 50 == 0:
                print(day, pages, len(rows), flush=True)
            if not cursor:
                break
        tbl = pa.Table.from_pylist(rows)
        pq.write_table(tbl, dest)
        print(day, "trades", len(rows), "unique ids", len({r["trade_id"] for r in rows}), flush=True)


if __name__ == "__main__":
    main()
