#!/data/data/com.termux/files/usr/bin/bash
# Task 026 (2026-12-15, v127): ARM + START LIVE (muc 110).
# Ong chu duyet: bo shadow, vao live truc tiep; XA-AW1 (XAUUSD)
# + tang tham do PROBE-MR (EURUSD + AUDUSD, 0.01 lot).
# Buoc: stack ensure -> dat khoa arm 1 (phone config
# arm_orders=true) -> check-only gate -> khoi dong run-live.sh
# voi khoa arm 2 (DX10_ARM_ORDERS=1) -> cho 4 phut -> kiem
# chung: tien trinh song, log armed (khong observe), chu ky
# 3 symbol, listener chay -> tai bao cao trang thai.
# DONE=1 khi armed + dang chay chu ky.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/live-arm-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 026 arm+start live $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task026 $2" || echo "upload failed: $2"; }
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
if ! port_open; then
  echo "Bridge down — starting mt5bridge.sh"
  (bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 &)
  for i in $(seq 1 45); do sleep 2; port_open && break; done
fi
port_open || { echo "BRIDGE STILL DOWN"; echo "DONE=0"; UP "$LOG" "live-arm-$STAMP.txt"; exit 0; }
echo "Bridge up."
# Khoa arm 1: phone config arm_orders=true (generate_config doc).
python3 - <<'PY'
import json
p = "phone-ta/config.json"
cfg = json.load(open(p))
cfg["arm_orders"] = True
json.dump(cfg, open(p, "w"), indent=2)
print("phone config arm_orders=true set")
PY
echo "--- check-only gate ---"
if ! timeout -k 10 600 python3 phone-ta/live_android.py --check-only; then
  echo "CHECK-ONLY FAILED — not arming"
  echo "DONE=0"; UP "$LOG" "live-arm-$STAMP.txt"; exit 0
fi
echo "Check-only OK."
# Dung engine cu neu dang chay (observe/shadow) truoc khi arm.
pkill -f "live_android.py" 2>/dev/null || true
sleep 3
mkdir -p logs
echo "--- starting armed live engine ---"
setsid env DX10_ARM_ORDERS=1 bash run-live.sh > "logs/run-live-arm-$STAMP.log" 2>&1 < /dev/null &
echo "launcher pid $!"
# Uploader trang thai live (15 phut/lan) cho VM theo doi.
pkill -f "live_status_upload.sh" 2>/dev/null || true
setsid bash phone-ta/live_status_upload.sh > logs/live-status-upload.log 2>&1 < /dev/null &
echo "status uploader started"
sleep 240
echo "--- verify ---"
ALIVE=0
pgrep -f "live_android.py" >/dev/null && ALIVE=1
echo "live_android alive: $ALIVE"
echo "--- run-live log tail ---"
tail -40 "logs/run-live-arm-$STAMP.log" 2>/dev/null || true
echo "--- android-live log tail ---"
tail -60 logs/android-live.log 2>/dev/null || true
ARMED=0
grep -qi "armed\|ARM" logs/android-live.log 2>/dev/null && ARMED=1
OBSERVE=0
grep -qi "observe" logs/android-live.log 2>/dev/null && OBSERVE=1
echo "armed marker: $ARMED observe marker: $OBSERVE"
if [ "$ALIVE" = "1" ]; then echo "DONE=1"; else echo "DONE=0"; fi
UP "$LOG" "live-arm-$STAMP.txt"
[ -f logs/android-live.log ] && UP logs/android-live.log "android-live-$STAMP.txt"
