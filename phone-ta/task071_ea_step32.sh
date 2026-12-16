#!/data/data/com.termux/files/usr/bin/bash
# Task 071 (2026-12-16, v176): EA buoc 32 — bien dich lai
# sau khi sua loi tham chieu, khoi dong terminal + bridge
# dung mau Task 065, gan EA qua GUI neu can, kiem chung.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step32-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 071 EA step32 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task071 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- dung bridge + terminal ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
pkill -f "terminal6[4].exe" 2>/dev/null; sleep 5
pkill -9 -f "terminal6[4].exe" 2>/dev/null; sleep 2
echo "--- bien dich EA mau Task 041 ---"
cp phone-ta/ea/DX10Exec.mq5 "$ROOTFS/root/.mt5/drive_c/DX10Exec.mq5"
rm -f "$ROOTFS/root/.mt5/drive_c/dx10-compile.log" "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5"
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; timeout 300 wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/metaeditor64.exe\" /compile:\"C:\\\\DX10Exec.mq5\" /log:\"C:\\\\dx10-compile.log\"; echo metaeditor-exit:\$?" 2>&1 | tail -3
echo "--- compile log ---"
python3 - <<'PY' 2>&1
import os
p = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/dx10-compile.log")
if os.path.exists(p):
    raw = open(p, "rb").read()
    print(raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")[:2000])
else:
    print("compile log MISSING")
PY
ls -la "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" 2>/dev/null || echo "ex5 MISSING"
cp "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" "$MT5DIR/MQL5/Experts/DX10Exec.ex5" && echo "ex5 copied"
rm -f "$MT5DIR/MQL5/Files/dx10_debug.txt" "$MT5DIR/MQL5/Files/dx10_result.json"
echo "--- khoi dong terminal + bridge ---"
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/dev/null 2>&1 & sleep 30; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo terminal-DOWN" 2>&1 | tail -3
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
sleep 20
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -12
sleep 60
echo "--- debug sau restart ---"
python3 - <<'PY' 2>&1
import os, time
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files")
for name in ("dx10_alive.txt", "dx10_debug.txt"):
    path = os.path.join(base, name)
    if os.path.exists(path):
        print(name, "age_s=%.1f" % (time.time() - os.path.getmtime(path)), "content:", open(path).read()[:200])
    else:
        print(name, "MISSING")
PY
if [ ! -f "$MT5DIR/MQL5/Files/dx10_debug.txt" ]; then
  echo "--- EA chua nap: gan lai qua GUI ---"
  timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowmap \"\$W\" 2>/dev/null; xdotool windowraise \"\$W\" 2>/dev/null; xdotool windowfocus --sync \"\$W\"; sleep 2; import -window root /root/mt5-pre-$STAMP.png && echo shot-pre-ok; xdotool mousemove 645 192 click 1; sleep 1; xdotool mousemove 86 473 click 3; sleep 3; import -window root /root/mt5-dlg-$STAMP.png && echo shot-dlg-ok; xdotool mousemove 917 648 click 1; sleep 3; import -window root /root/mt5-att-$STAMP.png && echo shot-att-ok; ls -la /root/mt5-pre-$STAMP.png /root/mt5-dlg-$STAMP.png /root/mt5-att-$STAMP.png" 2>&1 | tail -7
  sleep 30
fi
echo "--- alive + debug + result ---"
python3 - <<'PY' 2>&1
import os, time
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files")
for name in ("dx10_alive.txt", "dx10_debug.txt", "dx10_result.json", "dx10_cmd.json"):
    path = os.path.join(base, name)
    if os.path.exists(path):
        print(name, "age_s=%.1f" % (time.time() - os.path.getmtime(path)), "content:", open(path).read()[:300])
    else:
        print(name, "MISSING")
PY
echo "--- Experts log + Journal dong Expert ---"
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
UP "$LOG" "ea-step32-$STAMP.txt"
for s in pre dlg att; do [ -f "$ROOTFS/root/mt5-$s-$STAMP.png" ] && UP "$ROOTFS/root/mt5-$s-$STAMP.png" "mt5-$s-$STAMP.png"; done
true
