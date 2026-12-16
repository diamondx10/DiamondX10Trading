#!/data/data/com.termux/files/usr/bin/bash
# Task 088 (2026-12-16, v201): nap v200 - keo verdict dau chu ky
# M15 + verdict-watch moc :02/:17/:32/:47. Restart engine.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task088-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 088 verdict timing $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task088 $2" || echo "upload failed: $2"; }
grep -n "_next_pull_slot" src/diamondx10/verdict_auto.py | head -2
grep -n "pull_at_cycle_start" src/diamondx10/live.py | head -2
grep -n "pull_at_cycle_start" config.yaml 2>/dev/null || echo "config.yaml: default on (no key)"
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
grep -i "verdict" "$HOME/live-android-$STAMP.log" 2>/dev/null | tail -5 || true
cat ta/node-heartbeat.json 2>/dev/null | head -8
echo "DONE=1"
UP "$LOG" "task088-$STAMP.txt"
true
