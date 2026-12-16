#!/data/data/com.termux/files/usr/bin/bash
# DX10Exec EA compile — mẫu đã kiểm chứng Task 041 (2026-12-16).
# exe gọi bằng đường Unix; nguồn tại C:\DX10Exec.mq5; /compile và
# /log dạng Windows; chép .ex5 vào MQL5/Experts. Dừng bridge trước
# khi biên dịch (wineserver theo phiên proot).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
cp phone-ta/ea/DX10Exec.mq5 "$ROOTFS/root/.mt5/drive_c/DX10Exec.mq5" || { echo "mq5 copy failed"; exit 1; }
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/metaeditor64.exe\" /compile:\"C:\\DX10Exec.mq5\" /log:\"C:\\dx10-compile.log\"" 2>&1 | tail -5
if [ -f "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" ]; then
  cp "$ROOTFS/root/.mt5/drive_c/DX10Exec.ex5" "$MT5DIR/MQL5/Experts/DX10Exec.ex5"
  cp "$ROOTFS/root/.mt5/drive_c/DX10Exec.mq5" "$MT5DIR/MQL5/Experts/DX10Exec.mq5"
  echo "EA compiled -> Experts OK"
else
  echo "COMPILE FAILED"; tail -15 "$ROOTFS/root/.mt5/drive_c/dx10-compile.log" 2>/dev/null; exit 1
fi
# restart terminal để Navigator nạp EA, mở lại bridge
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; pkill -f 'terminal6[4].exe'; sleep 5; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py"
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-bootstrap.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null && break; done
python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null && echo "Bridge up." || { echo "BRIDGE DOWN"; exit 1; }
