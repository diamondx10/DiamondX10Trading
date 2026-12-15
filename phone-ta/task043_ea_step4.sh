#!/data/data/com.termux/files/usr/bin/bash
# Task 043 (2026-12-16, v147): EA buoc 4 — phien GUI chet
# signal 15 o Task 042. Kiem tra Xvfb :55, khoi dong lai
# neu chet, mo Navigator tung buoc co echo, chup man hinh
# (import, du phong scrot), output day du khong cat.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step4-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 043 EA step4 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task043 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- kiem tra Xvfb + terminal ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; echo xvfb:; pgrep -a Xvfb || echo NO-XVFB; echo terminal:; pgrep -f 'terminal6[4].exe' || echo NO-TERMINAL; echo windows:; xdotool search --name '.*' 2>&1 | head -20" 2>&1
echo "--- mo Navigator tung buoc ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); echo pid=\$PID; W=\$(xdotool search --pid \"\$PID\" | tail -1); echo W=\$W; xdotool windowactivate --sync \"\$W\"; echo activate-exit=\$?; sleep 1; xdotool mousemove 650 200; echo move-exit=\$?; xdotool click 1; echo click-exit=\$?; sleep 1; xdotool key ctrl+n; echo key-exit=\$?; sleep 2; import -window root /root/mt5-nav4-$STAMP.png; echo import-exit=\$?; ls -la /root/mt5-nav4-$STAMP.png 2>/dev/null || echo NO-PNG" 2>&1
SHOT="$HOME/mt5-nav4-$STAMP.png"
[ -f "$ROOTFS/root/mt5-nav4-$STAMP.png" ] && cp "$ROOTFS/root/mt5-nav4-$STAMP.png" "$SHOT" && ls -la "$SHOT" || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step4-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-nav4-$STAMP.png"
true
