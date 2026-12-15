#!/data/data/com.termux/files/usr/bin/bash
# Task 021 (2026-12-15, v122): Phase D device gates 2-3.
# Ong chu approved 2026-12-15 20:01 SGT after the FTMO-feed
# backtest final (114 trades, WR 50.9%, +49.89R, rolling
# pass 33/35): run check-only, then start the >=5 trading
# day shadow (observe mode, zero orders).
# Stage 1 stack ensure (warm preferred, cold supervisor
# only if port closed). Stage 2 test-mt5 gate. Stage 3
# run-live.sh --check-only gate ("config + health OK").
# Stage 4 start shadow detached (run-live.sh observe;
# it pkills phone_ta.py itself, live engine takes the TA
# writer lock on the FTMO feed). Stage 5 install the
# 30-min shadow uploader loop (shadow_report + log tail
# -> debug-logs/shadow-<stamp>.txt) and upload the first
# status. DONE=1 only when SHADOW_STARTED=1.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
START_S=$(date +%s)
LOG="$HOME/shadow-start-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 021 shadow start $STAMP $(date -u +%FT%TZ) ==="
echo "--- battery ---"; termux-battery-status 2>/dev/null | head -20 || true
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task021 $2" || echo "upload failed: $2"; }
port_open() { python3 -c "
import socket,sys
s=socket.socket(); s.settimeout(3)
try: s.connect(('127.0.0.1',18812)); s.close(); sys.exit(0)
except Exception: sys.exit(1)"; }
BRIDGE_OK=0; CHECK_OK=0; SHADOW_STARTED=0

echo "===== STAGE 1: stack ensure ====="
if port_open; then
  echo "port 18812 OPEN at S0 (warm stack kept)"
else
  echo "port closed: cold supervisor start"
  SUPLOG="$HOME/mt5-supervisor-$STAMP.log"
  ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
  timeout -k 5 30 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; wineserver -k' 2>&1 | tail -3 || true
  sleep 5
  cat > "$ROOTFS/root/dx10-supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5
export DISPLAY=:55
echo "supervisor start $(date -u +%FT%TZ)"
cd /root/.mt5/drive_c/Program\ Files/MetaTrader\ 5 2>/dev/null || cd "/root/.mt5/drive_c/Program Files/MetaTrader 5"
wine terminal64.exe /portable &
sleep 90
cd /root/.mt5/drive_c/users/root/AppData/Local/Programs/Python/Python311 2>/dev/null || true
wine python.exe C:\\bridge_server.py &
wait
SUP
  nohup proot-distro login ubuntu -- bash -lc 'bash /root/dx10-supervisor.sh' >> "$SUPLOG" 2>&1 &
  echo "supervisor session pid: $!"
  for i in $(seq 1 42); do
    sleep 10
    if port_open; then echo "port 18812 OPEN after ~$((i*10))s"; break; fi
  done
  port_open || echo "port still closed after cold start"
fi

echo "===== STAGE 2: test-mt5 gate ====="
if port_open; then
  timeout -k 10 600 python3 phone-ta/phone_ta.py --test-mt5 2>&1 | tail -5
  if timeout -k 10 300 python3 phone-ta/phone_ta.py --test-mt5 2>&1 | grep -q "MT5 bridge OK"; then BRIDGE_OK=1; fi
fi
echo "BRIDGE_OK=$BRIDGE_OK"

echo "===== STAGE 3: check-only gate ====="
if [ "$BRIDGE_OK" = 1 ]; then
  timeout -k 10 600 bash run-live.sh --check-only > "$HOME/check-only-$STAMP.log" 2>&1
  tail -25 "$HOME/check-only-$STAMP.log"
  grep -q "config + health OK" "$HOME/check-only-$STAMP.log" && CHECK_OK=1
  UP "$HOME/check-only-$STAMP.log" "check-only-$STAMP.txt"
fi
echo "CHECK_OK=$CHECK_OK"

echo "===== STAGE 4: start shadow (observe) ====="
if [ "$CHECK_OK" = 1 ]; then
  if pgrep -f "live_android.py" >/dev/null; then
    echo "live engine already running; keeping it"
    SHADOW_STARTED=1
  else
    nohup bash run-live.sh > "$HOME/dx10-shadow-$STAMP.log" 2>&1 &
    echo "shadow launcher pid: $!"
    sleep 240
    if pgrep -f "live_android.py" >/dev/null; then SHADOW_STARTED=1; fi
  fi
  echo "--- shadow launcher log tail ---"
  tail -30 "$HOME/dx10-shadow-$STAMP.log" 2>/dev/null || true
  echo "--- android-live.log tail ---"
  tail -40 logs/android-live.log 2>/dev/null || echo "no android-live.log yet"
fi
echo "SHADOW_STARTED=$SHADOW_STARTED"

echo "===== STAGE 5: shadow uploader loop ====="
if [ "$SHADOW_STARTED" = 1 ]; then
  cat > "$HOME/dx10-shadow-uploader.sh" <<'UPL'
#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
START_DATE="2026-12-15"
while true; do
  ST=$(date +%Y%m%d-%H%M)
  OUT="$HOME/shadow-status-$ST.txt"
  {
    echo "=== shadow status $ST $(date -u +%FT%TZ) ==="
    termux-battery-status 2>/dev/null | head -8
    python3 -c "
import socket,sys
s=socket.socket(); s.settimeout(3)
try: s.connect(('127.0.0.1',18812)); s.close(); print('port 18812 OPEN')
except Exception: print('port 18812 CLOSED')"
    if pgrep -f "live_android.py" >/dev/null; then echo "ENGINE_ALIVE=1"; else echo "ENGINE_ALIVE=0"; fi
    echo "--- shadow report ---"
    python3 phone-ta/shadow_report.py --from "$START_DATE" --to "$(date +%F)" 2>&1 | tail -80
    echo "--- android-live.log tail ---"
    tail -60 logs/android-live.log 2>/dev/null || echo "no android-live.log"
  } > "$OUT" 2>&1
  python3 phone-ta/gh_upload.py "$OUT" "debug-logs/shadow-$ST.txt" "shadow status $ST" || true
  sleep 1800
done
UPL
  chmod +x "$HOME/dx10-shadow-uploader.sh"
  if pgrep -f "dx10-shadow-uploader" >/dev/null; then
    echo "uploader already running"
  else
    nohup bash "$HOME/dx10-shadow-uploader.sh" > "$HOME/dx10-shadow-uploader.log" 2>&1 &
    echo "uploader pid: $!"
    sleep 20
  fi
fi

echo "===== FINAL ====="
echo "BRIDGE_OK=$BRIDGE_OK CHECK_OK=$CHECK_OK SHADOW_STARTED=$SHADOW_STARTED (t+$(( $(date +%s) - START_S ))s)"
if [ "$SHADOW_STARTED" = 1 ]; then echo "DONE=1"; else echo "DONE=0"; fi
UP "$LOG" "shadow-start-$STAMP.txt"
