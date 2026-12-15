"""pm_meta: the time each venue's data runs through, and how many of its markets are settled and scored at h7.

data_through_ts is the newest price or trade time in the venue's own tables:
- Kalshi: the newest trade in the hourly tape (work/kalshi/tape/hourly);
- Polymarket: the newer of the newest CLOB midpoint snapshot and the newest gap-filled trade hour;
- Manifold: the newest bet behind a price in the open builder's tables (pm_horizon_manifold.last_bet_ts).

build() joins the three parts (thr: venue and data-through time; mk: markets and settled; sc: scored and thin at h7).
main() makes them from the local tables; the daily refresh (pipeline/daily/now.py) from the venues' APIs and the
stored tables.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KWORK, TABLES, duck, t, write  # noqa: E402


def load_local(con) -> None:
    HS = TABLES / "pm_horizon_scored.parquet"
    con.execute(f"""create temp view thr as
          select 'kalshi' venue, max(last_ts) ts from read_parquet('{KWORK}/tape/hourly/2026-12-*.parquet')
          union all
          select 'polymarket', greatest(max(hour_ts) filter (where midpoint is not null),
                                        max(hour_ts + interval 1 hour) filter (where trades > 0))
          from {t('pm_price_hourly_polymarket')}
          union all
          select 'manifold', max(last_bet_ts) from {t('pm_horizon_manifold')}""")
    con.execute(f"""create temp view mk as
          select 'kalshi' venue, count(*) markets, count(*) filter (where settled_value is not null) settled from {t('pm_markets_kalshi')}
          union all select 'polymarket', count(*), count(*) filter (where status = 'resolved') from {t('pm_markets_polymarket')}
          union all select 'manifold', count(*), count(*) filter (where status = 'resolved') from {t('pm_markets_manifold')}""")
    con.execute(f"""create temp view sc as
          select venue, count(*) filter (where is_scored and not is_thin) scored_h7, count(*) filter (where is_scored and is_thin) thin_h7
          from '{HS}' where horizon = 'h7' group by 1""")


def build(con, emit) -> None:
    emit("""
        select venue, thr.ts::timestamptz data_through_ts, mk.markets, mk.settled, sc.scored_h7, sc.thin_h7, false is_sample
        from thr join mk using (venue) join sc using (venue) order by venue""", "pm_meta", ["venue"])


def main() -> None:
    con = duck()
    load_local(con)
    build(con, lambda sql, name, key: write(con, sql, name, key))
    print(con.execute(f"select * from '{TABLES / 'pm_meta.parquet'}'").fetchall())


if __name__ == "__main__":
    main()
