"""Key uniqueness, column types, nulls in keys, row counts and sizes for every Polymarket table.
Usage: check_tables.py [tables_dir]. Exits non-zero if a key is duplicated or null.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck

T = Path(sys.argv[1]) if len(sys.argv) > 1 else TABLES
KEYS = {
    "pm_markets_polymarket": ["market_id"],
    "pm_events_polymarket": ["event_id"],
    "pm_price_daily_polymarket": ["market_id", "day"],
    "pm_price_hourly_polymarket": ["market_id", "hour_ts"],
    "pm_horizon_polymarket": ["market_id", "horizon"],
    "pm_category_day_polymarket": ["category", "day"],
    "pm_wallet_market_day": ["market_id", "day"],
    "pm_wallet_flags": ["method", "month"],
    "pm_whale_2024": ["day", "wallet_id", "market_id"],
    "pm_category_map/polymarket": ["key_type", "key"],
}


def main():
    c = duck()
    bad = 0
    for name, key in KEYS.items():
        f = T / f"{name}.parquet"
        if not f.exists():
            print(f"{name}: MISSING")
            bad += 1
            continue
        k = ", ".join(f'"{x}"' for x in key)
        n = c.execute(f"select count(*) from read_parquet('{f}')").fetchone()[0]
        # month is null on the all-time rows of pm_wallet_flags, by design: compare with nulls as values
        dup = c.execute(f"select count(*) from (select {k} from read_parquet('{f}') group by all having count(*) > 1)").fetchone()[0]
        nullk = 0 if name == "pm_wallet_flags" else c.execute(
            f"select count(*) from read_parquet('{f}') where " + " or ".join(f'"{x}" is null' for x in key)).fetchone()[0]
        size = f.stat().st_size / 1e6
        types = c.execute(f"describe select * from read_parquet('{f}')").fetchall()
        print(f"{name}: rows {n:,} size {size:,.1f} MB key ({', '.join(key)}) duplicates {dup} null keys {nullk}")
        print("   " + ", ".join(f"{t[0]} {t[1]}" for t in types))
        bad += (dup > 0) + (nullk > 0)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
