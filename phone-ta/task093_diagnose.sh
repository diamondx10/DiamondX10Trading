#!/data/data/com.termux/files/usr/bin/bash
# Task 093 (2026-12-17, v209): engine khoi dong 09:26 SGT roi released - chan doan + khoi dong lai dung cach.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task093-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 093 diagnose $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task093 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | head -20
echo "--- processes ---"
ps aux 2>/dev/null | grep -E "live_android|telegram-listen|agent_loop|terminal64|bridge_server|wineserver" | grep -v grep || true
echo "--- node mode ---"
cat decisions/android-node-mode.json 2>/dev/null
cat ta/node-heartbeat.json 2>/dev/null
echo "--- recent engine logs ---"
ls -t "$HOME"/live-android-*.log 2>/dev/null | head -2 | while read f; do echo "== $f"; tail -25 "$f"; done
echo "--- bridge check ---"
python3 phone-ta/diag_bridge.py 2>&1 | tail -15 || echo "diag_bridge failed"
EPID=$(pgrep -f "live_android.py" | head -1)
if [ -z "$EPID" ]; then
  echo "engine not running - relaunch"
  DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
  sleep 60
  tail -30 "$HOME/live-android-$STAMP.log"
  cat ta/node-heartbeat.json 2>/dev/null
fi
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
echo "DONE=1"
UP "$LOG" "task093-$STAMP.txt"
true
