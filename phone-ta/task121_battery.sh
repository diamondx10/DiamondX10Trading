#!/data/data/com.termux/files/usr/bin/bash
# Task 121 (2026-12-18): do pin + CPU hien tai.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task121-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 121 $STAMP ==="
termux-battery-status 2>/dev/null
echo "--- CPU top ---"
top -b -n 1 2>/dev/null | head -20
sleep 180
echo "--- sau 180s ---"
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -12
uptime
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task121-$STAMP.txt" "task121 battery now" || echo "upload failed"
true
