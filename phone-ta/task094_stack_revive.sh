#!/data/data/com.termux/files/usr/bin/bash
# Task 094 (2026-12-17, v210): khoi dong lai stack MT5 sau khi dien thoai tat qua dem.
# Theo mau supervisor Task 010: Xvfb :55 + terminal64 /portable + bridge cung phien proot.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task094-$STAMP.log"
SUPLOG="$HOME/mt5-supervisor-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 094 stack revive $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task094 $2" || echo "upload failed: $2"; }

echo "--- S1 Xvfb ---"
if pgrep -f "Xvfb :55" >/dev/null; then echo "Xvfb alive"; else
  rm -f /tmp/.X55-lock
  nohup Xvfb :55 -screen 0 1600x900x24 > "$HOME/xvfb-$STAMP.log" 2>&1 &
  sleep 5; pgrep -f "Xvfb :55" >/dev/null && echo "Xvfb started" || echo "Xvfb FAILED"
fi

echo "--- S2 supervisor (terminal + bridge same proot session) ---"
if pgrep -f "terminal64" >/dev/null; then echo "terminal already running"; else
  cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" 2>/dev/null
  cat > "$HOME/dx10_supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5
export DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable &
sleep 20
wine python -u "C:\\bridge_server.py" &
wait
SUP
  chmod +x "$HOME/dx10_supervisor.sh"
  nohup proot-distro login ubuntu -- bash "$HOME/dx10_supervisor.sh" > "$SUPLOG" 2>&1 &
  echo "supervisor launched"
fi

echo "--- S3 wait bridge port 18812 ---"
OK=0
for i in $(seq 1 40); do
  if python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; then OK=1; echo "port open after $((i*10))s"; break; fi
  sleep 10
done
[ "$OK" = "1" ] || { echo "BRIDGE PORT NEVER OPENED"; tail -20 "$SUPLOG"; UP "$LOG" "task094-$STAMP.txt"; exit 0; }

echo "--- S4 bridge diag ---"
python3 phone-ta/diag_bridge.py 2>&1 | tail -12

echo "--- S5 EA check ---"
python3 phone-ta/ea_probe.py 2>&1 | tail -12
ALIVE="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/dx10_alive.txt"
if [ -f "$ALIVE" ]; then
  AGE=$(( $(date +%s) - $(stat -c %Y "$ALIVE") ))
  echo "EA alive age ${AGE}s"
  [ "$AGE" -gt 60 ] && bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
else
  echo "EA alive file missing - attach"
  bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
fi

echo "--- S6 autotrading + engine ---"
bash phone-ta/autotrading_on.sh 2>&1 | tail -5
EPID=$(pgrep -f "live_android.py" | head -1)
if [ -z "$EPID" ]; then
  DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
  sleep 75
  tail -20 "$HOME/live-android-$STAMP.log"
fi
cat ta/node-heartbeat.json 2>/dev/null
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
echo "DONE=1"
UP "$LOG" "task094-$STAMP.txt"
true
