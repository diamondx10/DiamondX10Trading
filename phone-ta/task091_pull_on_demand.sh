#!/data/data/com.termux/files/usr/bin/bash
# Task 091 (2026-12-16, v207): nap v206 keo theo nhu cau.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task091-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 091 pull-on-demand $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task091 $2" || echo "upload failed: $2"; }
grep -n "Keo theo nhu cau" src/diamondx10/live.py | head -1
EPID=$(pgrep -f "live_android.py" | head -1)
echo "old engine pid=$EPID"
[ -n "$EPID" ] && kill "$EPID" 2>/dev/null
sleep 8
DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 50
NEWPID=$(pgrep -f "live_android.py" | head -1)
echo "new engine pid=$NEWPID"
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
cat ta/node-heartbeat.json 2>/dev/null | head -8
echo "DONE=1"
UP "$LOG" "task091-$STAMP.txt"
true
