#!/bin/bash
# Repeated plan+fetch of priority-1 markets while the Gamma sweep is still landing chunks, then priority 1 and 2
# over the full list, then the sports/crypto sample (priority 3).
cd "$(dirname "$0")/../.." || exit 1
PY="pipeline/.venv/bin/python -I"
L=data-local/work/polymarket
while ! grep -q ' done$' $L/gamma_markets.log; do
  $PY pipeline/polymarket/plan_prices.py && $PY pipeline/polymarket/clob_prices.py 4 1
  sleep 60
done
$PY pipeline/polymarket/plan_prices.py && $PY pipeline/polymarket/clob_prices.py 4 1
$PY pipeline/polymarket/clob_prices.py 4 3
echo ALL_DONE
