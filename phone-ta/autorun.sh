#!/data/data/com.termux/files/usr/bin/bash
# Task 038 (2026-12-16, v141): quet phien ban MetaTrader5
# pip (5.0.5735 roi moi nhat), diag EURUSD+XAUUSD moi ban.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task038_mt5ver.sh
