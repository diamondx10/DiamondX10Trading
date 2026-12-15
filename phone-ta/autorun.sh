#!/data/data/com.termux/files/usr/bin/bash
# Task 021 (2026-12-15, v122): Phase D gates 2-3 approved
# by ong chu 20:01 SGT after FTMO-feed backtest final
# (114 trades, WR 50.9%, +49.89R, rolling pass 33/35,
# worst min $9,350.96; Dukascopy mark 113/+63.13R).
# Runs check-only, then starts the >=5 trading day
# shadow in observe mode (zero orders) plus a 30-min
# status uploader to debug-logs/shadow-<stamp>.txt.
# DONE=1 only when SHADOW_STARTED=1.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task021_shadow.sh
