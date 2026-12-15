#!/data/data/com.termux/files/usr/bin/bash
# Task 039 (2026-12-16, v143): diag lai cho MetaTrader5
# 5.0.5735 bang file diag_bridge.py (Task 038 mat output
# diag trong ham bash). Neu 5.0.5735 cung -2 -> kich hoat
# duong EA DX10Exec o task ke tiep.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5ver5735-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 039 diag 5.0.5735 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task039 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -m pip install 'MetaTrader5==5.0.5735'" 2>&1 | tail -3
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -c \"import MetaTrader5; print('MetaTrader5', MetaTrader5.__version__)\"" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 10
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1
echo "diag exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "mt5ver5735-$STAMP.txt"
true
