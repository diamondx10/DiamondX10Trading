#!/data/data/com.termux/files/usr/bin/bash
# Task 115 (2026-12-17, v230): tat probe + TA chi XAUUSD (ong chu chot 21:37).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task115-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 115 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task115 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- va config.yaml ---"
sed -i 's/active_desks: \[xauusd, forex\]/active_desks: [xauusd]/' config.yaml
sed -i 's/probe_desks: \[forex\]/probe_desks: []/' config.yaml
grep -E "active_desks|probe_desks" config.yaml

echo "--- khoi dong lai engine ---"
EPID=$(pgrep -f "live_android.py" | head -1)
echo "engine pid truoc: $EPID"
[ -n "$EPID" ] && kill "$EPID" && sleep 5
setsid nohup env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 150
tail -30 "$HOME/live-android-$STAMP.log"
cat ta/node-heartbeat.json 2>/dev/null
echo "--- TA stamps ---"
ls -t ta/xauusd-*.json ta/EURUSD-*.json ta/AUDUSD-*.json 2>/dev/null | head -6
echo "DONE=1"
UP "$LOG" "task115-$STAMP.txt"
true
