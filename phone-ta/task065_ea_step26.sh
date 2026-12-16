#!/data/data/com.termux/files/usr/bin/bash
# Task 065 (2026-12-16, v170): EA buoc 26 — bien dich dung
# mau Task 041 da thanh cong: nguon o C:\DX10Exec.mq5,
# /compile:"C:\DX10Exec.mq5" /log:"C:\dx10-compile.log".
# Sau do restart + kiem chung alive/diag/ea_probe.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step26-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 065 EA step26 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task065 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
echo "--- bien dich mau Task 041 ---"
cp phone-ta/ea/DX10Exec.mq5 "$ROOTFS/root/.mt5/drive_c/DX10Exec.mq5"
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/metaeditor64.exe\" /compile:\"C:\\DX10Exec.mq5\" /log:\"C:\\dx10-compile.log\"" 2>&1 | tail -5
echo "--- compile log ---"
python3 - <<'PY' 2>&1
import os
path = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/dx10-compile.log")
try:
    raw = open(path, "rb").read()
    text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for ln in lines[-15:]:
        print(ln[:240])
except OSError as exc:
    print("no compile log:", exc)
PY
ls -la "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" 2>/dev/null || echo "NO EX5 AT C:"
cp "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" "$MT5DIR/MQL5/Experts/DX10Exec.ex5" && echo ex5-copied
cp phone-ta/ea/DX10Exec.mq5 "$MT5DIR/MQL5/Experts/DX10Exec.mq5"
ls -la "$MT5DIR/MQL5/Experts/DX10Exec.ex5"
echo "--- khoi dong terminal + bridge ---"
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 90
echo "--- alive + debug + tuoi file ---"
python3 - <<'PY' 2>&1
import os, time
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files")
for name in ("dx10_alive.txt", "dx10_debug.txt", "dx10_result.json", "dx10_cmd.json"):
    path = os.path.join(base, name)
    if os.path.exists(path):
        age = time.time() - os.path.getmtime(path)
        print(name, "age_s=%.1f" % age, "content:", open(path).read()[:200])
    else:
        print(name, "MISSING")
PY
echo "--- Experts log + Journal dong Expert ---"
ls -la "$MT5DIR/MQL5/Logs/" 2>/dev/null | tail -5 || echo "no MQL5/Logs"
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
echo "--- diag + ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -30
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step26-$STAMP.txt"
true
