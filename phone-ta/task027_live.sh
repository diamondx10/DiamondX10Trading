#!/data/data/com.termux/files/usr/bin/bash
# Task 027 (2026-12-16, v128): chan doan + arm lai live.
# Task 026: engine chet lang ngay khi khoi dong qua setsid
# (khong mot dong log nao du _log flush=True; uploader cung chet).
# Task nay: (1) chup trang thai he thong, (2) chay engine
# FOREGROUND 120s voi python3 -u de bat loi truc tiep,
# (3) neu foreground song thi phong lai detached + kiem chung.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/live-arm2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 027 diagnose+rearm $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task027 $2" || echo "upload failed: $2"; }
echo "--- processes ---"
ps aux 2>/dev/null | grep -E "live_android|run-live|phone_ta|live_status|bridge_server|run.sh" | grep -v grep || true
echo "--- memory ---"
free -m 2>/dev/null || cat /proc/meminfo | head -5
echo "--- node mode file ---"
cat decisions/android-node-mode.json 2>/dev/null || echo "(none)"
echo "--- run-live-arm log (task026) ---"
cat logs/run-live-arm-20261215-2333.log 2>/dev/null || echo "(none)"
echo "--- logs dir ---"
ls -la logs/ 2>/dev/null | head -20
echo "--- phone config arm key ---"
python3 -c "import json; print('arm_orders:', json.load(open('phone-ta/config.json')).get('arm_orders'))"
echo "--- config.yaml arm key ---"
grep -n "arm_orders" config.yaml 2>/dev/null || echo "(no config.yaml)"
echo "--- foreground engine test 120s ---"
pkill -f "live_android.py" 2>/dev/null || true
sleep 2
DX10_ARM_ORDERS=1 timeout -s TERM 120 python3 -u phone-ta/live_android.py > "logs/fg-test-$STAMP.log" 2>&1
echo "foreground exit code: $? (124 = song het 120s, tot)"
echo "--- fg log tail ---"
tail -40 "logs/fg-test-$STAMP.log"
if grep -q "live engine starting" "logs/fg-test-$STAMP.log"; then
  echo "FG OK — phong lai detached"
  setsid env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "logs/run-live-arm2-$STAMP.log" 2>&1 < /dev/null &
  echo "engine pid $!"
  pkill -f "live_status_upload.sh" 2>/dev/null || true
  setsid bash phone-ta/live_status_upload.sh > logs/live-status-upload.log 2>&1 < /dev/null &
  echo "uploader relaunched"
  sleep 180
  echo "--- verify detached ---"
  ALIVE=0; pgrep -f "live_android.py" >/dev/null && ALIVE=1
  echo "live_android alive: $ALIVE"
  tail -30 "logs/run-live-arm2-$STAMP.log" 2>/dev/null || true
  tail -30 logs/android-live.log 2>/dev/null || true
  if [ "$ALIVE" = "1" ]; then echo "DONE=1"; else echo "DONE=0"; fi
else
  echo "FG FAILED — khong phong lai"
  echo "DONE=0"
fi
UP "$LOG" "live-arm2-$STAMP.txt"
UP "logs/fg-test-$STAMP.log" "fg-test-$STAMP.txt" || true
true
