#!/data/data/com.termux/files/usr/bin/bash
# Task 095 (2026-12-17, v211): sua Xvfb, kiem tra bridge/EA, khoi dong engine.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task095_xvfb_bridge.sh
