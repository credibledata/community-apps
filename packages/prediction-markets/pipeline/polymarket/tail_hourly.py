"""Hourly midpoints for the last three days before close, for priority markets under $100,000 that closed after the
on-chain dump (so h1 has a midpoint where no on-chain VWAP exists), above all the 2026 midterm races.
Writes clob/hourly/tail_*.parquet; checkpoint clob/tail_done.txt. The daily refresh applies targets_sql and one()
to newly settled markets."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from clob_prices import SCH, hist
from common import TABLES, WORK, duck, log

D = WORK / "clob"
DONE = D / "tail_done.txt"


def one(r):
    mid, tok, end = r
    end = int(end)
    return [{"market_id": mid, "t": int(x["t"]), "p": float(x["p"])}
            for x in hist({"market": tok, "startTs": end - 3 * 86400 - 3600, "endTs": end + 3600, "fidelity": 60})]


def targets_sql(src, until):
    """(market_id, token_yes, close epoch) of the markets that get the three-day hourly tail, over a relation with
    pm_markets_polymarket's columns, for closes up to `until` (a SQL timestamp)."""
    return f"""
        select market_id, token_yes, epoch(least(scheduled_close_ts, coalesce(settled_ts, scheduled_close_ts)))::bigint
        from {src}
        where category in ('elections_us', 'politics_us', 'fed', 'economy', 'world', 'markets_finance', 'culture',
                           'science_tech', 'combos', 'other')
          and volume_notional >= 1000 and volume_notional < 100000 and token_yes is not null
          and least(scheduled_close_ts, coalesce(settled_ts, scheduled_close_ts)) >= timestamp '2026-10-05'
          and least(scheduled_close_ts, coalesce(settled_ts, scheduled_close_ts)) <= {until}
        order by (category = 'elections_us') desc, volume_notional desc"""


def main():
    c = duck()
    rows = c.execute(targets_sql(f"read_parquet('{TABLES}/pm_markets_polymarket.parquet')",
                                 "timestamp '2026-12-09'")).fetchall()
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    rows = [r for r in rows if r[0] not in done]
    log("tail targets", len(rows))
    for i in range(0, len(rows), 500):
        part = rows[i:i + 500]
        with ThreadPoolExecutor(4) as ex:
            out = [x for xs in ex.map(one, part) for x in xs]
        pq.write_table(pa.Table.from_pylist(out, schema=SCH), D / "hourly" / f"tail_{i:06d}.parquet")
        with open(DONE, "a") as f:
            f.write("".join(r[0] + "\n" for r in part))
        log(i + len(part), len(rows))


if __name__ == "__main__":
    main()
