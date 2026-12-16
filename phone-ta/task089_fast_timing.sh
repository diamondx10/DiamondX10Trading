#!/data/data/com.termux/files/usr/bin/bash
# Task 089 (2026-12-16, v203): nap timing nhanh v202 (pull +6/+8,
# mini-cycle). Restart engine.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task089-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 089 fast timing $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task089 $2" || echo "upload failed: $2"; }
grep -n "_mini_cycle_eligible\|_wait_with_verdict_watch" src/diamondx10/live.py | head -3
grep -n "slots = \[6, 8" src/diamondx10/verdict_auto.py | head -1
echo "--- restart engine ---"
EPID=$(pgrep -f "live_android.py" | head -1)
echo "old engine pid=$EPID"
[ -n "$EPID" ] && kill "$EPID" 2>/dev/null
sleep 8
DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 50
NEWPID=$(pgrep -f "live_android.py" | head -1)
echo "new engine pid=$NEWPID"
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
sleep 20
grep -i "mini-cycle\|verdict" "$HOME/live-android-$STAMP.log" 2>/dev/null | tail -5 || true
cat ta/node-heartbeat.json 2>/dev/null | head -8
echo "DONE=1"
UP "$LOG" "task089-$STAMP.txt"
true
