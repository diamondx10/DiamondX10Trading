#!/data/data/com.termux/files/usr/bin/bash
# Task 020 (2026-12-15, v121): XA-AW1 FTMO-feed backtest
# chunk 4 of 4, final (2026-07..2026-11).
# Task 019 (mt5-stack-20261215-1902, CHUNK_OK=1
# BRIDGE_OK=1 COVERAGE_OK=1 AUTH=1 months_ok=12
# months_failed=0 t+1240s) finished chunk 3
# (2025-07..2026-06): 40 trades, 17W/23L, +483.11 USD
# at desk 2500 = +12.88R; cumulative 30 months: 94
# trades, 45W/49L, +1290.41 USD = +34.41R, zero failed
# months. Port 18812 OPEN at S0 and end; warm test-mt5
# "MT5 bridge OK: 300 M15 bars, 1200 H1 bars; last
# closed M15 2026-12-15 10:45:00+00:00 UTC close
# 3700.16"; MT5 logged in, Balance 10000.00 USD.
# Task 020 runs the final 5 months with a cumulative
# chunk log uploaded after every month, a 1400s budget
# guard, and a 300s per-month timeout. After this
# chunk the watch job aggregates all 35 months
# against the 113 trades / +63.13R Dukascopy mark,
# runs the FTMO pass simulation, and reports to ong
# chu for his decision. DONE stays 0 until then.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task020_backtest.sh
