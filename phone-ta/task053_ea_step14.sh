#!/data/data/com.termux/files/usr/bin/bash
# Task 053 (2026-12-16, v157): EA buoc 14 — expert block
# chuyen xuong CUOI file .chr (sau cac </window>, dung vi
# tri MT5 ghi), StartUp config tuong doi + Period=15,
# chup man hinh MT5 sau restart de nhin truc tiep.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step14-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 053 EA step14 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task053 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
echo "--- expert block xuong cuoi file .chr ---"
python3 - <<'PY' 2>&1
import glob, os, re
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts")
BLOCK = ("<expert>\r\n"
         "name=DX10Exec\r\n"
         "path=Experts\\DX10Exec.ex5\r\n"
         "expertmode=1\r\n"
         "<inputs>\r\n"
         "</inputs>\r\n"
         "</expert>\r\n")
for path in sorted(glob.glob(os.path.join(base, "*", "chart*.chr"))):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xff\xfe")
    text = raw.decode("utf-16-le" if bom else "utf-8", errors="replace").lstrip("\ufeff")
    if "<expert>" not in text:
        continue
    text = re.sub(r"<expert>.*?</expert>\r?\n?", "", text, flags=re.S)
    if not text.endswith("\r\n"):
        text += "\r\n"
    text += BLOCK
    data = text.encode("utf-16-le")
    if bom:
        data = b"\xff\xfe" + data
    open(path, "wb").write(data)
    print("block at end:", path)
PY
echo "--- StartUp config: ban trong thu muc terminal, Period=15 ---"
python3 - <<'PY' 2>&1
import os
content = ("[StartUp]\r\n"
           "Expert=DX10Exec\r\n"
           "Symbol=EURUSD\r\n"
           "Period=15\r\n"
           "ExpertParameters=\r\n"
           "ShutdownTerminal=0\r\n")
data = b"\xff\xfe" + content.encode("utf-16-le")
for path in (os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/dx10start.ini"),
             os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/dx10start.ini")):
    open(path, "wb").write(data)
    print("written:", path)
PY
echo "--- khoi dong terminal + bridge ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable /config:dx10start.ini >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 60
echo "--- dx10_alive ---"
ls -la "$MT5DIR/MQL5/Files/" 2>/dev/null | grep -i dx10 || echo "no dx10 files yet"
cat "$MT5DIR/MQL5/Files/dx10_alive.txt" 2>/dev/null || echo "no alive file"
echo "--- chup man hinh MT5 ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; [ -n \"\$W\" ] && xdotool windowfocus --sync \"\$W\" 2>/dev/null; sleep 1; import -window root /root/mt5-step14-$STAMP.png && echo shot-ok" 2>&1 | tail -4
[ -f "$ROOTFS/root/mt5-step14-$STAMP.png" ] && ls -la "$ROOTFS/root/mt5-step14-$STAMP.png" || echo "screenshot FAILED"
echo "--- Journal 100 dong cuoi + MQL5 Logs ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("logs/*.log", "MQL5/Logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        for ln in lines[-100:]:
            print(ln[:240])
PY
echo "--- ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step14-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-step14-$STAMP.png" ] && UP "$ROOTFS/root/mt5-step14-$STAMP.png" "mt5-step14-$STAMP.png"
true
