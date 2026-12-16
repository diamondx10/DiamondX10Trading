#!/data/data/com.termux/files/usr/bin/bash
# Task 059 (2026-12-16, v163): EA buoc 20 — Navigator da
# mo, cay Expert Advisors dang thu gon. Bam nut mo rong
# tai (19,400), chup root de lay toa do DX10Exec.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step20-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 059 EA step20 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task059 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- mo rong Expert Advisors + chup root ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool mousemove 19 400 click 1; sleep 2; import -window root /root/mt5-nav2-$STAMP.png && echo shot-ok; ls -la /root/mt5-nav2-$STAMP.png" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-nav2-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step20-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-nav2-$STAMP.png" ] && UP "$ROOTFS/root/mt5-nav2-$STAMP.png" "mt5-nav2-$STAMP.png"
true
