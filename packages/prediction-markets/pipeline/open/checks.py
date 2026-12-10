"""Checks on every table the open builder writes: key uniqueness, null keys, column types, rows and size.
Prints the results as a markdown block.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, db  # noqa: E402

KEYS = {
    "pm_markets_manifold": ["market_id"], "pm_events_manifold": ["event_id"],
    "pm_price_daily_manifold": ["market_id", "day_utc"], "pm_price_hourly_manifold": ["market_id", "hour_utc"],
    "pm_horizon_manifold": ["market_id", "horizon"], "pm_category_day_manifold": ["category", "day_utc"],
    "pm_category_map/manifold": ["venue_category"],
    "pm_fomc": ["meeting_date"], "pm_bls_releases": ["series", "reference_month"], "pm_midterms_2026": ["race_id"],
    "pm_news_daily": ["slug", "day_utc"], "pm_pageviews_daily": ["slug", "article", "day_utc"],
    "pm_weather_settle": ["station", "climate_date"], "pm_gjp": ["ifp_id", "answer_option", "horizon", "crowd"],
    "pm_credits": ["source"], "pm_tracked_questions": ["slug"],
}


def main():
    con = db()
    print("| table | rows | size MB | key | duplicate keys | null keys |")
    print("|---|---|---|---|---|---|")
    bad = []
    for t, k in KEYS.items():
        p = TABLES / f"{t}.parquet"
        if not p.exists():
            print(f"| {t} | missing | | | | |")
            bad.append(t)
            continue
        src = f"'{p}'"
        n = con.execute(f"select count(*) from {src}").fetchall()[0][0]
        kc = ", ".join(k)
        dup = con.execute(f"select count(*) from (select {kc} from {src} group by all having count(*) > 1)").fetchall()[0][0]
        nul = con.execute(f"select count(*) from {src} where " + " or ".join(f"{c} is null" for c in k)).fetchall()[0][0]
        if dup or nul:
            bad.append(t)
        print(f"| {t} | {n:,} | {p.stat().st_size / 1e6:.1f} | {kc} | {dup} | {nul} |")
    print()
    for t in KEYS:
        p = TABLES / f"{t}.parquet"
        if p.exists():
            cols = con.execute(f"describe select * from '{p}'").fetchall()
            print(f"{t}: " + ", ".join(f"{c[0]} {c[1]}" for c in cols))
    print("\nproblems:", bad or "none")


if __name__ == "__main__":
    main()
