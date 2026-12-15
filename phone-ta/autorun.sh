#!/data/data/com.termux/files/usr/bin/bash
# Task 007 (2026-12-15): localize the MT5 IPC hang.
# Task 006 stage 2 restarted the bridge, but bridge.log gained
# no new lines during the 360s test (no attempt-start, no v102
# heartbeat) and the port reported OPEN after ~0s, so the
# restart itself is unverified. Task 007 snapshots the port
# owner and bridge stdout logs, tests with an 850s budget,
# restarts the bridge with proof the port closes and the owner
# pid changes, probes rpyc stepwise, probes MT5 directly under
# wine python bypassing the bridge, and relaunches the terminal
# with /config auto-login only if still unauthorized. On
# "MT5 bridge OK": backfill + XA-AW1 backtest. Uploads after
# every stage; all external calls use timeout -k.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task007_ipc.sh
