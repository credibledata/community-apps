"""Data API /v2/resolutions (UMA state: status, was_disputed, price) for the markets where it matters:
closed markets whose Gamma outcome prices are not a clean 1/0, 0/1 or 0.5/0.5 or that are not resolved (by UMA
or automatically), plus every closed market outside sports, crypto and weather with $1,000 or more notional (so disputes
are flagged where scoring happens). 20 conditions per call. Writes work/resolutions.parquet (resumable via
work/resolutions_parts/).
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from common import DATA, TABLES, WORK, RateGate, duck, get_json, log

if "--preview" in sys.argv:
    TABLES = WORK / "preview"

PARTS = WORK / "resolutions_parts"
PARTS.mkdir(exist_ok=True)
GATE = RateGate(30)  # /v2 general 800 per 10 s
SCH = pa.schema([("condition_id", pa.string()), ("v2_status", pa.string()), ("v2_was_disputed", pa.bool_()),
                 ("v2_price", pa.float64()), ("v2_extended_review", pa.bool_()), ("v2_resolved_at", pa.string())])


def price(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x / 1e18 if x > 1.5 else x


ASKED = WORK / "resolutions_asked.txt"
_lock = __import__("threading").Lock()


# Which conditions to ask about, over a relation with pm_markets_polymarket's columns.
CONDITIONS = """
        select distinct condition_id from {src}
        where closed and condition_id is not null and (
              result_flag is null or result_flag in ('void', 'scalar', 'disputed') or status <> 'resolved'
              or (category not in ('sports', 'crypto', 'weather_climate') and volume_notional >= 1000))
        order by 1"""
# One row per condition from the answers (rows in SCH).
COLLAPSE = """select condition_id, arg_max(v2_status, v2_resolved_at) v2_status, bool_or(v2_was_disputed) v2_was_disputed,
                         arg_max(v2_price, v2_resolved_at) v2_price, bool_or(v2_extended_review) v2_extended_review
                  from {src} group by 1"""


def ask(conds):
    """/v2/resolutions for up to 20 conditions; rows in SCH."""
    st, d = get_json(f"{DATA}/v2/resolutions", {"condition": ",".join(conds)}, gate=GATE, ok_status=(200, 400, 404))
    rows = []
    for r in (d or {}).get("data", []) if st == 200 else []:
        rows.append({"condition_id": r.get("condition_id"), "v2_status": r.get("status"),
                     "v2_was_disputed": r.get("was_disputed"), "v2_price": price(r.get("price")),
                     "v2_extended_review": r.get("extended_review"),
                     "v2_resolved_at": r.get("resolved_at") or r.get("last_update_timestamp")})
    return rows


def batch(i, conds):
    path = PARTS / f"b{conds[0][2:14]}_{i:06d}.parquet"
    rows = ask(conds)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCH), path)
    with _lock, open(ASKED, "a") as f:
        f.write("".join(c + "\n" for c in conds))
    return len(rows)


def main():
    c = duck()
    conds = [r[0] for r in c.execute(CONDITIONS.format(src=f"read_parquet('{TABLES}/pm_markets_polymarket.parquet')")).fetchall()]
    asked = set(ASKED.read_text().split()) if ASKED.exists() else set()
    conds = [x for x in conds if x not in asked]
    log("conditions to ask", len(conds), "already asked", len(asked))
    batches = [conds[i:i + 20] for i in range(0, len(conds), 20)]
    with ThreadPoolExecutor(int(next((a for a in sys.argv[1:] if a.isdigit()), 4))) as ex:
        n = 0
        for k in ex.map(lambda a: batch(*a), enumerate(batches)):
            n += 1
            if n % 1000 == 0:
                log(n, len(batches))
    c.execute(f"""copy ({COLLAPSE.format(src=f"read_parquet('{PARTS}/*.parquet')")})
                  to '{WORK}/resolutions.parquet' (format parquet)""")
    log("done")


if __name__ == "__main__":
    main()
