#!/data/data/com.termux/files/usr/bin/bash
# Task 117 (2026-12-17, v234): khoi dong lai engine de nap bo loc ban ghi cu tren Aura.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task117-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 117 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task117 $2" || echo "upload failed: $2"; }
EPID=$(pgrep -f "live_android.py" | head -1)
echo "engine pid truoc: $EPID"
[ -n "$EPID" ] && kill "$EPID" && sleep 5
setsid nohup env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 150
tail -20 "$HOME/live-android-$STAMP.log"
cat ta/node-heartbeat.json 2>/dev/null
echo "DONE=1"
UP "$LOG" "task117-$STAMP.txt"
true
