"""Build pm_category_day_kalshi (Kalshi's own daily totals, checked against the tape) and
pm_category_day_harmonised_kalshi (the tape summed through pm_category_map).

pm_category_day_kalshi: day x Kalshi category, numbers from exchange-data daily.json, with the
same sums recomputed from the reduced trade tape (series mapped to a category with Kalshi's own
exchange-data series.json, the join Kalshi documents) and the gap between them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, WORK, duck  # noqa: E402

TAPE = WORK / "tape"
LEVEL = {  # Kalshi category -> harmonised category, at category level only (series-level splits are in the other table)
    "Sports": "sports", "Crypto": "crypto", "Exotics": "combos", "Commodities": "markets_finance",
    "Elections": "elections_us", "Financials": "markets_finance", "Economics": "economy", "Mentions": "culture",
    "Politics": "politics_us", "Climate and Weather": "weather_climate", "Entertainment": "culture",
    "Science and Technology": "science_tech", "Unmapped": "other", "Companies": "markets_finance",
    "Health": "science_tech", "World": "world", "Transportation": "other", "Social": "culture",
    "Business": "markets_finance", "Culture": "culture", "Education": "other",
}


def main() -> None:
    con = duck("4GB", 3)
    daily = json.loads((RAW / "exchange" / "daily.json").read_text())
    rows = []
    for d in daily["days"]:
        cats = set(d.get("categories", {})) | set(d.get("pm_oi", {}) or {})
        for c in sorted(cats):
            t = d["categories"].get(c)
            rows.append({"day": d["date"], "venue_category": c,
                         "exch_trades": t[0] if t else 0, "exch_contracts": float(t[1]) if t else 0.0,
                         "exch_premium": float(t[2]) if t else 0.0,
                         "exch_open_interest": (d.get("pm_oi") or {}).get(c)})
    con.register("ex_rows", pa.Table.from_pylist(rows))
    exs = json.loads((RAW / "exchange" / "series.json").read_text())
    con.register("ex_series", pa.Table.from_pylist([{"series": k, "xcat": v.get("category")} for k, v in exs.items()]))
    con.register("lvl", pa.Table.from_pylist([{"venue_category": k, "category_level": v} for k, v in LEVEL.items()]))
    con.execute(f"""create temp table ts as
        select s.day, coalesce(x.xcat, 'Unmapped') venue_category, sum(s.trades) trades, sum(s.contracts) contracts,
               sum(s.premium) premium, sum(s.markets_traded) markets_traded
        from read_parquet('{TAPE}/series/*.parquet') s left join ex_series x on x.series = s.report_ticker group by all""")
    con.execute(f"""create temp table ms as
        select s.day, coalesce(x.xcat, 'Unmapped') venue_category, sum(markets_active) markets_open,
               sum(markets_listed) markets_listed, sum(oi_not_final) oi_not_final
        from read_parquet('{TAPE}/mdsum/*.parquet') s left join ex_series x on x.series = s.report_ticker group by all""")
    days = con.execute(f"select count(*) from read_parquet('{TAPE}/series/*.parquet') group by day").fetchall()
    con.execute(f"""copy (
        select 'kalshi' venue, e.day::date as day, e.venue_category, coalesce(l.category_level, 'other') category,
               e.venue_category = 'Exotics' is_combo,
               e.exch_trades::bigint trades, e.exch_contracts contracts, e.exch_contracts notional, e.exch_premium premium,
               e.exch_open_interest open_interest, ms.markets_open, ms.markets_listed,
               ts.trades::bigint tape_trades, ts.contracts tape_contracts, ts.premium tape_premium,
               ts.markets_traded tape_markets_traded, ms.oi_not_final tape_open_interest,
               ts.trades - e.exch_trades gap_trades, ts.premium - e.exch_premium gap_premium,
               exists (select 1 from read_parquet('{TAPE}/series/*.parquet') q where q.day = e.day::date) tape_day_present
        from ex_rows e left join lvl l using (venue_category)
        left join ts on ts.day = e.day::date and ts.venue_category = e.venue_category
        left join ms on ms.day = e.day::date and ms.venue_category = e.venue_category
        order by day, venue_category) to '{TABLES}/pm_category_day_kalshi.parquet' (format parquet, compression zstd)""")
    # Harmonised: the tape summed through our own series map.
    con.execute(f"""copy (
        with cm as (select series_id, category, venue_category from read_parquet('{TABLES}/pm_category_map/kalshi.parquet')),
        t as (select s.day, coalesce(cm.category, case when s.is_combo then 'combos' else 'other' end) category,
                     sum(s.trades) trades, sum(s.contracts) contracts, sum(s.premium) premium, sum(s.markets_traded) markets_traded
              from read_parquet('{TAPE}/series/*.parquet') s left join cm on cm.series_id = s.report_ticker group by all),
        m as (select s.day, coalesce(cm.category, case when s.is_combo then 'combos' else 'other' end) category,
                     sum(markets_active) markets_open, sum(oi_not_final) open_interest
              from read_parquet('{TAPE}/mdsum/*.parquet') s left join cm on cm.series_id = s.report_ticker group by all)
        select 'kalshi' venue, coalesce(t.day, m.day) as day, coalesce(t.category, m.category) category,
               coalesce(t.category, m.category) = 'combos' is_combo,
               coalesce(t.trades, 0)::bigint trades, coalesce(t.contracts, 0) contracts, coalesce(t.contracts, 0) notional,
               coalesce(t.premium, 0) premium, m.open_interest, m.markets_open, t.markets_traded
        from t full outer join m on m.day = t.day and m.category = t.category
        order by day, category) to '{TABLES}/pm_category_day_harmonised_kalshi.parquet' (format parquet, compression zstd)""")
    print(con.execute(f"""select count(*), sum(trades), sum(tape_trades), sum(premium), sum(tape_premium),
        sum(abs(gap_trades)), count(*) filter (where gap_trades <> 0)
        from '{TABLES}/pm_category_day_kalshi.parquet' where tape_day_present""").fetchall(), len(days))


if __name__ == "__main__":
    main()
