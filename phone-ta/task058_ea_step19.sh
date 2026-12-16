#!/data/data/com.termux/files/usr/bin/bash
# Task 058 (2026-12-16, v162): EA buoc 19 — GUI dung duoc
# (anh root thay MT5). Mo Navigator (Ctrl+N), chup root,
# tai len de lay toa do DX10Exec trong cay Experts va
# toa do tam chart EURUSD cho buoc keo-tha ke tiep.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step19-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 058 EA step19 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task058 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- mo Navigator + chup root ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowmap \"\$W\" 2>/dev/null; xdotool windowraise \"\$W\" 2>/dev/null; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool key ctrl+n; sleep 2; import -window root /root/mt5-nav-$STAMP.png && echo shot-ok; ls -la /root/mt5-nav-$STAMP.png" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-nav-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step19-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-nav-$STAMP.png" ] && UP "$ROOTFS/root/mt5-nav-$STAMP.png" "mt5-nav-$STAMP.png"
true
