"""Checks every Kalshi table: rows, size on disk, key uniqueness, null keys and column types.

Usage: table_stats.py  (prints one block per table; exits non-zero if a key is not unique)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck  # noqa: E402

KEYS = {
    "pm_markets_kalshi": ["market_id"],
    "pm_events_kalshi": ["event_id"],
    "pm_market_rules_kalshi": ["market_id"],
    "pm_price_daily_kalshi": ["market_id", "day"],
    "pm_price_hourly_kalshi": ["market_id", "hour_ts"],
    "pm_horizon_kalshi": ["market_id", "horizon"],
    "pm_category_day_kalshi": ["day", "venue_category"],
    "pm_category_day_harmonised_kalshi": ["day", "category"],
    "pm_trades_taker_sample": ["trade_id"],
    "pm_combo_day_kalshi": ["day", "collection"],
    "pm_combo_sample_kalshi": ["combo_id"],
    "pm_combo_legs_kalshi": ["combo_id", "leg_index"],
    "pm_combo_trades_kalshi": ["trade_id"],
    "pm_combo_vs_legs_kalshi": ["combo_id", "hour_ts"],
    "pm_category_map/kalshi": ["series_id"],
}


def main() -> None:
    con = duck("4GB", 3)
    bad = 0
    for name, key in KEYS.items():
        p = TABLES / f"{name}.parquet"
        d = TABLES / name
        if p.exists():
            src, size = f"'{p}'", p.stat().st_size
        elif d.is_dir() and list(d.glob("*.parquet")):
            src, size = f"'{d}/*.parquet'", sum(f.stat().st_size for f in d.glob("*.parquet"))
        else:
            print(f"{name}: missing")
            continue
        k = ", ".join(key)
        n, nk, nnull = con.execute(f"""select count(*), count(distinct ({k})),
            count(*) filter (where {' or '.join(c + ' is null' for c in key)}) from read_parquet({src})""").fetchone()
        types = con.execute(f"describe select * from read_parquet({src})").fetchall()
        ok = n == nk and nnull == 0
        bad += not ok
        print(f"{name}: rows={n:,} size={size / 1e6:,.1f} MB key=({k}) unique={n == nk} null_keys={nnull}")
        print("   ", ", ".join(f"{t[0]}:{t[1]}" for t in types))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
