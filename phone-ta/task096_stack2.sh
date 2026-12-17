#!/data/data/com.termux/files/usr/bin/bash
# Task 096 (2026-12-17, v212): Xvfb chay trong proot (Task 095 sai o Termux native).
# Supervisor tach phien bang setsid de agent timeout khong giet stack.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task096-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 096 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task096 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- Xvfb in proot ---"
if ps aux 2>/dev/null | grep -E 'Xvfb :55' | grep -v grep >/dev/null; then echo "Xvfb alive"; else
  rm -f "$ROOTFS/tmp/.X55-lock"
  setsid nohup proot-distro login ubuntu -- bash -lc 'Xvfb :55 -screen 0 1600x900x24' > "$HOME/mt5-xvfb-$STAMP.log" 2>&1 &
  sleep 8
  ps aux 2>/dev/null | grep -E 'Xvfb :55' | grep -v grep >/dev/null && echo "Xvfb started" || { echo "Xvfb FAILED"; tail -5 "$HOME/mt5-xvfb-$STAMP.log"; }
fi

echo "--- supervisor terminal+bridge (detached) ---"
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" 2>/dev/null
cat > "$HOME/dx10_supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5
export DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable &
sleep 25
wine python -u "C:\\bridge_server.py" &
wait
SUP
chmod +x "$HOME/dx10_supervisor.sh"
setsid nohup proot-distro login ubuntu -- bash "$HOME/dx10_supervisor.sh" > "$HOME/mt5-supervisor-$STAMP.log" 2>&1 &
echo "supervisor launched"

echo "--- wait bridge port ---"
OK=0
for i in $(seq 1 30); do
  if python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; then OK=1; echo "port open after $((i*10))s"; break; fi
  sleep 10
done
[ "$OK" = "1" ] || { echo "PORT NEVER OPENED"; tail -20 "$HOME/mt5-supervisor-$STAMP.log"; UP "$LOG" "task096-$STAMP.txt"; exit 0; }

echo "--- diag (timeout 180) ---"
timeout 180 python3 phone-ta/diag_bridge.py 2>&1 | tail -12

echo "--- EA ---"
timeout 180 python3 phone-ta/ea_probe.py 2>&1 | tail -12
ALIVE="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/dx10_alive.txt"
AGE=99999; [ -f "$ALIVE" ] && AGE=$(( $(date +%s) - $(stat -c %Y "$ALIVE") ))
echo "EA alive age ${AGE}s"
[ "$AGE" -gt 60 ] && timeout 300 bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5

echo "--- autotrading + engine ---"
timeout 120 bash phone-ta/autotrading_on.sh 2>&1 | tail -5
EPID=$(pgrep -f "live_android.py" | head -1)
if [ -z "$EPID" ]; then
  setsid nohup env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
  sleep 75; tail -20 "$HOME/live-android-$STAMP.log"
fi
cat ta/node-heartbeat.json 2>/dev/null
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
echo "DONE=1"
UP "$LOG" "task096-$STAMP.txt"
true
