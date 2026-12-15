#!/data/data/com.termux/files/usr/bin/bash
# Task 030 (2026-12-16, v131): sua loi order_check/order_send
# (-2 'Unnamed arguments not allowed'). Nguyen nhan da biet:
# wheel MetaTrader5 dung voi numpy 1.x, hong duoi numpy 2.x
# (lenh doc van chay, lenh dat lenh chet ngay). Sua: pin
# numpy<2 trong Wine Python, khoi dong lai bridge, kiem chung
# order_check, hoi sinh engine neu chet.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/numpy-fix-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 030 numpy pin $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task030 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
echo "--- versions truoc khi sua ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -c \"import numpy; print('numpy', numpy.__version__); import MetaTrader5; print('MetaTrader5', MetaTrader5.__version__)\"" 2>&1 | tail -5
echo "--- pip install numpy<2 ---"
timeout -k 10 900 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -m pip install 'numpy<2'" 2>&1 | tail -8
echo "--- versions sau khi sua ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -c \"import numpy; print('numpy', numpy.__version__)\"" 2>&1 | tail -3
echo "--- khoi dong lai bridge ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
for i in $(seq 1 45); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 10
echo "--- kiem chung order_check (Task 028 diag) ---"
bash phone-ta/task028_diag.sh 2>&1 | tail -25
echo "--- engine con song? ---"
if pgrep -f "live_android.py" >/dev/null; then
  echo "engine alive"
else
  echo "engine chet — phong lai armed"
  setsid env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "logs/run-live-v131-$STAMP.log" 2>&1 < /dev/null &
  echo "engine pid $!"
  sleep 120
  pgrep -f "live_android.py" >/dev/null && echo "engine relaunched alive" || echo "ENGINE STILL DOWN"
  tail -20 "logs/run-live-v131-$STAMP.log" 2>/dev/null || true
fi
echo "DONE=1"
UP "$LOG" "numpy-fix-$STAMP.txt"
true
