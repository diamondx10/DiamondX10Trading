#!/data/data/com.termux/files/usr/bin/bash
# Task 104 (2026-12-17, v220): chep APK Termux:Boot ra Download + mo trinh cai dat tu bo nho chia se.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task104-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 104 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task104 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

APK="$HOME/com.termux.boot_1000.apk"
[ -f "$APK" ] || curl -L --fail -o "$APK" "https://f-droid.org/repo/com.termux.boot_1000.apk"
DEST="/sdcard/Download/com.termux.boot_1000.apk"
cp "$APK" "$DEST" && ls -la "$DEST"
sha256sum "$DEST"

echo "--- mo trinh cai dat ---"
am start -a android.intent.action.VIEW -d "file://$DEST" -t "application/vnd.android.package-archive" --grant-read-uri-permission 2>&1
sleep 60
if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then
  echo "TERMUX_BOOT_INSTALLED=1"
  am start -n com.termux.boot/.BootActivity 2>&1 || monkey -p com.termux.boot -c android.intent.category.LAUNCHER 1 2>&1 | tail -2
else
  echo "TERMUX_BOOT_INSTALLED=0 (cho ong chu bam Cai dat; APK nam o Download)"
fi
echo "DONE=1"
UP "$LOG" "task104-$STAMP.txt"
true
