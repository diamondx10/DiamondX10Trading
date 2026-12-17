#!/data/data/com.termux/files/usr/bin/bash
# Task 110 (2026-12-17, v227): chan doan BLOCKED-MARGIN AUDUSD.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task110_margin_diag.sh
