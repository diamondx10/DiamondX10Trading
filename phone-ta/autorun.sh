#!/data/data/com.termux/files/usr/bin/bash
# Task 013 (2026-12-15, v114): FTMO server scan
# first, then GUI login, then bridge test on a
# logged-in terminal.
# Task 012 (agent-20261215-1518, autorun EXIT:0,
# DONE=0 AUTH=0 t+1064s): port 18812 opened after
# ~60s (t+73s); test-mt5 FAILED (initialize 1/3
# raced the terminal start, -10003; 2/3 357s and
# 3/3 575s -10005 while the modal Login dialog was
# open); the GUI login verified the Login dialog
# (542,333 525x214), typed the len-15 password and
# clicked OK, the dialog closed -- yet the auth
# wait saw network_lines=0: zero Network attempts.
# servers.dat (37652B) holds no FTMO strings (ASCII
# search) and LastScanServer is empty, so
# FTMO-Server is unknown to the terminal and OK
# silently does nothing; the modal dialog also
# blocks the bridge IPC pipe. Battery 100%
# PLUGGED_AC FULL. Backfill/backtest never ran.
# Task 013: S0 network + servers.dat forensics
# (ASCII and UTF-16LE); warm-stack ensure (cold
# restart waits for the terminal MCP journal line
# before starting the bridge); Open-an-Account
# wizard scan for FTMO to populate servers.dat
# (verified windows, screenshot per step); GUI
# login into a verified dialog (OK corrected to
# dialog+235,+208, pre-OK screenshot, auth 240s);
# test-mt5 once authorized, or via the bridge if
# the scan populated servers.dat. On "MT5 bridge
# OK": backfill, then XA-AW1 backtest if elapsed
# <1050s. Worst failure path ~1760s of 1800s.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task013_scan.sh
