#!/data/data/com.termux/files/usr/bin/bash
# Task 085 (2026-12-16, v197): sao luu trang thai dien thoai
# truoc root — tarball tren may (chep USB), ban khong bi mat
# len GitHub de doi chieu.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task085-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 085 backup $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task085 $2" || echo "upload failed: $2"; }
BK="$HOME/dx10-backup-$STAMP"
mkdir -p "$BK"
cp phone-ta/config.json "$BK/config.json" 2>/dev/null && echo "config.json backed up (local only)"
cp config.yaml "$BK/config.yaml" 2>/dev/null || true
cp -r decisions "$BK/decisions" 2>/dev/null || true
cp "$HOME/.termux/termux.properties" "$BK/" 2>/dev/null || true
getprop ro.build.fingerprint > "$BK/build-fingerprint.txt"
tar -czf "$HOME/dx10-backup-$STAMP.tar.gz" -C "$HOME" "dx10-backup-$STAMP" && echo "tarball OK"
ls -la "$HOME/dx10-backup-$STAMP.tar.gz"
sha256sum "$HOME/dx10-backup-$STAMP.tar.gz" | tee "$HOME/dx10-backup-$STAMP.sha256"
# Ban doi chieu khong bi mat: danh sach file + fingerprint
find "$BK" -type f | sed "s|$BK/||" | sort > "$HOME/dx10-backup-$STAMP.manifest"
cat "$HOME/dx10-backup-$STAMP.manifest"
UP "$HOME/dx10-backup-$STAMP.manifest" "backup-manifest-$STAMP.txt"
UP "$HOME/dx10-backup-$STAMP.sha256" "backup-sha256-$STAMP.txt"
echo "DONE=1"
UP "$LOG" "task085-$STAMP.txt"
true
