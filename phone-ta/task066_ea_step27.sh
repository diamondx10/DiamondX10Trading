#!/data/data/com.termux/files/usr/bin/bash
# Task 066 (2026-12-16, v171): EA buoc 27 — EA moi da bien
# dich xong (02:10:40Z, 0 errors) nhung khong tu nap sau
# restart. Chup man hinh MT5 hien tai + doc expertmode
# trong chart01.chr de gan lai qua GUI (duong da chung minh).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step27-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 066 EA step27 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task066 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- expertmode trong chart01.chr ---"
python3 - <<'PY' 2>&1
import os, re
path = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts/Default/chart01.chr")
raw = open(path, "rb").read()
text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace").lstrip("\ufeff")
i = text.find("<expert>")
print(text[i:i+400] if i >= 0 else "no expert block")
print("modes:", re.findall(r"expertmode=(\d+)", text))
PY
echo "--- chup man hinh MT5 hien tai ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowmap \"\$W\" 2>/dev/null; xdotool windowraise \"\$W\" 2>/dev/null; xdotool windowfocus --sync \"\$W\"; sleep 2; import -window root /root/mt5-now-$STAMP.png && echo shot-ok; ls -la /root/mt5-now-$STAMP.png" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-now-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
echo "--- alive tuoi + Journal dong Expert ---"
python3 - <<'PY' 2>&1
import glob, os, time
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
p = os.path.join(base, "MQL5", "Files", "dx10_alive.txt")
print("alive age_s=%.1f" % (time.time() - os.path.getmtime(p)) if os.path.exists(p) else "alive MISSING")
for pat in ("MQL5/Logs/*.log", "logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        hits = [ln for ln in lines if any(k in ln for k in ("DX10", "Expert", "expert"))]
        for ln in (hits[-30:] if hits else lines[-30:]):
            print(ln[:240])
PY
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step27-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-now-$STAMP.png" ] && UP "$ROOTFS/root/mt5-now-$STAMP.png" "mt5-now-$STAMP.png"
true
