#!/data/data/com.termux/files/usr/bin/bash
# Task 109 (2026-12-17, v226): xac nhan Termux:Boot sau khi ong chu mo bieu tuong.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task109-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 109 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task109 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
pm list packages 2>/dev/null | grep -E "termux" && echo "TERMUX_BOOT_INSTALLED=1" || echo "TERMUX_BOOT_INSTALLED=0"
dumpsys package com.termux.boot 2>/dev/null | grep -E "versionName|firstInstallTime|lastUpdateTime" | head -3
echo "--- receiver boot ---"
dumpsys package com.termux.boot 2>/dev/null | grep -A3 -i "BOOT_COMPLETED" | head -8
ls -la "$HOME/.termux/boot/" 2>/dev/null
echo "DONE=1"
UP "$LOG" "task109-$STAMP.txt"
true
