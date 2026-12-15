#!/data/data/com.termux/files/usr/bin/bash
# Task 019 (2026-12-15, v120): XA-AW1 FTMO-feed backtest
# chunk 3 of 4 (2025-07..2026-06).
# Task 018 (mt5-stack-20261215-1831, CHUNK_OK=1
# BRIDGE_OK=1 COVERAGE_OK=1 AUTH=1 months_ok=12
# months_failed=0 t+1230s) finished chunk 2
# (2024-07..2025-06): 30 trades, 15W/15L, +446.64 USD
# at desk 2500 = +11.91R; cumulative 18 months: 54
# trades, 28W/26L, +807.30 USD = +21.53R, zero failed
# months. Port 18812 OPEN at S0 and end; warm test-mt5
# "MT5 bridge OK: 300 M15 bars, 1200 H1 bars; last
# closed M15 2026-12-15 10:15:00+00:00 UTC close
# 3701.74"; MT5 logged in, Balance 10000.00 USD.
# Task 019 runs chunk 3 (12 months) with a cumulative
# chunk log uploaded after every month, a 1400s budget
# guard, and a 300s per-month timeout. Chunk 4
# (2026-07..2026-11) follows as Task 020. DONE stays
# 0 until all 35 months are aggregated against the
# 113 trades / +63.13R Dukascopy mark.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task019_backtest.sh
