#!/data/data/com.termux/files/usr/bin/bash
# Task 009 (2026-12-15, v110): cold-restart the whole Wine
# stack. Supersedes Task 008 (v109) before the phone pulled
# it: Task 007 ran to completion (agent-20261215-1246,
# autorun EXIT:124) and localized the hang inside the
# bridge->MT5 IPC call under wedged wineserver 15705
# (CPU 117:41; bridge.log frozen 2026-12-15T03:40:20Z;
# rpyc connected in 0.3s then hung). Task 009 revives Xvfb
# first (freshness-verified screenshot), hard-kills
# wineserver and clears its sockets, starts the terminal
# with /config auto-login requiring a NEW log start segment
# plus "authorized" (480s cap), starts the bridge with
# port-owner proof, runs test-mt5 500s FIRST, probes rpyc
# (420s cap) only on failure, then a direct MT5 probe
# bypassing the bridge. On "MT5 bridge OK": backfill +
# XA-AW1 backtest. Uploads after every stage; timeout -k
# everywhere so the 1800s autorun cap cannot eat Stage 4.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task009_stack.sh
