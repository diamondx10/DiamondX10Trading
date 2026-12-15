#!/data/data/com.termux/files/usr/bin/bash
# Task 052 (2026-12-16, v156): EA buoc 13 — Journal chup o
# Task 051 con cu (MT5 ghi log cham). Restart terminal voi
# StartUp config, cho 120s, doc Journal day du + data_path
# tu bridge + expert block sau restart + terminal.ini.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step13-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 052 EA step13 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task052 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal, khoi dong lai voi StartUp ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable /config:\"C:\\dx10start.ini\" >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
echo "--- cho 120s cho MT5 ghi log ---"
sleep 120
echo "--- terminal_info tu bridge ---"
PYTHONPATH=src timeout -k 10 300 python3 -u - <<'PY' 2>&1
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
ok = False
for attempt in range(1, 13):
    try:
        ok = bool(mt5.initialize())
    except Exception as exc:  # noqa: BLE001
        print(f"initialize attempt {attempt}: {exc}", flush=True)
    if ok:
        break
    time.sleep(10)
print("initialize:", ok, flush=True)
ti = mt5.terminal_info()
for field in ("data_path", "commondata_path", "connected",
              "trade_allowed", "build", "name", "company"):
    print(field, "=", getattr(ti, field, None), flush=True)
PY
echo "--- dx10_alive ---"
ls -la "$MT5DIR/MQL5/Files/" 2>/dev/null | grep -i dx10 || echo "no dx10 files yet"
cat "$MT5DIR/MQL5/Files/dx10_alive.txt" 2>/dev/null || echo "no alive file"
echo "--- Journal day du (80 dong cuoi) + MQL5 Logs ---"
ls -la "$MT5DIR/logs/" 2>/dev/null | tail -6
ls -la "$MT5DIR/MQL5/Logs/" 2>/dev/null | tail -6 || echo "no MQL5/Logs dir"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("logs/*.log", "MQL5/Logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        for ln in lines[-80:]:
            print(ln[:240])
PY
echo "--- expert block sau restart ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts")
for path in sorted(glob.glob(os.path.join(base, "*", "chart*.chr"))):
    raw = open(path, "rb").read()
    text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace").lstrip("\ufeff")
    if "<expert>" in text:
        i = text.find("<expert>")
        print(path)
        print(text[i:i+300])
PY
echo "--- terminal.ini Experts/Profiles ---"
python3 - <<'PY' 2>&1
import os
path = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/Config/terminal.ini")
try:
    raw = open(path, "rb").read()
    text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
    show = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            show = any(k in s.lower() for k in ("expert", "profile", "chart", "startup"))
            if show:
                print(s)
            continue
        if show and s:
            print(s[:200])
except OSError as exc:
    print("read failed:", exc)
PY
echo "--- ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step13-$STAMP.txt"
true
