"""Reduce Manifold's free bets dump (bets through 2024-07-04) to one Parquet of the columns the paths need.

Input: data-local/raw/open/manifold/bets.json.zst (the dump's bets.json, recompressed from the zip as streamed;
deleted after the Parquet was checked: 9,115,727 bets, 128,682 contracts, 2021-12-17 to 2024-07-04).
Output: data-local/work/open/manifold_dump_bets.parquet. The .zst is deleted by hand once the output checks out.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, WORK, db  # noqa: E402

SRC = RAW / "manifold" / "bets.json.zst"
OUT = WORK / "manifold_dump_bets.parquet"

con = db()
cols = {
    "id": "VARCHAR", "contractId": "VARCHAR", "answerId": "VARCHAR", "createdTime": "BIGINT",
    "amount": "DOUBLE", "shares": "DOUBLE", "outcome": "VARCHAR", "probBefore": "DOUBLE", "probAfter": "DOUBLE",
    "isRedemption": "BOOLEAN", "isCancelled": "BOOLEAN", "isFilled": "BOOLEAN", "limitProb": "DOUBLE",
    "orderAmount": "DOUBLE", "userId": "VARCHAR", "isApi": "BOOLEAN", "betGroupId": "VARCHAR",
    "isAnte": "BOOLEAN", "isChallenge": "BOOLEAN", "isLiquidityProvision": "BOOLEAN",
    "fills": "STRUCT(timestamp BIGINT, amount DOUBLE, shares DOUBLE)[]",
}
colspec = "{" + ", ".join(f"{k}: '{v}'" for k, v in cols.items()) + "}"
con.execute(f"""
COPY (
  select id, contractId, answerId, createdTime, amount, shares,
         case when fills is null or len(fills) = 0 then amount
              else coalesce(list_sum(list_transform(list_filter(fills, lambda f: f.timestamp <= createdTime + 1000), lambda f: f.amount)), 0) end as amount_at_create,
         case when fills is null or len(fills) = 0 then shares
              else coalesce(list_sum(list_transform(list_filter(fills, lambda f: f.timestamp <= createdTime + 1000), lambda f: f.shares)), 0) end as shares_at_create,
         outcome, probBefore, probAfter, isRedemption, isCancelled, isFilled, limitProb, orderAmount, userId, isApi,
         betGroupId, isAnte, isChallenge, isLiquidityProvision
  from read_json('{SRC}', format='array', compression='zstd', columns={colspec}, maximum_object_size=50000000)
) TO '{OUT}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
""")
print(con.sql(f"select count(*), count(distinct contractId), min(createdTime), max(createdTime) from '{OUT}'"))
