#!/data/data/com.termux/files/usr/bin/bash
# Task 092 (2026-12-17, v208): TA chet 03:29 SGT - chan doan + khoi dong lai engine.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task092-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 092 revive $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task092 $2" || echo "upload failed: $2"; }
echo "--- battery ---"
termux-battery-status 2>/dev/null || echo "battery-status failed"
echo "--- processes ---"
ps aux 2>/dev/null | grep -E "live_android|telegram-listen|agent_loop|terminal64|bridge_server" | grep -v grep || true
echo "--- engine log tail ---"
ls -t "$HOME"/live-android-*.log 2>/dev/null | head -1 | xargs -r tail -30
EPID=$(pgrep -f "live_android.py" | head -1)
if [ -z "$EPID" ]; then
  echo "engine dead - relaunching"
  DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
  sleep 45
  EPID=$(pgrep -f "live_android.py" | head -1)
  echo "new engine pid=$EPID"
  tail -20 "$HOME/live-android-$STAMP.log"
else
  echo "engine alive pid=$EPID"
fi
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
cat ta/node-heartbeat.json 2>/dev/null
echo "DONE=1"
UP "$LOG" "task092-$STAMP.txt"
true
