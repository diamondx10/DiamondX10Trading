#!/data/data/com.termux/files/usr/bin/bash
# Task 047 (2026-12-16, v151): EA buoc 8 — chen khoi
# <expert> DX10Exec vao chart EURUSD (.chr UTF-16LE),
# restart terminal + bridge, kiem chung dx10_alive,
# diag (ea_check) va ea_probe (order_check + order_send
# volume=0 qua EA: 10014 = quyen algo tot, 10027 = EA
# chua duoc Allow Algo Trading).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step8-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 047 EA step8 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task047 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge + terminal, chen expert block ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
python3 -u phone-ta/attach_ea_chr.py 2>&1
echo "attach exit: $?"
echo "--- khoi dong terminal + bridge ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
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
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step8-$STAMP.txt"
true
