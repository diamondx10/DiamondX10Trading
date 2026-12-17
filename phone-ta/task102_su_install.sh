#!/data/data/com.termux/files/usr/bin/bash
# Task 102 (2026-12-17, v218): thu su -c pm install (pm thuong bi MIUI XSpace chan).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task102-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 102 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task102 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

APK="$HOME/com.termux.boot_1000.apk"
echo "--- su test ---"
timeout 30 su -c id 2>&1
echo "su exit=$?"

echo "--- su pm install ---"
timeout 120 su -c "pm install -r $APK" 2>&1
echo "su pm exit=$?"

echo "--- ket qua ---"
if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  echo "TERMUX_BOOT_INSTALLED=1"
  am start -n com.termux.boot/.BootActivity 2>&1 || monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
else
  echo "TERMUX_BOOT_INSTALLED=0"
fi
echo "DONE=1"
UP "$LOG" "task102-$STAMP.txt"
true
