#!/data/data/com.termux/files/usr/bin/bash
# Task 051 (2026-12-16, v155): EA buoc 12 — StartUp config
# viet lai dang UTF-16LE (dinh dang ini cua MT5; ban ANSI
# co the bi bo qua lang le), restart terminal, doc Journal
# log de thay MT5 xu ly StartUp/EA ra sao.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step12-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 051 EA step12 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task051 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
echo "--- StartUp config UTF-16LE ---"
python3 - <<'PY' 2>&1
import os
path = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/dx10start.ini")
content = ("[StartUp]\r\n"
           "Expert=DX10Exec\r\n"
           "Symbol=EURUSD\r\n"
           "Period=16385\r\n"
           "ExpertParameters=\r\n"
           "ShutdownTerminal=0\r\n")
open(path, "wb").write(b"\xff\xfe" + content.encode("utf-16-le"))
print("written:", path)
PY
ls -la "$ROOTFS/root/.mt5/drive_c/dx10start.ini"
echo "--- khoi dong terminal + bridge ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable /config:\"C:\\dx10start.ini\" >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 15
echo "--- dx10_alive ---"
ls -la "$MT5DIR/MQL5/Files/" 2>/dev/null | grep -i dx10 || echo "no dx10 files yet"
cat "$MT5DIR/MQL5/Files/dx10_alive.txt" 2>/dev/null || echo "no alive file"
echo "--- Journal + Experts logs ---"
ls -la "$MT5DIR/logs/" 2>/dev/null | tail -6
ls -la "$MT5DIR/MQL5/Logs/" 2>/dev/null | tail -6 || echo "no MQL5/Logs"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("logs/*.log", "MQL5/Logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        for ln in lines[-50:]:
            print(ln[:240])
PY
echo "--- diag ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1
echo "--- ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step12-$STAMP.txt"
true
