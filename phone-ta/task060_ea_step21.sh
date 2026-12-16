#!/data/data/com.termux/files/usr/bin/bash
# Task 060 (2026-12-16, v164): EA buoc 21 — keo DX10Exec
# tu Navigator (86,473) len chart EURUSD (670,191), chup
# man hinh hop thoai EA sau khi tha.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step21-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 060 EA step21 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task060 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- keo DX10Exec len chart EURUSD ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool mousemove 86 473; sleep 1; xdotool mousedown 1; sleep 1; xdotool mousemove 200 430; sleep 1; xdotool mousemove 400 320; sleep 1; xdotool mousemove 670 191; sleep 1; xdotool mouseup 1; sleep 3; import -window root /root/mt5-drag-$STAMP.png && echo shot-ok; ls -la /root/mt5-drag-$STAMP.png" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-drag-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step21-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-drag-$STAMP.png" ] && UP "$ROOTFS/root/mt5-drag-$STAMP.png" "mt5-drag-$STAMP.png"
true
