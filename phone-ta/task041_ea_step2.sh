#!/data/data/com.termux/files/usr/bin/bash
# Task 041 (2026-12-16, v145): EA buoc 2 — bien dich lai
# bang duong dan Unix cho metaeditor (Task 040 loi
# '--shm-helper' do dang duong dan Windows), restart
# terminal de Navigator nap EA moi, xac nhan AutoTrading,
# chup Navigator bang cach liet ke cua so theo pid.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 041 EA step2 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task041 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge, bien dich EA (duong dan Unix) ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
cp phone-ta/ea/DX10Exec.mq5 "$ROOTFS/root/.mt5/drive_c/DX10Exec.mq5" && echo "mq5 at C: root"
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/metaeditor64.exe\" /compile:\"C:\\DX10Exec.mq5\" /log:\"C:\\dx10-compile.log\"" 2>&1 | tail -5
ls -la "$ROOTFS/root/.mt5/drive_c/" | grep -i dx10 || echo "NO DX10 FILES AT C:"
cat "$ROOTFS/root/.mt5/drive_c/dx10-compile.log" 2>/dev/null | tail -15 || echo "no compile log"
if [ -f "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" ]; then
  cp "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" "$MT5DIR/MQL5/Experts/DX10Exec.ex5" && echo "ex5 -> Experts OK"
  cp "$ROOTFS/root/.mt5/drive_c/DX10Exec.mq5" "$MT5DIR/MQL5/Experts/DX10Exec.mq5"
else
  echo "COMPILE FAILED - no ex5"
fi
echo "--- restart terminal (nap EA moi) ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; pkill -f 'terminal6[4].exe'; sleep 5; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -3
echo "--- mo lai bridge + xac nhan AutoTrading ---"
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 10
PYTHONPATH=src timeout -k 10 300 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -8
echo "--- chup Navigator (cua so theo pid) ---"
SHOT="$HOME/mt5-nav2-$STAMP.png"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; command -v xdotool >/dev/null || apt-get install -y xdotool >/dev/null 2>&1; for W in \$(xdotool search --name '.*' 2>/dev/null); do echo \"W=\$W name=[\$(xdotool getwindowname \"\$W\" 2>/dev/null)] pid=\$(xdotool getwindowpid \"\$W\" 2>/dev/null) geo=\$(xdotool getwindowgeometry \"\$W\" 2>/dev/null | tr '\n' ' ')\"; done; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" | head -1); echo \"terminal W=\$W pid=\$PID\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool key ctrl+n; sleep 2; import -window root /root/mt5-nav2-$STAMP.png && echo shot-ok" 2>&1 | tail -12
[ -f "$ROOTFS/root/mt5-nav2-$STAMP.png" ] && cp "$ROOTFS/root/mt5-nav2-$STAMP.png" "$SHOT" && ls -la "$SHOT" || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step2-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-nav2-$STAMP.png"
true
