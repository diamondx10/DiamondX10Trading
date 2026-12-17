#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v238): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, dong chart EURUSD.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task119_charts_step2b.sh
