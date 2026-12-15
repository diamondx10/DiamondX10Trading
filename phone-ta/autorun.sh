#!/data/data/com.termux/files/usr/bin/bash
# Task 032 + 033 (2026-12-16, v136): debug AutoTrading qua
# handshake, roi probe order_check truc tiep trong Wine
# Python (numpy da <2 nhung van -2).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task032_autotrading.sh
bash phone-ta/task033_probe.sh
