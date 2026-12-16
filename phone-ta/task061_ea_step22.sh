#!/data/data/com.termux/files/usr/bin/bash
# Task 061 (2026-12-16, v165): EA buoc 22 — keo-tha khong
# an. Dung cach nhap doi: bam chart EURUSD (656,196) cho
# thanh chart dang hoat dong, nhap doi DX10Exec (86,473)
# trong Navigator de mo hop thoai gan EA, chup man hinh.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step22-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 061 EA step22 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task061 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- kich hoat chart EURUSD + nhap doi DX10Exec ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool mousemove 656 196 click 1; sleep 1; xdotool mousemove 86 473 click --repeat 2 --delay 200 1; sleep 3; import -window root /root/mt5-dbl-$STAMP.png && echo shot-ok; ls -la /root/mt5-dbl-$STAMP.png" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-dbl-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step22-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-dbl-$STAMP.png" ] && UP "$ROOTFS/root/mt5-dbl-$STAMP.png" "mt5-dbl-$STAMP.png"
true
