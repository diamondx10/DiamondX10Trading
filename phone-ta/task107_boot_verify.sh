#!/data/data/com.termux/files/usr/bin/bash
# Task 107 (2026-12-17, v224): xac nhan Termux:Boot da cai + mo app mot lan + kiem tra boot script.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task107-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 107 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task107 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  echo "TERMUX_BOOT_INSTALLED=1"
  dumpsys package com.termux.boot 2>/dev/null | grep -E "versionName|installerPackageName" | head -3
  echo "--- mo app mot lan de dang ky khoi dong ---"
  am start -n com.termux.boot/.BootActivity 2>&1 || monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
  sleep 5
else
  echo "TERMUX_BOOT_INSTALLED=0"
fi

echo "--- boot script ---"
ls -la "$HOME/.termux/boot/" 2>/dev/null
cat "$HOME/.termux/boot/dx10-boot.sh" 2>/dev/null
bash -n phone-ta/boot_start.sh && echo "boot_start syntax OK"
echo "--- stack hien tai ---"
pgrep -f "agent_loop.sh" >/dev/null && echo "agent_loop alive" || echo "agent_loop DOWN"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "engine DOWN"
cat ta/node-heartbeat.json 2>/dev/null
echo "DONE=1"
UP "$LOG" "task107-$STAMP.txt"
true
