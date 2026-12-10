#!/bin/bash
# The Polymarket build, in order. Every fetch step is resumable (its checkpoint files sit under
# data-local/work/polymarket/), so a rerun only does what is missing. Long fetches were run in the background with
# their logs in the same folder.
set -euo pipefail
cd "$(dirname "$0")/../.."
PY="pipeline/.venv/bin/python -I"
P=pipeline/polymarket

$PY $P/gamma_priority.py                          # priority markets by tag, so price fetching can start early
$PY $P/gamma_markets.py 7760000 4                 # every market, by id blocks (closed=any)
$PY $P/dump_pass.py 2022-11-20 2026-04-04         # on-chain fills, read remotely (two halves run side by side)
$PY $P/dump_pass.py 2026-04-04 2026-10-05
$PY $P/derive_dump.py                             # after-99, wash, pm_wallet_market_day, pm_wallet_flags, pm_whale_2024
$P/run_prices.sh                                  # CLOB midpoints (plan + fetch, priority order; the run used tiers 1 and 3)
$PY $P/gap_trades.py                              # Data API trades after 4 Oct 2026 for work/gap/targets.parquet
$PY $P/build_markets.py --preview                 # market list so resolutions know what to ask
$PY $P/resolutions.py --preview 4
$PY $P/build_markets.py                           # pm_markets, pm_events, pm_category_map part
$PY $P/resolutions.py 4                           # any conditions the full list adds
$PY $P/build_markets.py
$PY $P/tail_hourly.py                             # last three days hourly for small priority markets closing after 4 Oct
$PY $P/build_prices.py                            # daily, hourly, horizon, category-day
$PY $P/check_tables.py                            # keys, types, counts, sizes
$PY $P/spot_checks.py                             # five markets against Polymarket's API and page
$PY $P/volume_check.py                            # chain against Gamma volume by category
