#!/data/data/com.termux/files/usr/bin/bash
# Task 050 (2026-12-16, v154): EA buoc 11 — expertmode=0 la
# trang thai tat (1 = giao dich binh thuong theo tai lieu
# MT5). Sua expertmode=1 trong moi .chr + khoi dong terminal
# bang StartUp config (/config) gan EA luc mo terminal.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step11-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 050 EA step11 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task050 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
echo "--- sua expertmode=1 trong moi .chr co expert block ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts")
for path in sorted(glob.glob(os.path.join(base, "*", "chart*.chr"))):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xff\xfe")
    text = raw.decode("utf-16-le" if bom else "utf-8", errors="replace").lstrip("\ufeff")
    if "<expert>" in text and "expertmode=0" in text:
        text = text.replace("expertmode=0", "expertmode=1")
        data = text.encode("utf-16-le")
        if bom:
            data = b"\xff\xfe" + data
        open(path, "wb").write(data)
        print("expertmode=1:", path)
    elif "<expert>" in text:
        print("expert block (mode unchanged):", path)
PY
echo "--- viet StartUp config ---"
printf '[StartUp]\r\nExpert=DX10Exec\r\nSymbol=EURUSD\r\nPeriod=16385\r\nExpertParameters=\r\nShutdownTerminal=0\r\n' > "$ROOTFS/root/.mt5/drive_c/dx10start.ini"
cat "$ROOTFS/root/.mt5/drive_c/dx10start.ini"
echo "--- khoi dong terminal voi StartUp config + bridge ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable /config:\"C:\\dx10start.ini\" >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 15
echo "--- dx10_alive ---"
ls -la "$MT5DIR/MQL5/Files/" 2>/dev/null | grep -i dx10 || echo "no dx10 files yet"
cat "$MT5DIR/MQL5/Files/dx10_alive.txt" 2>/dev/null || echo "no alive file"
echo "--- diag ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1
echo "--- ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
echo "--- log Experts MT5 ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("MQL5/Logs/*.log", "logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-1:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        hits = [ln for ln in lines if "DX10" in ln or "Expert" in ln or "expert" in ln]
        for ln in (hits[-20:] if hits else lines[-15:]):
            print(ln[:220])
PY
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step11-$STAMP.txt"
true
