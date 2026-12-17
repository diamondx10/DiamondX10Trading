#!/data/data/com.termux/files/usr/bin/bash
# Task 100 (2026-12-17, v216): mo lai trinh cai dat Termux:Boot theo yeu cau ong chu.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task100-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 100 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task100 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

APK="$HOME/com.termux.boot_1000.apk"
[ -f "$APK" ] || curl -L --fail -o "$APK" "https://f-droid.org/repo/com.termux.boot_1000.apk"
ls -la "$APK"

if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  echo "TERMUX_BOOT_INSTALLED=1"
  echo "--- mo app Termux:Boot mot lan ---"
  am start -n com.termux.boot/.BootActivity 2>&1 || monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
else
  echo "--- mo lai trinh cai dat ---"
  termux-open "$APK" 2>&1 || am start -a android.intent.action.VIEW -d "file://$APK" -t "application/vnd.android.package-archive" 2>&1
  sleep 60
  if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
    echo "TERMUX_BOOT_INSTALLED=1"
    am start -n com.termux.boot/.BootActivity 2>&1 || monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
  else
    echo "TERMUX_BOOT_INSTALLED=0 (cho ong chu bam Cai dat)"
  fi
fi
ls -la "$HOME/.termux/boot/" 2>/dev/null
echo "DONE=1"
UP "$LOG" "task100-$STAMP.txt"
true
