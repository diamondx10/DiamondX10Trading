#!/data/data/com.termux/files/usr/bin/bash
# Task 002 (2026-12-15): warm retry after the 02:41 round.
# Port 18812 opened but test-mt5 expired on cold-launch
# timeouts; terminal+bridge were left running warm. This task
# retries test-mt5 warm (client sync timeout now 900s), and on
# success runs backfill + backtest. It uploads its own log +
# screenshot to GitHub debug-logs/.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task002_warm.sh
