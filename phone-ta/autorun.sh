#!/data/data/com.termux/files/usr/bin/bash
# Task 008 (2026-12-15): cold-restart the whole Wine stack.
# Task 006 ended with only phone_ta and wineserver alive:
# Xvfb :55 died mid-task (screenshots s1/s2/final re-uploaded
# the stale s0 PNG, mtime frozen 03:34), so the /config
# terminal relaunch had no display and never logged a start,
# and no bridge survived. Task 008 revives Xvfb first (with a
# freshness-verified screenshot), resets wineserver, starts
# the terminal with /config auto-login requiring a NEW log
# start segment plus "authorized", starts the bridge with
# port-owner proof, probes rpyc stepwise, and on failure runs
# a direct MT5 probe bypassing the bridge. On "MT5 bridge
# OK": backfill + XA-AW1 backtest. Uploads after every stage;
# all external calls use timeout -k.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task008_stack.sh
