#!/data/data/com.termux/files/usr/bin/bash
# Task 016 (2026-12-15, v117): log in with the FTMO
# servers Task 015's wizard scan registered: cold
# /config restart first, then wizard Connect with
# an existing trade account (grounded coords), then
# GUI login with corrected menu/account coords.
# Task 015 (agent-20261215-1700, autorun EXIT:0,
# DONE=0 AUTH=0 SCAN_FTMO=0 t+185s): wizard Find
# found FTMO Global Markets Ltd (w2/w3), journal
# Broker lines FTMO-Server/2/3/5/Demo 09:02:23Z,
# servers.dat 37652 -> 58944 bytes (string search
# false negative), w4 account-type page with
# Server FTMO-Server3 and empty Login/Password;
# GUI clicks missed (server row (90,366), menu
# separator (150,380), File Profiles). Port 18812
# OPEN; bridge initialize -10005; Network
# '510370736': connection to FTMO-Server lost
# 09:03:29.558. Grounded: Connect radio (502,537),
# Login (650,564), Password (650,592), Server
# (709,620), arrow (824,620), Next (1002,703);
# Accounts Login item (176,394); File Login item
# (122,412); account row (112,384). On "MT5 bridge
# OK": backfill, then XA-AW1 backtest if elapsed
# <1050s.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task016_scan.sh
