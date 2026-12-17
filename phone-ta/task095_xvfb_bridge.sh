#!/data/data/com.termux/files/usr/bin/bash
# Task 095 (2026-12-17, v211): bridge port mo nhung diag treo, Xvfb FAILED - sua Xvfb + tiep tuc stack.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task095-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 095 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task095 $2" || echo "upload failed: $2"; }

echo "--- battery ---"
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
echo "--- processes ---"
ps aux 2>/dev/null | grep -E "Xvfb|terminal64|bridge_server|wineserver|live_android" | grep -v grep || true
echo "--- xvfb log ---"
ls -t "$HOME"/xvfb-*.log 2>/dev/null | head -1 | xargs -r tail -10

echo "--- fix Xvfb ---"
if ! pgrep -f "Xvfb :55" >/dev/null; then
  rm -f /tmp/.X55-lock /tmp/.X11-unix/X55
  nohup Xvfb :55 -screen 0 1600x900x24 > "$HOME/xvfb-$STAMP.log" 2>&1 &
  sleep 6
  pgrep -f "Xvfb :55" >/dev/null && echo "Xvfb started" || { echo "Xvfb still FAILED"; tail -10 "$HOME/xvfb-$STAMP.log"; }
fi

echo "--- bridge port + diag (timeout) ---"
python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close(); print('port open')" 2>/dev/null || echo "port closed"
timeout 120 python3 phone-ta/diag_bridge.py 2>&1 | tail -12
echo "diag exit=$?"

echo "--- EA ---"
timeout 120 python3 phone-ta/ea_probe.py 2>&1 | tail -12
ALIVE="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/dx10_alive.txt"
if [ -f "$ALIVE" ]; then
  AGE=$(( $(date +%s) - $(stat -c %Y "$ALIVE") )); echo "EA alive age ${AGE}s"
  [ "$AGE" -gt 60 ] && timeout 300 bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
else
  echo "EA alive missing"; timeout 300 bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
fi

echo "--- autotrading + engine ---"
timeout 120 bash phone-ta/autotrading_on.sh 2>&1 | tail -5
EPID=$(pgrep -f "live_android.py" | head -1)
if [ -z "$EPID" ]; then
  DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
  sleep 75; tail -20 "$HOME/live-android-$STAMP.log"
fi
cat ta/node-heartbeat.json 2>/dev/null
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
echo "DONE=1"
UP "$LOG" "task095-$STAMP.txt"
true
