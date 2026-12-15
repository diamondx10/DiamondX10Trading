#!/bin/bash
# GUI Navigator session v2 (inside proot Ubuntu, DISPLAY :55).
# Task 044 hung at windowactivate --sync (no WM on Xvfb to
# ack activation) until timeout 124. This version: no --sync,
# every xdotool call wrapped in timeout 10, exit code echoed.
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
STAMP="$1"
PID=$(pgrep -f 'terminal6[4].exe' | head -1)
echo "terminal pid=$PID"
W=$(timeout 10 xdotool search --pid "$PID" | tail -1)
echo "terminal W=$W"
timeout 10 xdotool windowactivate "$W"; echo "activate-exit=$?"
sleep 1
timeout 10 xdotool mousemove 650 200 click 1; echo "click-exit=$?"
sleep 1
timeout 10 xdotool key ctrl+n; echo "key-exit=$?"
sleep 2
timeout 30 import -window root "/root/mt5-nav6-$STAMP.png"; echo "import-exit=$?"
ls -la "/root/mt5-nav6-$STAMP.png" 2>/dev/null || echo NO-PNG
