#!/data/data/com.termux/files/usr/bin/bash
# Task 044 (2026-12-16, v148): EA buoc 5 — phien GUI don
# (mau Task 041 da chay duoc): chep gui_nav.sh vao rootfs,
# chay mot phien proot duy nhat: liet ke cua so, activate,
# click chart EURUSD, Ctrl+N, chup Navigator.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step5-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 044 EA step5 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task044 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
cp phone-ta/gui_nav.sh "$ROOTFS/root/gui_nav.sh" && echo "gui_nav synced"
timeout -k 10 300 proot-distro login ubuntu -- bash /root/gui_nav.sh "$STAMP" 2>&1
echo "gui exit: $?"
SHOT="$HOME/mt5-nav5-$STAMP.png"
[ -f "$ROOTFS/root/mt5-nav5-$STAMP.png" ] && cp "$ROOTFS/root/mt5-nav5-$STAMP.png" "$SHOT" && ls -la "$SHOT" || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step5-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-nav5-$STAMP.png"
true
