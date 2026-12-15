#!/data/data/com.termux/files/usr/bin/bash
# Task 031 (2026-12-16, v133): Task 030 that bai o buoc pip —
# wine bao "a wine server seems to be running, but I cannot
# connect to it" (wineserver cua stack dang chay chan wine
# client moi). Trinh tu moi: dung bridge truoc, pip install
# numpy<2, neu van loi thi wineserver -k va mo lai terminal,
# sau do mo lai bridge + chan doan order_check.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/numpy-fix2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 031 numpy pin lan 2 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task031 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
winepy() { timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python $1" 2>&1; }

echo "--- dung bridge truoc ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
echo "--- numpy hien tai ---"
winepy "-c \"import numpy; print('numpy', numpy.__version__)\"" | tail -3
echo "--- pip install numpy<2 ---"
winepy "-m pip install 'numpy<2'" | tail -6
VER=$(winepy "-c \"import numpy; print(numpy.__version__)\"" | tail -1)
echo "numpy sau pip: $VER"
case "$VER" in
  1.*) echo "numpy da <2" ;;
  *)
    echo "--- van chua duoc: wineserver -k va thu lai ---"
    proot-distro login ubuntu -- bash -lc "$WINE_ENV; wineserver -k; sleep 3" 2>&1 | tail -2
    winepy "-m pip install 'numpy<2'" | tail -6
    VER=$(winepy "-c \"import numpy; print(numpy.__version__)\"" | tail -1)
    echo "numpy sau lan 2: $VER"
    echo "--- mo lai terminal MT5 ---"
    proot-distro login ubuntu -- bash -lc "$WINE_ENV; pgrep Xvfb >/dev/null || (rm -f /tmp/.X55-lock /tmp/.X11-unix/X55; Xvfb :55 -screen 0 1600x900x24 >/tmp/xvfb.log 2>&1 &); sleep 2; pgrep -f 'terminal6[4].exe' >/dev/null || (wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 &); echo terminal launch issued" 2>&1 | tail -3
    sleep 90
    ;;
esac
echo "--- mo lai bridge ---"
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 15
echo "--- chan doan order_check ---"
bash phone-ta/task028_diag.sh 2>&1 | tail -25
echo "--- engine ---"
if pgrep -f "live_android.py" >/dev/null; then
  echo "engine alive"
else
  echo "engine chet — phong lai armed"
  setsid env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "logs/run-live-v133-$STAMP.log" 2>&1 < /dev/null &
  sleep 120
  pgrep -f "live_android.py" >/dev/null && echo "engine relaunched alive" || echo "ENGINE STILL DOWN"
  tail -15 "logs/run-live-v133-$STAMP.log" 2>/dev/null || true
fi
echo "DONE=1"
UP "$LOG" "numpy-fix2-$STAMP.txt"
true
