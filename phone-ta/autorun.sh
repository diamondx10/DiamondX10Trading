#!/data/data/com.termux/files/usr/bin/bash
# Task 025 (2026-12-15, v126): sample live FTMO spreads
# for probe symbols (ong chu asked 22:02 SGT). Samples
# symbol_info spread every 30s x21 (~10 min) for
# EURUSD/AUDUSD/USDJPY/EURGBP/XAUUSD, uploads results.
# DONE=1 on upload.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task025_spread.sh
