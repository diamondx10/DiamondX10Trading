#!/data/data/com.termux/files/usr/bin/bash
# Task 010 (2026-12-15, v111): single-supervisor Wine stack.
# Task 009 ran to completion (agent-20261215-1321, autorun
# EXIT:0, DONE=0 at t+854s): Xvfb revived and the terminal
# relaunched with /config (MCP 127.0.0.1:22346) but never
# authorized (journal last entry 05:26:34, no Network
# lines, Market Watch 0/0), and the bridge wine client in
# its own proot session could not attach to wineserver
# 15131 ("a wine server seems to be running, but I cannot
# connect to it"), so port 18812 never opened in 300s and
# test-mt5 FAILED (Connection refused). Task 010 dumps
# wineserver socket forensics first (socket dirs, /proc
# state, WINEPREFIX dev/ino from two proot invocations,
# +server attach attempt, servers.dat FTMO presence, full
# journal), then runs terminal64 and bridge_server.py as
# wine clients inside ONE supervisor proot session (same-
# session attach check logged), drops the /config wait
# (test-mt5 does initialize -> login -> rates through the
# bridge), waits for port 18812 with fail-fast, runs
# test-mt5 500s, probes rpyc only when the port is open,
# and on "MT5 bridge OK" runs backfill + XA-AW1 backtest.
# The supervisor stays running after the task. Uploads
# after every stage; timeout -k everywhere so the 1800s
# autorun cap cannot eat Stage 4.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task010_stack.sh
