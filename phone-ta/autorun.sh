#!/data/data/com.termux/files/usr/bin/bash
# Task 001 (2026-12-15): full MT5 bring-up round with v100
# diagnostics (bridge.log trace + display screenshot upload).
# The debug script uploads its own log + screenshot to GitHub.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/debug_mt5.sh
