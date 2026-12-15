#!/data/data/com.termux/files/usr/bin/bash
# Task 022 (2026-12-15, v123): EU9 hunt + backtest first.
# Ong chu approved EU9 (EURUSD 0.01-lot probe tier beside
# XA-AW1) 20:15 SGT, then directed hunt + backtest before
# install/arm 20:16 SGT. Shadow (Task 021) is cancelled
# by his "bo qua shadow, vao chinh luon" directive.
# Stage 1: stop shadow engine + uploader if running,
# restore TA-only run.sh on the FTMO feed. Stage 2: stack
# ensure + test-mt5 gate. Stage 3: backfill EURUSD
# M15/H1/D1 from 2024-01-01. Stage 4: hunt_eu9.py
# (pre-registered probe bars) -> upload hunt-eu9 json/txt.
# The hunt winner detail is the full-period backtest with
# monthly R and $ at 0.01 lot. DONE=1 when hunt uploads.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
START_S=$(date +%s)
LOG="$HOME/eu9-hunt-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 022 EU9 hunt $STAMP $(date -u +%FT%TZ) ==="
echo "--- battery ---"; termux-battery-status 2>/dev/null | head -20 || true
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task022 $2" || echo "upload failed: $2"; }
port_open() { python3 -c "
import socket,sys
s=socket.socket(); s.settimeout(3)
try: s.connect(('127.0.0.1',18812)); s.close(); sys.exit(0)
except Exception: sys.exit(1)"; }
BRIDGE_OK=0; BACKFILL_OK=0; HUNT_OK=0

echo "===== STAGE 1: stop shadow, restore TA-only ====="
pkill -f "live_android.py" 2>/dev/null && echo "shadow engine stopped" || echo "no shadow engine running"
pkill -f "dx10-shadow-uploader" 2>/dev/null && echo "shadow uploader stopped" || echo "no shadow uploader"
sleep 5
if pgrep -f "phone_ta.py" >/dev/null; then
  echo "phone_ta already running"
else
  nohup bash run.sh </dev/null > "$HOME/dx10-ta-$STAMP.log" 2>&1 &
  echo "TA-only run.sh relaunched pid: $!"
  sleep 30
  tail -15 "$HOME/dx10-ta-$STAMP.log" 2>/dev/null || true
fi

echo "===== STAGE 2: stack ensure + test-mt5 ====="
if port_open; then
  echo "port 18812 OPEN (warm)"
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
cd "/root/.mt5/drive_c/Program Files/MetaTrader 5"
wine terminal64.exe /portable &
sleep 90
wine python.exe C:\\bridge_server.py &
wait
SUP
  nohup proot-distro login ubuntu -- bash -lc 'bash /root/dx10-supervisor.sh' >> "$SUPLOG" 2>&1 &
  echo "supervisor pid: $!"
  for i in $(seq 1 42); do
    sleep 10
    if port_open; then echo "port OPEN after ~$((i*10))s"; break; fi
  done
fi
if port_open; then
  if timeout -k 10 600 python3 phone-ta/phone_ta.py --test-mt5 2>&1 | grep -q "MT5 bridge OK"; then BRIDGE_OK=1; fi
fi
echo "BRIDGE_OK=$BRIDGE_OK"

echo "===== STAGE 3: backfill EURUSD ====="
if [ "$BRIDGE_OK" = 1 ]; then
  timeout -k 10 1400 python3 phone-ta/backfill_ftmo.py --symbol EURUSD > "$HOME/eu9-backfill-$STAMP.log" 2>&1
  tail -20 "$HOME/eu9-backfill-$STAMP.log"
  grep -q "EURUSD M15: tong" "$HOME/eu9-backfill-$STAMP.log" && BACKFILL_OK=1
  UP "$HOME/eu9-backfill-$STAMP.log" "eu9-backfill-$STAMP.txt"
fi
echo "BACKFILL_OK=$BACKFILL_OK"

echo "===== STAGE 4: EU9 hunt + winner backtest ====="
if [ "$BACKFILL_OK" = 1 ]; then
  timeout -k 10 900 python3 phone-ta/hunt_eu9.py > "$HOME/eu9-hunt-run-$STAMP.log" 2>&1
  tail -20 "$HOME/eu9-hunt-run-$STAMP.log"
  if [ -f hunt-eu9.json ]; then
    UP hunt-eu9.json "hunt-eu9-$STAMP.json"
    UP hunt-eu9.txt "hunt-eu9-$STAMP.txt"
    HUNT_OK=1
  fi
fi
echo "HUNT_OK=$HUNT_OK"

echo "===== FINAL ====="
echo "BRIDGE_OK=$BRIDGE_OK BACKFILL_OK=$BACKFILL_OK HUNT_OK=$HUNT_OK (t+$(( $(date +%s) - START_S ))s)"
if [ "$HUNT_OK" = 1 ]; then echo "DONE=1"; else echo "DONE=0"; fi
UP "$LOG" "eu9-hunt-$STAMP.txt"
