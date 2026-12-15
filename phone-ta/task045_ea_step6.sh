#!/data/data/com.termux/files/usr/bin/bash
# Task 045 (2026-12-16, v149): EA buoc 6 — GUI v2 khong
# --sync (nguyen nhan treo o Task 044: Xvfb khong co WM),
# moi lenh xdotool co timeout rieng. Mo Navigator + chup.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step6-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 045 EA step6 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task045 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
cp phone-ta/gui_nav2.sh "$ROOTFS/root/gui_nav2.sh" && echo "gui_nav2 synced"
timeout -k 10 180 proot-distro login ubuntu -- bash /root/gui_nav2.sh "$STAMP" 2>&1
echo "gui exit: $?"
SHOT="$HOME/mt5-nav6-$STAMP.png"
[ -f "$ROOTFS/root/mt5-nav6-$STAMP.png" ] && cp "$ROOTFS/root/mt5-nav6-$STAMP.png" "$SHOT" && ls -la "$SHOT" || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step6-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-nav6-$STAMP.png"
true
