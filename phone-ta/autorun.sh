#!/data/data/com.termux/files/usr/bin/bash
# Task 014 (2026-12-15, v115): close the AI Assistant
# window, scan FTMO via the Accounts context menu
# (grounded coords), GUI login, bridge test; cold
# /config restart with the serialized-initialize
# bridge as fallback.
# Task 013 (agent-20261215-1606, autorun EXIT:0,
# DONE=0 AUTH=0 SCAN_FTMO=0 t+88s): port 18812
# OPEN, warm stack kept, battery 100% PLUGGED_AC
# FULL, network DNS+HTTPS 200 both sides. The
# wizard right-click (60,376) hit Expert Advisors
# instead of Accounts, opening the AI Assistant
# window (WebView2 error 08:06:48.254);
# servers.dat stayed 37652B SCAN_FTMO=0. GUI
# attempts A/B/C never verified a Login dialog
# with the AI Assistant window open, password not
# typed, test-mt5 skipped; backfill/backtest
# never ran. bridge.log showed two initialize
# retry loops interleaved (phone_ta TA loop +
# test-mt5) ending -10005 IPC timeout.
# Task 014: grounded coords (Accounts 58,348;
# expander 16,348; File 24,41; AI close X
# 1552,207; Login OK dialog+214,+196); close AI
# Assistant first (title-verified); wizard via
# Accounts menu (File menu fallback) with
# screenshot + servers.dat check per step; GUI
# login into a verified dialog, auth 240s;
# test-mt5; cold /config restart with the new
# bridge init lock as fallback. On "MT5 bridge
# OK": backfill, then XA-AW1 backtest if elapsed
# <1050s.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task014_scan.sh
