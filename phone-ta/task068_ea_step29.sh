#!/data/data/com.termux/files/usr/bin/bash
# Task 068 (2026-12-16, v173): EA buoc 29 — nhap doi khong
# duoc MT5 nhan dien. Dung chuot phai vao DX10Exec
# (86,473) mo menu ngu canh Navigator, chup lay toa do
# muc Attach to chart.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step29-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 068 EA step29 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task068 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- chuot phai DX10Exec mo menu ngu canh ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool mousemove 645 192 click 1; sleep 1; xdotool mousemove 86 473 click 3; sleep 2; import -window root /root/mt5-menu-$STAMP.png && echo shot-ok; ls -la /root/mt5-menu-$STAMP.png" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-menu-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step29-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-menu-$STAMP.png" ] && UP "$ROOTFS/root/mt5-menu-$STAMP.png" "mt5-menu-$STAMP.png"
true
