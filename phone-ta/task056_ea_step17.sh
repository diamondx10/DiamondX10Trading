#!/data/data/com.termux/files/usr/bin/bash
# Task 056 (2026-12-16, v160): EA buoc 17 — phan biet
# loi dinh dang .chr hay loi file DX10Exec: gan EA mau
# ExpertMACD cua MT5 bang cung dinh dang khoi expert vao
# chart USDCHF, restart, xem Experts log. Kem chup man
# hinh Navigator (mau Task 041) de chuan bi duong GUI.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step17-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 056 EA step17 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task056 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- EA mau co san trong Experts ---"
find "$MT5DIR/MQL5/Experts" -name "*.ex5" 2>/dev/null | head -20
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
echo "--- gan ExpertMACD vao chart USDCHF (Default/chart02) ---"
python3 - <<'PY' 2>&1
import glob, os, re
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
ex5s = glob.glob(os.path.join(base, "MQL5", "Experts", "**", "*.ex5"), recursive=True)
macd = [p for p in ex5s if "MACD" in os.path.basename(p)]
print("MACD candidates:", macd)
if macd:
    rel = os.path.relpath(macd[0], os.path.join(base, "MQL5")).replace("/", "\\")
    name = os.path.splitext(os.path.basename(macd[0]))[0]
    print("rel path:", rel, "name:", name)
    BLOCK = ("<expert>\r\n"
             f"name={name}\r\n"
             f"path={rel}\r\n"
             "expertmode=1\r\n"
             "<inputs>\r\n"
             "</inputs>\r\n"
             "</expert>\r\n")
    path = os.path.join(base, "MQL5", "Profiles", "Charts", "Default", "chart02.chr")
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xff\xfe")
    text = raw.decode("utf-16-le" if bom else "utf-8", errors="replace").lstrip("\ufeff")
    text = re.sub(r"<expert>.*?</expert>\r?\n?", "", text, flags=re.S)
    if not text.endswith("\r\n"):
        text += "\r\n"
    text += BLOCK
    data = text.encode("utf-16-le")
    if bom:
        data = b"\xff\xfe" + data
    open(path, "wb").write(data)
    print("attached MACD:", path)
else:
    print("NO MACD EA FOUND")
PY
echo "--- khoi dong terminal + bridge ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 60
echo "--- chup man hinh: truoc + Navigator (mau Task 041) ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; import -window root /root/mt5-gui0-$STAMP.png && echo shot0-ok; xdotool key ctrl+n; sleep 2; import -window root /root/mt5-gui1-$STAMP.png && echo shot1-ok" 2>&1 | tail -5
ls -la "$ROOTFS/root/mt5-gui0-$STAMP.png" "$ROOTFS/root/mt5-gui1-$STAMP.png" 2>/dev/null || echo "screenshot FAILED"
sleep 60
echo "--- dx10_alive + log Expert/MACD ---"
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | while read -r f; do echo "FOUND: $f"; cat "$f"; done
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | grep -q . || echo "no alive file anywhere"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("logs/*.log", "MQL5/Logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        hits = [ln for ln in lines if any(k in ln for k in ("DX10", "MACD", "Expert", "expert"))]
        for ln in (hits[-40:] if hits else lines[-40:]):
            print(ln[:240])
PY
echo "--- ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step17-$STAMP.txt"
[ -f "$ROOTFS/root/mt5-gui0-$STAMP.png" ] && UP "$ROOTFS/root/mt5-gui0-$STAMP.png" "mt5-gui0-$STAMP.png"
[ -f "$ROOTFS/root/mt5-gui1-$STAMP.png" ] && UP "$ROOTFS/root/mt5-gui1-$STAMP.png" "mt5-gui1-$STAMP.png"
true
