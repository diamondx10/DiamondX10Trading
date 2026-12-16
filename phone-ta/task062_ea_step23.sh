#!/data/data/com.termux/files/usr/bin/bash
# Task 062 (2026-12-16, v166): EA buoc 23 — hop thoai
# DX10Exec da mo, Allow Algo Trading da tich. Bam OK
# (917,648), kiem chung dx10_alive + Experts log + diag
# + ea_probe, doc khoi expert MT5 ghi trong chart01.chr.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step23-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 062 EA step23 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task062 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- bam OK hop thoai EA ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool mousemove 917 648 click 1; sleep 3; import -window root /root/mt5-ok-$STAMP.png && echo shot-ok; ls -la /root/mt5-ok-$STAMP.png" 2>&1 | tail -5
sleep 20
echo "--- dx10_alive ---"
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | while read -r f; do echo "FOUND: $f"; cat "$f"; done
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | grep -q . || echo "no alive file anywhere"
echo "--- Experts log + Journal dong Expert ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("MQL5/Logs/*.log", "logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        hits = [ln for ln in lines if any(k in ln for k in ("DX10", "Expert", "expert"))]
        for ln in (hits[-40:] if hits else lines[-40:]):
            print(ln[:240])
PY
echo "--- khoi expert MT5 ghi trong chart01.chr ---"
python3 - <<'PY' 2>&1
import os
path = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts/Default/chart01.chr")
raw = open(path, "rb").read()
text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace").lstrip("\ufeff")
i = text.find("<expert>")
print(text[i:i+600] if i >= 0 else "no expert block in chart01.chr yet")
PY
echo "--- diag + ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -30
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step23-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-ok-$STAMP.png" ] && UP "$ROOTFS/root/mt5-ok-$STAMP.png" "mt5-ok-$STAMP.png"
true
