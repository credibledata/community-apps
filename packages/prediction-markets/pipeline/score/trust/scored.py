"""pm_scored: the scored markets the model's track records are measures over, one row per market and horizon.

  scored.py   -> pm_scored (from pm_horizon_scored, is_scored rows only)

Every rule that decides whether a price counts (anchors, the answer-time guard, floors, normalisation) has already
run in horizon.py; this table keeps the rows that passed and the columns the measures read. Two columns are worked
out here because they are facts about the venue rather than about the analysis: the taker fee a buyer of Yes would
have paid (`fee`) and half the quoted spread (`half_spread`), both per contract, for the longshot returns.
`settled_ts` is when the venue settled the market, from the venue market tables: Kalshi's and Polymarket's per
market, Manifold's the whole contract's resolution (pm_events_manifold), since an answer is scored only once its
contract has resolved. The daily refresh's watermark is the newest settled_ts per venue.

The daily refresh (pipeline/daily/settled.py) appends rows for markets settled after the watermark through the same
scored_sql and MED_SQL (built_at marks the run); a person's full rebuild writes the whole table again.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck, t, write  # noqa: E402

HS = TABLES / "pm_horizon_scored.parquet"

# The longshot price buckets: finer below 20 cents, where most of the money is lost.
BUCKET_SQL = """case when {p} < 0.05 then 0.0 when {p} < 0.10 then 0.05 when {p} < 0.20 then 0.10
                     else least(floor({p} * 10) / 10, 0.9) end"""

# Kalshi taker fee 0.07 p (1 - p) per contract (Kalshi's fee schedule). Polymarket: rate p (1 - p) per share, the
# rate by the market's fee schedule (docs.polymarket.com fees page, read 2026-12-09), only from 30 March 2026 and
# only where the market has fees enabled.
FEE_SQL = """case when venue = 'kalshi' then 0.07 * price_raw * (1 - price_raw)
                  when venue = 'polymarket' and fees_enabled and ts >= TIMESTAMP '2026-03-30' then price_raw * (1 - price_raw) * case
                       when fee_type in ('crypto_15_min', 'crypto_btc_5m_15m_fees') then 0.05
                       when fee_type like 'crypto%' then 0.01
                       when fee_type like 'sports%' then 0.05
                       when fee_type = 'finance_prices_fees' then 0.05
                       when fee_type = 'tech_fees' then 0.05
                       when fee_type = 'politics_elections_fees' then 0.05
                       when fee_type in ('politics_fees', 'economics_fees', 'culture_fees', 'weather_fees', 'mentions_fees') then 0.01
                       when fee_type = 'zero_fees' then 0
                       when fee_type = 'general_fees' then 0.05
                       else 0 end
                  else 0 end"""


# Kalshi's quoted spread where it was recorded at the horizon, else the median quoted spread of Kalshi's 7-day rows
# above the floor in the same price bucket. Polymarket kept no spread history, so it carries none.
MED_SQL = """select """ + BUCKET_SQL.format(p="price_raw") + """ bucket_lo, median(spread) med_spread
    from {rel} where horizon = 'h7' and not is_thin and venue = 'kalshi' and price_raw > 0 and spread is not null
    group by 1"""


def scored_sql(s: str, med: str) -> str:
    """pm_scored's columns, without built_at, from s (pm_horizon_scored's scored rows plus settled_ts) and med
    (MED_SQL's buckets)."""
    return f"""
        select s.venue, s.market_id, s.horizon, s.venue || ':' || coalesce(s.event_id, s.market_id) event_key,
               s.category, s.question, s.outcome_label, s.url, s.currency,
               s.ts, s.anchor_ts, s.anchor_basis, s.days_to_anchor, s.scheduled_close_ts, s.answer_ts, s.settled_ts,
               s.price, s.price_raw, s.settled_value y, s.is_thin, s.is_multi, s.spread, s.premium_to_date,
               s.base_rate,
               {FEE_SQL} fee,
               case when s.venue = 'kalshi' then coalesce(s.spread, med.med_spread, 0) / 2 else 0 end half_spread,
               false is_sample
        from {s} s left join {med} med on med.bucket_lo = {BUCKET_SQL.format(p='s.price_raw')}"""


def main() -> None:
    con = duck()
    built_at = datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None)
    con.execute(f"""create temp table st as
        select 'kalshi' venue, market_id, settled_ts from {t('pm_markets_kalshi')}
        union all select 'polymarket', market_id, settled_ts from {t('pm_markets_polymarket')}
        union all select 'manifold', m.market_id, e.settled_ts from {t('pm_markets_manifold')} m
                  join {t('pm_events_manifold')} e using (event_id)""")
    con.execute(f"""create temp table s as select h.*, st.settled_ts from '{HS}' h left join st using (venue, market_id)
        where h.is_scored""")
    con.execute(f"create temp table med as {MED_SQL.format(rel='s')}")
    write(con, f"""select * exclude (is_sample), TIMESTAMP '{built_at:%Y-%m-%d %H:%M:%S}' built_at, is_sample
        from ({scored_sql('s', 'med')}) order by venue, market_id, horizon""",
          "pm_scored", ["venue", "market_id", "horizon"])


if __name__ == "__main__":
    main()
