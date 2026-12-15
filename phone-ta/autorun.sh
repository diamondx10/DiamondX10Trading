#!/data/data/com.termux/files/usr/bin/bash
# Task 018 (2026-12-15, v119): XA-AW1 FTMO-feed backtest
# chunk 2 of 4 (2024-07..2025-06).
# Task 017 (agent-20261215-1804, autorun EXIT:0, DONE=0
# BRIDGE_OK=1 BACKFILL_OK=1 BACKTEST_OK=0 TZ_OK=1 AUTH=1
# t+697s) finished the data path: "MT5 bridge OK: 300
# M15 bars, 1200 H1 bars; last closed M15 2026-12-15
# 09:45:00+00:00 UTC close 3703.79"; backfill EXIT:0
# (88241 bars, failed_chunks=0; M15 69972, H1 17505,
# D1 764); port 18812 OPEN; MT5 logged in, Balance
# 10000.00 USD. But the backtest hit its 650s stage
# timeout (EXIT:124 at t+693s) after 2024-01..2024-06:
# ~106s/month on the phone means 35 months (~3700s)
# cannot fit one autorun (agent_loop cap 1800s). The 6
# finished months total 24 trades (13W/11L), +360.66 USD
# at desk 2500 = +9.62R, zero failed months.
# Task 018 runs chunk 2 (12 months) with a cumulative
# chunk log uploaded after every month, a 1400s budget
# guard, and a 300s per-month timeout. Chunks 3-4
# (2025-07..2026-11) follow as Tasks 019/020. DONE stays
# 0 until all 35 months are aggregated against the
# 113 trades / +63.13R Dukascopy mark.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task018_backtest.sh
