#!/data/data/com.termux/files/usr/bin/bash
# Task 003 (2026-12-15): dismiss MT5 first-run account wizard
# (screenshot 07:36 showed it blocking IPC), retry test-mt5.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task003_cancel_wizard.sh
