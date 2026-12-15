#!/bin/bash
# GUI Navigator session (runs inside proot Ubuntu, DISPLAY :55).
# Single-session pattern that worked in Task 041: enumerate
# windows, activate terminal, click EURUSD chart, Ctrl+N,
# screenshot. Prints exit code after every step.
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
STAMP="$1"
echo "xvfb: $(pgrep -a Xvfb | head -1)"
PID=$(pgrep -f 'terminal6[4].exe' | head -1)
echo "terminal pid=$PID"
for W in $(xdotool search --name '.*' 2>/dev/null); do
  echo "W=$W name=[$(xdotool getwindowname "$W" 2>/dev/null)] pid=$(xdotool getwindowpid "$W" 2>/dev/null) geo=$(xdotool getwindowgeometry "$W" 2>/dev/null | tr '\n' ' ')"
done
W=$(xdotool search --pid "$PID" | tail -1)
echo "terminal W=$W"
xdotool windowactivate --sync "$W"; echo "activate-exit=$?"
sleep 1
xdotool mousemove 650 200 click 1; echo "click-exit=$?"
sleep 1
xdotool key ctrl+n; echo "key-exit=$?"
sleep 2
import -window root "/root/mt5-nav5-$STAMP.png"; echo "import-exit=$?"
ls -la "/root/mt5-nav5-$STAMP.png" 2>/dev/null || echo NO-PNG
