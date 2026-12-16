#!/data/data/com.termux/files/usr/bin/bash
# Task 057 (2026-12-16, v161): EA buoc 18 — ca ExpertMACD
# mau cung khong nap qua .chr: loi o cach gan. Anh chup
# GUI den (313B): chan doan cua so X11 (mapstate/geometry),
# nang cua so terminal len, chup ca root lan cua so rieng.
# Kem doc day du Config/settings.ini + terminal.ini tim
# khoa profile/expert.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step18-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 057 EA step18 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task057 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- Config/settings.ini + terminal.ini day du ---"
python3 - <<'PY' 2>&1
import os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/Config")
for name in ("settings.ini", "terminal.ini", "common.ini"):
    path = os.path.join(base, name)
    print("==", path)
    try:
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        for line in text.splitlines():
            s = line.strip()
            if s:
                print(s[:200])
    except OSError as exc:
        print("read failed:", exc)
PY
echo "--- chan doan cua so X11 + chup lai ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; for W in \$(xdotool search --name '.*' 2>/dev/null); do echo \"W=\$W name=[\$(xdotool getwindowname \"\$W\" 2>/dev/null)] pid=\$(xdotool getwindowpid \"\$W\" 2>/dev/null) geo=\$(xdotool getwindowgeometry \"\$W\" 2>/dev/null | tr '\n' ' ')\"; done; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowmap \"\$W\" 2>/dev/null; xdotool windowraise \"\$W\" 2>/dev/null; xdotool windowfocus --sync \"\$W\"; sleep 2; import -window root /root/mt5-gui2-$STAMP.png && echo shot-root-ok; import -window \"\$W\" /root/mt5-gui3-$STAMP.png && echo shot-win-ok; ls -la /root/mt5-gui2-$STAMP.png /root/mt5-gui3-$STAMP.png 2>/dev/null" 2>&1 | tail -20
ls -la "$ROOTFS/root/mt5-gui2-$STAMP.png" "$ROOTFS/root/mt5-gui3-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step18-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-gui2-$STAMP.png" ] && UP "$ROOTFS/root/mt5-gui2-$STAMP.png" "mt5-gui2-$STAMP.png"
[ -f "$ROOTFS/root/mt5-gui3-$STAMP.png" ] && UP "$ROOTFS/root/mt5-gui3-$STAMP.png" "mt5-gui3-$STAMP.png"
true
