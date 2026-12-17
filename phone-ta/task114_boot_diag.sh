#!/data/data/com.termux/files/usr/bin/bash
# Task 114 (2026-12-17, v228): chan doan tu khoi dong that bai + khoi dong lai engine nap retry ky quy.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task114-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 114 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task114 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
echo "--- uptime / boot time ---"
uptime; cat /proc/uptime
echo "--- boot script + log ---"
ls -la "$HOME/.termux/boot/" 2>/dev/null
ls -la "$HOME"/dx10-boot-*.log "$HOME"/boot-*.log 2>/dev/null
tail -30 "$HOME"/dx10-boot-*.log 2>/dev/null
echo "--- logcat boot ---"
logcat -d -t 400 2>/dev/null | grep -iE "termux.boot|BOOT_COMPLETED|dx10" | tail -20
echo "--- khoi dong lai engine nap retry ---"
EPID=$(pgrep -f "live_android.py" | head -1)
echo "engine pid truoc: $EPID"
[ -n "$EPID" ] && kill "$EPID" && sleep 5
setsid nohup env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 75
tail -20 "$HOME/live-android-$STAMP.log"
cat ta/node-heartbeat.json 2>/dev/null
echo "DONE=1"
UP "$LOG" "task114-$STAMP.txt"
true
