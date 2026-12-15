#!/data/data/com.termux/files/usr/bin/bash
# Task 003 (2026-12-15): resume after a long silence.
# Task 002 was pushed ~02:56 SGT; no agent log by 07:46 SGT,
# so the loop likely stopped and the warm terminal/bridge
# from the 02:41 round may be dead. Task 003 self-selects:
# warm retry if bridge+terminal are still alive, otherwise
# the full cold debug path (v102). On "MT5 bridge OK" the
# chosen path continues to backfill + XA-AW1 backtest and
# uploads log + screenshot to debug-logs/.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task003_resume.sh
