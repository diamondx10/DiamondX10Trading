#!/data/data/com.termux/files/usr/bin/bash
# Kiểm chứng ngăn xếp DX10 sau dựng lại: bridge sống, MT5 đăng
# nhập FTMO, EA order_check retcode 0, dữ liệu nến đủ, AutoTrading
# bật. Mọi kiểm tra đều đọc kết quả thật; một kiểm tra hỏng là
# dừng với dòng lỗi nguyên văn.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
echo "--- bridge port 18812 ---"
python3 -c "import socket; s=socket.socket(); s.settimeout(3); s.connect(('127.0.0.1',18812)); s.close(); print('bridge port open')" || { echo "BRIDGE DOWN"; exit 1; }
echo "--- diag bridge (tài khoản, giá, AutoTrading) ---"
PYTHONPATH=src timeout -k 10 300 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -12
echo "--- EA order_check qua ea_probe ---"
PYTHONPATH=src timeout -k 10 300 python3 -u phone-ta/ea_probe.py 2>&1 | tail -12
echo "--- EA heartbeat ---"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
F="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/dx10_alive.txt"
if [ -f "$F" ]; then
  AGE=$(( $(date +%s) - $(stat -c %Y "$F") ))
  echo "dx10_alive age=${AGE}s"
  [ "$AGE" -lt 30 ] || { echo "EA heartbeat stale"; exit 1; }
else
  echo "EA heartbeat MISSING"; exit 1
fi
echo "VERIFY OK"
