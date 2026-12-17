#!/data/data/com.termux/files/usr/bin/bash
# Task 103 (2026-12-17, v219): chan doan vi sao bam Cai dat Termux:Boot khong phan hoi.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task103-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 103 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task103 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- Termux cai tu dau, chu ky ---"
dumpsys package com.termux 2>/dev/null | grep -E "installerPackageName|originatingPackageName|signatures|versionName|codePath" | head -8
echo "--- F-Droid co cai khong, quyen cai app la ---"
pm list packages 2>/dev/null | grep -E "fdroid|termux"
dumpsys package org.fdroid.fdroid 2>/dev/null | grep -E "versionName|installerPackageName" | head -3
appops get org.fdroid.fdroid REQUEST_INSTALL_PACKAGES 2>&1 | head -3
echo "--- Termux:Boot da cai chua ---"
pm list packages 2>/dev/null | grep -q "com.termux.boot" && echo "TERMUX_BOOT_INSTALLED=1" || echo "TERMUX_BOOT_INSTALLED=0"
echo "--- APK chu ky ---"
APK="$HOME/com.termux.boot_1000.apk"
ls -la "$APK" 2>/dev/null
echo "DONE=1"
UP "$LOG" "task103-$STAMP.txt"
true
