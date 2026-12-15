#!/data/data/com.termux/files/usr/bin/bash
# Task 023 (2026-12-15, v124): EU9 hunt retry.
# Task 022 failed because backfill_ftmo.py let config
# mt5_symbol (XAUUSD) override --symbol EURUSD; v124 fixes
# the precedence so the explicit flag wins. Reruns the EU9
# sequence: confirm TA-only, backfill EURUSD from the FTMO
# feed with a coverage gate, run the pre-registered EU9
# hunt (winner detail = full backtest with monthly R and
# $ at 0.01 lot) and upload results. DONE=1 when hunt
# uploads.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task023_eu9fix.sh
