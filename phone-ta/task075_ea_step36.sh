#!/data/data/com.termux/files/usr/bin/bash
# Task 075 (2026-12-16, v180): EA buoc 36 — hop thoai
# DX10Exec dang mo, Allow da tich. Bam OK (917,648),
# kiem chung duong lenh.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step36-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 075 EA step36 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task075 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- bam OK ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowmap \"\$W\" 2>/dev/null; xdotool windowraise \"\$W\" 2>/dev/null; xdotool windowfocus --sync \"\$W\"; sleep 2; import -window root /root/mt5-preok-$STAMP.png && echo shot-pre-ok; xdotool mousemove 917 648 click 1; sleep 3; import -window root /root/mt5-postok-$STAMP.png && echo shot-post-ok; ls -la /root/mt5-preok-$STAMP.png /root/mt5-postok-$STAMP.png" 2>&1 | tail -6
sleep 30
echo "--- alive + debug + result ---"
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
echo "--- Journal dong Expert ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for path in sorted(glob.glob(os.path.join(base, "logs/*.log")))[-2:]:
    print("==", path)
    raw = open(path, "rb").read()
    text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    hits = [ln for ln in lines if any(k in ln for k in ("DX10", "Expert", "expert"))]
    for ln in (hits[-40:] if hits else lines[-40:]):
        print(ln[:240])
PY
echo "--- diag + ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -30
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step36-$STAMP.txt"
for s in preok postok; do [ -f "$ROOTFS/root/mt5-$s-$STAMP.png" ] && UP "$ROOTFS/root/mt5-$s-$STAMP.png" "mt5-$s-$STAMP.png"; done
true
