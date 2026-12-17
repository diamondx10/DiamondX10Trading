#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2a (2026-12-18, v237): dong 3 chart khong mang EA,
# giu EURUSD + DX10Exec, chuan bi XAUUSD cho buoc 2b.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task119_charts_step2.sh
