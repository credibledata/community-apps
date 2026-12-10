"""Fetch the priority (non-sports, non-crypto) markets early, by tag, so price fetching is not starved while the
id sweep runs. Gamma /markets/keyset with tag_id, closed=true and closed=false, volume_num_min=1000. Output goes
beside the sweep chunks as gamma/extra_<tag>_<closed>.parquet; build steps dedupe by market_id.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from common import GAMMA, WORK, get_json, log
from gamma_markets import GATE, SCHEMA, reduce_market

TAGS = {"politics": 2, "elections": 144, "us-elections": 176, "geopolitics": 100265, "world": 101970,
        "economy": 100328, "fed": 159, "fed-rates": 100196, "finance": 120, "business": 107, "pop-culture": 596,
        "tech": 1401, "ai": 439, "science": 74, "midterms": 102289, "global-elections": 1597,
        "economic-policy": 101800, "stocks": 604, "movies": 53, "awards": 18}


def one(job):
    slug, tid, closed = job
    out = WORK / "gamma" / f"extra_{slug}_{closed}.parquet"
    if out.exists():
        return slug, closed, -1
    rows, cursor = [], None
    while True:
        p = {"limit": 100, "closed": closed, "include_tag": "true", "tag_id": tid, "volume_num_min": 1000}
        if cursor:
            p["after_cursor"] = cursor
        st, d = get_json(f"{GAMMA}/markets/keyset", p, gate=GATE)
        if st != 200 or not d:
            raise RuntimeError(f"{slug} {closed} status {st}")
        ms = d.get("markets") or []
        rows += [reduce_market(m) for m in ms]
        cursor = d.get("next_cursor")
        if not cursor or not ms:
            break
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), out, compression="zstd")
    return slug, closed, len(rows)


def main():
    jobs = [(s, t, c) for s, t in TAGS.items() for c in ("true", "false")]
    with ThreadPoolExecutor(4) as ex:
        for slug, closed, n in ex.map(one, jobs):
            log(slug, closed, n)


if __name__ == "__main__":
    main()
