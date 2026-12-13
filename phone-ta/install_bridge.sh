#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — cài cầu nối MT5 để phone_ta.py đọc nến trực tiếp
# từ MT5 desktop trên điện thoại (feed FTMO thật).
#
# Cách hoạt động: Python bản Windows chạy trong cùng môi trường Wine
# với MT5, cài gói MetaTrader5 + rpyc, và chạy bridge_server.py
# (máy chủ rpyc cổng 18812, chỉ nghe localhost). phone_ta.py ở
# Termux kết nối vào đó, ra lệnh cho MT5 lấy nến. MT5 phải đang
# chạy và đã đăng nhập tài khoản FTMO thì mới có nến feed FTMO.
# Cần mạng, khoảng 10-20 phút, cắm sạc. Lỗi ở bước nào script dừng
# và in rõ bước đó; TA vẫn chạy được bằng Twelve Data dự phòng.
set -e
cd "$(dirname "$0")"

if [ ! -d "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu" ]; then
  echo "Chưa thấy proot Ubuntu — cài MT5 trước (run.sh tự cài khi thiếu)."
  exit 1
fi

echo "== Cài cầu nối MT5 =="
echo "-- 1/4 Trong Ubuntu/Wine: cài Python Windows 3.11.9 --"
proot-distro login ubuntu -- bash -lc '
set -e
export WINEPREFIX=/root/.mt5 WINEARCH=win64 WINEDEBUG=-all DISPLAY=:55
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/dev/null 2>&1 &)
sleep 1
cd /tmp
if [ ! -f python-3.11.9-amd64.exe ]; then
  wget -O python-3.11.9-amd64.exe https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe
fi
timeout 900 wine python-3.11.9-amd64.exe /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 || true
sleep 3
wine python --version
'

echo "-- 2/4 Cài gói MetaTrader5 + rpyc (phía Windows) --"
proot-distro login ubuntu -- bash -lc '
set -e
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
wine python -m pip install --upgrade pip
wine python -m pip install MetaTrader5 rpyc==5.0.1
wine python -c "import MetaTrader5, rpyc; print(\"MetaTrader5 + rpyc OK\")"
'

echo "-- 3/4 Đặt bridge_server.py vào Wine prefix + tạo lệnh bật cầu nối --"
cp bridge_server.py "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.mt5/drive_c/bridge_server.py"
cat > "$HOME/mt5bridge.sh" <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
# Bật MT5 (nếu chưa chạy) + máy chủ cầu nối cổng 18812.
proot-distro login ubuntu -- bash -lc '
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/dev/null 2>&1 &)
sleep 1
pgrep -f terminal64.exe >/dev/null || \
  (wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable >/dev/null 2>&1 &)
sleep 5
pgrep -f bridge_server.py >/dev/null || (wine python "C:\\bridge_server.py" >/dev/null 2>&1 &)
echo "MT5 + cầu nối đã được gửi lệnh bật (cổng 18812)."
'
EOS
chmod +x "$HOME/mt5bridge.sh"

echo "-- 4/4 Cài rpyc phía Termux --"
PY=$(command -v python3 || command -v python)
$PY -m pip --version >/dev/null 2>&1 || $PY -m ensurepip --default-pip
$PY -m pip install rpyc==5.0.1
$PY -c "import rpyc; print('rpyc client OK')"

echo "Xong. Bật cầu nối: bash ~/mt5bridge.sh (run.sh cũng tự bật)."
echo "Kiểm chứng: cd ~/DiamondX10Trading/phone-ta && python phone_ta.py --test-mt5"
echo "Nhớ: MT5 phải đã đăng nhập tài khoản FTMO thì nến mới là feed FTMO."
