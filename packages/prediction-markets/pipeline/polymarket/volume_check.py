"""Category totals against Gamma: for markets whose whole life is inside the on-chain dump (closed before
5 Oct 2026), Gamma's volumeNum against the chain's taker-side contracts and dollars, by category. Prints only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck

T = Path(sys.argv[1]) if len(sys.argv) > 1 else TABLES
c = duck()
print(c.sql(f"""
    select coalesce(category, 'all') category, count(*) markets,
           round(sum(volume_gamma) / 1e9, 3) gamma_bn, round(sum(notional_onchain_to_cutoff) / 1e9, 3) chain_contracts_bn,
           round(sum(premium_onchain_to_cutoff) / 1e9, 3) chain_premium_bn,
           round(sum(notional_onchain_to_cutoff) / sum(volume_gamma), 4) contracts_over_gamma,
           round(sum(volume_gamma) / sum(premium_onchain_to_cutoff), 3) gamma_over_premium
    from read_parquet('{T}/pm_markets_polymarket.parquet')
    where settled_ts < timestamp '2026-10-05' and notional_onchain_to_cutoff > 0 and volume_gamma > 0
      and first_trade_ts >= timestamp '2022-11-21'
    group by rollup (category) order by gamma_bn desc"""))
print(c.sql(f"""select round(sum(notional)/1e9,3) category_day_contracts_bn, round(sum(premium)/1e9,3) category_day_premium_bn
                from read_parquet('{T}/pm_category_day_polymarket.parquet')"""))
