#!/data/data/com.termux/files/usr/bin/bash
# Task 106 (2026-12-17, v223): khoi dong lai engine de nap nhan FTMO, xac nhan vi the van duoc theo doi.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task106-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 106 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task106 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

EPID=$(pgrep -f "live_android.py" | head -1)
echo "engine pid truoc: $EPID"
[ -n "$EPID" ] && kill "$EPID" && sleep 5
setsid nohup env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 75
tail -25 "$HOME/live-android-$STAMP.log"
cat ta/node-heartbeat.json 2>/dev/null
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
echo "DONE=1"
UP "$LOG" "task106-$STAMP.txt"
true
