#!/data/data/com.termux/files/usr/bin/bash
# Task 031 + 032 (2026-12-16, v135): chay tuan tu — pin
# numpy<2 lan 2, roi tu debug bat AutoTrading qua handshake.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task031_numpy2.sh
bash phone-ta/task032_autotrading.sh
