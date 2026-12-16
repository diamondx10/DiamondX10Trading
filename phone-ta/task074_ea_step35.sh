#!/data/data/com.termux/files/usr/bin/bash
# Task 074 (2026-12-16, v179): EA buoc 35 — EA da nap
# 05:27:54 nhung khong ghi file. Doc Experts log tho +
# Journal quanh moc nap + chup chart.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step35-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 074 EA step35 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task074 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- MQL5/Logs danh sach + Experts log tho ---"
ls -la "$MT5DIR/MQL5/Logs/" 2>/dev/null || echo "MQL5/Logs MISSING"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for path in sorted(glob.glob(os.path.join(base, "MQL5/Logs/*.log"))):
    print("==", path)
    raw = open(path, "rb").read()
    text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for ln in lines[-60:]:
        print(ln[:300])
print("== Journal quanh 05:27 ==")
path = os.path.join(base, "logs/20261216.log")
raw = open(path, "rb").read()
text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
for ln in lines:
    if "05:2" in ln or "05:3" in ln:
        print(ln[:300])
PY
echo "--- alive + debug + state ---"
python3 - <<'PY' 2>&1
import os, time
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files")
for name in ("dx10_alive.txt", "dx10_debug.txt", "dx10_state.txt", "dx10_result.json", "dx10_cmd.json"):
    path = os.path.join(base, name)
    if os.path.exists(path):
        print(name, "age_s=%.1f" % (time.time() - os.path.getmtime(path)), "content:", open(path).read()[:300])
    else:
        print(name, "MISSING")
PY
echo "--- chup chart hien tai ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowmap \"\$W\" 2>/dev/null; xdotool windowraise \"\$W\" 2>/dev/null; xdotool windowfocus --sync \"\$W\"; sleep 2; import -window root /root/mt5-now2-$STAMP.png && echo shot-ok; ls -la /root/mt5-now2-$STAMP.png" 2>&1 | tail -4
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step35-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-now2-$STAMP.png" ] && UP "$ROOTFS/root/mt5-now2-$STAMP.png" "mt5-now2-$STAMP.png"
true
