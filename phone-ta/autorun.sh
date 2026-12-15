#!/data/data/com.termux/files/usr/bin/bash
# Task 024 (2026-12-15, v125): probe hunt round 2.
# Ong chu 20:49 SGT: light hunt, small targets, or a
# symbol with small lot value and low spread. Backfills
# USDJPY/AUDUSD/EURGBP, hunts mean-reversion + small-
# target trend families on 4 symbols, uploads results.
# DONE=1 when hunt uploads.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task024_probe.sh
