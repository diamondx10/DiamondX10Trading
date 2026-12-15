#!/data/data/com.termux/files/usr/bin/bash
# Task 024 (2026-12-15, v125): probe hunt round 2.
# Ong chu 20:49 SGT: "hunt nhe thoi, dat target nho, hoac
# tim mot symbol la gia tri lo nho, spread it". Round 1
# trend EURUSD: 0/864 passing. Round 2: mean-reversion +
# small-target trend families on EURUSD, USDJPY, AUDUSD,
# EURGBP (small lot value, tight spread on FTMO).
# Stage 1: stack ensure + test-mt5. Stage 2: backfill the
# three new symbols. Stage 3: hunt_probe.py -> upload
# hunt-probe json/txt. DONE=1 when hunt uploads.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
START_S=$(date +%s)
LOG="$HOME/probe-hunt-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 024 probe hunt round 2 $STAMP $(date -u +%FT%TZ) ==="
echo "--- battery ---"; termux-battery-status 2>/dev/null | head -20 || true
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task024 $2" || echo "upload failed: $2"; }
port_open() { python3 -c "
import socket,sys
s=socket.socket(); s.settimeout(3)
try: s.connect(('127.0.0.1',18812)); s.close(); sys.exit(0)
except Exception: sys.exit(1)"; }
BRIDGE_OK=0; HUNT_OK=0
declare -A BF_OK

echo "===== STAGE 1: stack ensure + test-mt5 ====="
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

echo "===== STAGE 2: backfill USDJPY AUDUSD EURGBP ====="
if [ "$BRIDGE_OK" = 1 ]; then
  for SYM in USDJPY AUDUSD EURGBP; do
    timeout -k 10 1400 python3 phone-ta/backfill_ftmo.py --symbol "$SYM" > "$HOME/probe-backfill-$SYM-$STAMP.log" 2>&1
    tail -8 "$HOME/probe-backfill-$SYM-$STAMP.log"
    if grep -q "$SYM M15: tong" "$HOME/probe-backfill-$SYM-$STAMP.log"; then BF_OK[$SYM]=1; else BF_OK[$SYM]=0; fi
    UP "$HOME/probe-backfill-$SYM-$STAMP.log" "probe-backfill-$SYM-$STAMP.txt"
    echo "BF_OK[$SYM]=${BF_OK[$SYM]}"
  done
fi

echo "===== STAGE 3: probe hunt round 2 ====="
timeout -k 10 900 python3 phone-ta/hunt_probe.py > "$HOME/probe-huntrun-$STAMP.log" 2>&1
tail -40 "$HOME/probe-huntrun-$STAMP.log"
if [ -f hunt-probe.json ]; then
  UP hunt-probe.json "hunt-probe-$STAMP.json"
  UP hunt-probe.txt "hunt-probe-$STAMP.txt"
  HUNT_OK=1
fi
UP "$HOME/probe-huntrun-$STAMP.log" "probe-huntrun-$STAMP.txt"
echo "HUNT_OK=$HUNT_OK"

echo "===== FINAL ====="
echo "BRIDGE_OK=$BRIDGE_OK HUNT_OK=$HUNT_OK (t+$(( $(date +%s) - START_S ))s)"
if [ "$HUNT_OK" = 1 ]; then echo "DONE=1"; else echo "DONE=0"; fi
UP "$LOG" "probe-hunt-$STAMP.txt"
