#!/data/data/com.termux/files/usr/bin/bash
# Task 118 (2026-12-18, v235): chan doan ton pin - pin, CPU tung tien trinh, toc do sac.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task118-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 118 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task118 $2" || echo "upload failed: $2"; }
echo "--- pin hien tai ---"
termux-battery-status
echo "--- top CPU (ps) ---"
ps -A -o PID,PCPU,RSS,NAME --sort=-pcpu 2>/dev/null | head -20 || ps aux 2>/dev/null | head -20
echo "--- top CPU trong proot (MT5 stack) ---"
proot-distro login ubuntu -- bash -lc 'ps -eo pid,pcpu,rss,comm --sort=-pcpu | head -15' 2>/dev/null
echo "--- nhiet do ---"
cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | head -8
echo "--- sac sau 5 phut (do toc do sac) ---"
sleep 300
termux-battery-status
echo "DONE=1"
UP "$LOG" "task118-$STAMP.txt"
true
