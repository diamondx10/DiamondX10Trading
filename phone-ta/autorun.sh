#!/data/data/com.termux/files/usr/bin/bash
# Task 006 (2026-12-15): MT5 login + bridge recovery, conditional.
# Task 005's 11:17 screenshots show the first-run wizard dialog
# dismissed (s1: main terminal, no modal), but the terminal is
# still not logged in (Accounts empty, Market Watch 0/0, Journal
# stops at start lines). Task 006 tests the bridge, restarts it
# with current code on IPC failure, relaunches the terminal with
# a /config auto-login ini on any remaining failure, and on
# "MT5 bridge OK" runs backfill + XA-AW1 backtest. Uploads after
# every stage; all external calls use timeout -k.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task006_login.sh
