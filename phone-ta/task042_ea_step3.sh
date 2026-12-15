#!/data/data/com.termux/files/usr/bin/bash
# Task 042 (2026-12-16, v146): EA buoc 3 — xac minh terminal
# da ket noi lai FTMO sau restart + bridge initialize +
# trade_allowed; mo Navigator (windowactivate + click chart
# EURUSD + Ctrl+N), chup man hinh de dinh vi muc DX10Exec.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step3-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 042 EA step3 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task042 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- diag day du (khong cat output) ---"
PYTHONPATH=src timeout -k 10 600 python3 -u phone-ta/diag_bridge.py 2>&1
echo "diag exit: $?"
echo "--- mo Navigator + chup ---"
SHOT="$HOME/mt5-nav3-$STAMP.png"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" | tail -1); echo \"W=\$W pid=\$PID\"; xdotool windowactivate --sync \"\$W\"; sleep 1; xdotool mousemove 650 200 click 1; sleep 1; xdotool key ctrl+n; sleep 2; import -window root /root/mt5-nav3-$STAMP.png && echo shot-ok" 2>&1 | tail -5
[ -f "$ROOTFS/root/mt5-nav3-$STAMP.png" ] && cp "$ROOTFS/root/mt5-nav3-$STAMP.png" "$SHOT" && ls -la "$SHOT" || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step3-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-nav3-$STAMP.png"
true
