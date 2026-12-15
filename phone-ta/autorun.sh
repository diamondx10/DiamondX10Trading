#!/data/data/com.termux/files/usr/bin/bash
# Task 015 (2026-12-15, v116): drive the wizard
# Task 014 opened: type FTMO, Find your company,
# select result, Next; servers.dat check per
# step; cold /config login + bridge test if the
# scan registers FTMO, else GUI login attempt +
# account-type page screenshots for grounding.
# Task 014 (agent-20261215-1648, autorun EXIT:0,
# DONE=0 AUTH=0 SCAN_FTMO=0 t+125s): AI Assistant
# closed; Accounts menu (58,348) + first item
# (150,360) DID open the wizard (m2: "Select a
# company to open an account with") but the
# window-name gate reported WIZARD-NOT-FOUND and
# skipped it; GUI attempts hit the modal wizard
# (EXIT:3, password not typed); test-mt5 skipped;
# servers.dat 37652B SCAN_FTMO=0; port 18812
# OPEN; bridge initialize -10005; wizard still
# open at the final screenshot.
# Task 015: no name gate (screenshots + tree
# dumps judge presence); grounded wizard coords
# from m2: field (733,297), Find (1067,298), row
# (805,337), Next (1002,702). On "MT5 bridge
# OK": backfill, then XA-AW1 backtest if elapsed
# <1050s.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task015_scan.sh
