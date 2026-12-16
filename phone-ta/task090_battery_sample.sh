#!/data/data/com.termux/files/usr/bin/bash
# Task 090 (2026-12-16, v204): mau pin sau khi Bat Bao ve pin
# (kiem chung gioi han sac co giu duoc khong).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task090-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 090 battery sample $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task090 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null || echo "termux-battery-status failed"
echo "DONE=1"
UP "$LOG" "task090-$STAMP.txt"
true
