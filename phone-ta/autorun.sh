#!/data/data/com.termux/files/usr/bin/bash
# Task 004 (2026-12-15): dismiss the MT5 first-run wizard.
# The 07:36 screenshot proved the terminal is blocked by the
# modal "Select a company to open an account with" dialog, so
# every initialize() IPC-times-out (-10005) even warm. Task 004
# dismisses the wizard via X11 automation, retests, restarts
# the bridge with current code if needed, and as a last stage
# relaunches the terminal with a /config auto-login ini built
# from phone-ta/config.json. On "MT5 bridge OK" it runs
# backfill + XA-AW1 backtest and uploads log + screenshots.
# (Supersedes Task 003, whose warm branch would only repeat
# the failing warm retry.)
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task004_wizard.sh
