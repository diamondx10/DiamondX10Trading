#!/data/data/com.termux/files/usr/bin/bash
# Task 108 (2026-12-17, v225): kiem tra Termux:Boot theo tung user (XSpace) + mo app.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task108-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 108 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task108 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
echo "--- users ---"
pm list users 2>&1
echo "--- goi theo user ---"
for u in 0 10 999; do echo "user $u:"; pm list packages --user $u 2>/dev/null | grep -E "termux" ; done
echo "--- dumpsys truc tiep ---"
dumpsys package com.termux.boot 2>&1 | head -12
echo "--- thu mo app ---"
am start -n com.termux.boot/.BootActivity 2>&1
monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
sleep 5
dumpsys activity activities 2>/dev/null | grep -i "termux.boot" | head -3
echo "DONE=1"
UP "$LOG" "task108-$STAMP.txt"
true
