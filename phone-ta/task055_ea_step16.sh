#!/data/data/com.termux/files/usr/bin/bash
# Task 055 (2026-12-16, v159): EA buoc 16 — data_path da
# xac nhan dung thu muc cai dat. Nghi pham moi: co
# expertmode trong khoi <indicator> Main cua cua so chart
# (quyen algo theo tung chart). Dat expertmode=1 o ca
# Main indicator lan expert block, restart khong StartUp
# de tach rieng duong .chr, cho 180s roi doc log.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step16-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 055 EA step16 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task055 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
echo "--- dat expertmode=1 o Main indicator + expert block ---"
python3 - <<'PY' 2>&1
import glob, os, re
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts")
for path in sorted(glob.glob(os.path.join(base, "*", "chart*.chr"))):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xff\xfe")
    text = raw.decode("utf-16-le" if bom else "utf-8", errors="replace").lstrip("\ufeff")
    if "<expert>" not in text:
        continue
    before = text
    text = text.replace("expertmode=0", "expertmode=1")
    text = text.replace("expertmode=4", "expertmode=1")
    if text != before:
        data = text.encode("utf-16-le")
        if bom:
            data = b"\xff\xfe" + data
        open(path, "wb").write(data)
        print("expertmode=1 everywhere:", path)
    else:
        print("already 1:", path)
    for m in re.finditer(r"expertmode=(\d+)", text):
        pass
    modes = re.findall(r"expertmode=(\d+)", text)
    print("  modes now:", modes)
PY
echo "--- khoi dong terminal (khong StartUp) + bridge ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
echo "--- cho 180s ---"
sleep 180
echo "--- dx10_alive ---"
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | while read -r f; do echo "FOUND: $f"; cat "$f"; done
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | grep -q . || echo "no alive file anywhere"
echo "--- Journal 120 dong cuoi + Experts log ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("logs/*.log", "MQL5/Logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        for ln in lines[-120:]:
            print(ln[:240])
PY
echo "--- ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step16-$STAMP.txt"
true
