#!/data/data/com.termux/files/usr/bin/bash
# Task 005 (2026-12-15): recover stranded 09:52 evidence and
# dismiss the MT5 wizard hang-proof. The 09:52 run hung in its
# dismiss stage until the agent cap killed it (EXIT:124) with
# no upload; bridge still IPC-times-out (-10005), port 18812
# OPEN, wizard screenshot unchanged (82238 bytes). Task 005
# uploads the stranded files, probes X11 tools without apt-get,
# dismisses via ctypes libX11/libXtst, uploads after every
# stage, then one time-boxed test-mt5 (backfill + backtest on
# "MT5 bridge OK"). All external calls use timeout -k.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task005_recover.sh
