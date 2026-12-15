#!/data/data/com.termux/files/usr/bin/bash
# Task 026 (2026-12-15, v127): ARM + START LIVE (muc 110).
# Ong chu duyet: bo shadow, vao live truc tiep; XA-AW1 (XAUUSD)
# + tang tham do PROBE-MR (EURUSD + AUDUSD, 0.01 lot).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task026_live.sh
