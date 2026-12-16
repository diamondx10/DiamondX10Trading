#!/data/data/com.termux/files/usr/bin/bash
# Task 063 (2026-12-16, v167): EA buoc 24 — EA da nap len
# chart (Journal: loaded successfully) nhung khong ghi
# alive. Ban EA moi: ghi alive ngay trong OnInit + ghi
# dx10_debug.txt + OnTick du phong cho timer. Bien dich
# lai, restart terminal (kiem chung .chr do MT5 tu ghi),
# kiem chung alive/Experts log/diag/ea_probe.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step24-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 063 EA step24 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task063 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- chep EA moi + bien dich ---"
cp phone-ta/ea/DX10Exec.mq5 "$MT5DIR/MQL5/Experts/DX10Exec.mq5"
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/metaeditor64.exe\" /compile:\"/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Experts/DX10Exec.mq5\" /log 2>&1 | tail -3; sleep 5; tail -5 \"/root/.mt5/drive_c/Program Files/MetaTrader 5/logs/metaeditor.log\" 2>/dev/null | tr -d '\0'" 2>&1 | tail -8
ls -la "$MT5DIR/MQL5/Experts/DX10Exec.ex5"
echo "--- restart terminal + bridge ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 90
echo "--- dx10_alive + debug ---"
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" -o -name "dx10_debug.txt" 2>/dev/null | while read -r f; do echo "FOUND: $f"; cat "$f"; echo; done
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | grep -q . || echo "no alive file anywhere"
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
UP "$LOG" "ea-step24-$STAMP.txt"
true
