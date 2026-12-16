#!/data/data/com.termux/files/usr/bin/bash
# Task 080 (2026-12-16, v191): don tien trinh run-live.sh thua
# (pid 31880 con sot) — giu engine + listener dang chay.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task080-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 080 don run-live $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task080 $2" || echo "upload failed: $2"; }
echo "--- truoc ---"
ps -A 2>/dev/null | grep -E "run-live|live_android|telegram-listen" | grep -v grep || true
for p in $(pgrep -f "bash run-live.sh" 2>/dev/null); do
  echo "kill run-live pid $p"
  kill "$p" 2>/dev/null || true
done
sleep 5
echo "--- sau ---"
ps -A 2>/dev/null | grep -E "run-live|live_android|telegram-listen" | grep -v grep || true
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
echo "DONE=1"
UP "$LOG" "task080-$STAMP.txt"
true
