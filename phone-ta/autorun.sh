#!/data/data/com.termux/files/usr/bin/bash
# Task 022 (2026-12-15, v123): EU9 hunt + backtest first.
# Ong chu approved EU9 20:15 SGT, then directed hunt +
# backtest before install/arm 20:16 SGT; shadow cancelled
# by his directive. Stops the shadow engine, restores
# TA-only, backfills EURUSD from the FTMO feed, runs the
# pre-registered EU9 hunt (winner detail = full backtest
# with monthly R and $ at 0.01 lot) and uploads results.
# DONE=1 when hunt uploads.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task022_eu9.sh
