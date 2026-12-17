#!/data/data/com.termux/files/usr/bin/bash
# Task 099 (2026-12-17, v215): tai APK Termux:Boot tu F-Droid, mo trinh cai dat.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task099-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 099 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task099 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  echo "TERMUX_BOOT_INSTALLED=1 (da cai san)"
else
  echo "--- tai APK ---"
  APK="$HOME/com.termux.boot_1000.apk"
  curl -L --fail -o "$APK" "https://f-droid.org/repo/com.termux.boot_1000.apk" && ls -la "$APK"
  sha256sum "$APK"
  echo "--- mo trinh cai dat (ong chu bam Cai dat tren man hinh) ---"
  termux-open "$APK" 2>&1 || am start -a android.intent.action.VIEW -d "file://$APK" -t "application/vnd.android.package-archive" 2>&1
  sleep 45
  if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then echo "TERMUX_BOOT_INSTALLED=1"; else echo "TERMUX_BOOT_INSTALLED=0 (cho ong chu bam Cai dat)"; fi
fi
echo "DONE=1"
UP "$LOG" "task099-$STAMP.txt"
true
