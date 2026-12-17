#!/data/data/com.termux/files/usr/bin/bash
# Task 101 (2026-12-17, v217): cai Termux:Boot bang lenh pm install theo yeu cau ong chu.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task101-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 101 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task101 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
id

APK="$HOME/com.termux.boot_1000.apk"
[ -f "$APK" ] || curl -L --fail -o "$APK" "https://f-droid.org/repo/com.termux.boot_1000.apk"
ls -la "$APK"; sha256sum "$APK"

echo "--- pm install ---"
pm install -r "$APK" 2>&1
echo "pm exit=$?"

echo "--- cmd package install-create (neu pm fail) ---"
if ! pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  SID=$(cmd package install-create -r 2>&1 | grep -oE "[0-9]+" | head -1)
  echo "session=$SID"
  if [ -n "$SID" ]; then
    cmd package install-write "$SID" base.apk "$APK" 2>&1
    cmd package install-commit "$SID" 2>&1
  fi
fi

echo "--- ket qua ---"
if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  echo "TERMUX_BOOT_INSTALLED=1"
  am start -n com.termux.boot/.BootActivity 2>&1 || monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
else
  echo "TERMUX_BOOT_INSTALLED=0"
fi
echo "DONE=1"
UP "$LOG" "task101-$STAMP.txt"
true
