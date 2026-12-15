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

# proot-distro đổi bố cục thư mục theo phiên bản: installed-rootfs/
# (bản cũ) hoặc containers/<tên>/rootfs (bản 5.x). Dò cả hai.
ubuntu_rootfs() {
  if [ -d "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu" ]; then
    echo "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu"
  elif [ -d "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs" ]; then
    echo "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
  fi
}
UBUNTU_ROOTFS=$(ubuntu_rootfs)
if [ -z "$UBUNTU_ROOTFS" ]; then
  echo "Chưa thấy proot Ubuntu — cài MT5 trước (run.sh tự cài khi thiếu)."
  exit 1
fi
export UBUNTU_ROOTFS

echo "== Cài cầu nối MT5 =="
echo "-- 1/4 Trong Ubuntu/Wine: cài Python Windows 3.11.9 --"
proot-distro login ubuntu -- bash -lc '
set -e
export WINEPREFIX=/root/.mt5 WINEARCH=win64 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
# A stale X lock from a killed session makes Xvfb refuse to
# start; terminal64 then cannot create its window and exits
# cleanly after ~30s (nodrv_CreateWindow, 2026-12-15 debug).
# Clear the lock, start Xvfb, and wait for its socket.
pgrep Xvfb >/dev/null || rm -f /tmp/.X55-lock /tmp/.X11-unix/X55
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/tmp/xvfb.log 2>&1 &)
for i in $(seq 1 20); do
  [ -S /tmp/.X11-unix/X55 ] && break
  sleep 1
done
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
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
wine python -m pip install --upgrade pip
wine python -m pip install MetaTrader5 rpyc==5.0.1 "numpy<2"
wine python -c "import MetaTrader5, rpyc; print(\"MetaTrader5 + rpyc OK\")"
'

echo "-- 3/4 Đặt bridge_server.py vào Wine prefix + tạo lệnh bật cầu nối --"
cp bridge_server.py "$UBUNTU_ROOTFS/root/.mt5/drive_c/bridge_server.py"
# Cầu nối Phase A chỉ nhận kết nối có khóa bí mật (bridge_secret
# trong config.json). Đồng bộ khóa sang Wine prefix cạnh
# bridge_server.py; thiếu khóa thì tạo mới vào config.json.
python3 - <<'PYEOF'
import json, os, secrets
cfg = {}
if os.path.exists("config.json"):
    cfg = json.load(open("config.json"))
secret = str(cfg.get("bridge_secret") or "")
if not secret or secret.startswith("GENERATED"):
    secret = secrets.token_hex(32)
    cfg["bridge_secret"] = secret
    with open("config.json", "w") as f:
        json.dump(cfg, f, indent=2)
    os.chmod("config.json", 0o600)
    print("Đã tạo bridge_secret mới trong config.json.")
drive_c = os.path.join(
    os.environ.get("UBUNTU_ROOTFS", ""), "root/.mt5/drive_c")
with open(os.path.join(drive_c, "bridge_secret.txt"), "w") as f:
    f.write(secret + "\n")
print("Đã đồng bộ khóa cầu nối sang phía MT5.")
PYEOF
cat > "$HOME/mt5bridge.sh" <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
# Bật MT5 (nếu chưa chạy) + máy chủ cầu nối cổng 18812.
termux-wake-lock 2>/dev/null
proot-distro login ubuntu -- bash -lc '
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
# A stale X lock from a killed session makes Xvfb refuse to
# start; terminal64 then cannot create its window and exits
# cleanly after ~30s (nodrv_CreateWindow, 2026-12-15 debug).
# Clear the lock, start Xvfb, and wait for its socket.
pgrep Xvfb >/dev/null || rm -f /tmp/.X55-lock /tmp/.X11-unix/X55
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/tmp/xvfb.log 2>&1 &)
for i in $(seq 1 20); do
  [ -S /tmp/.X11-unix/X55 ] && break
  sleep 1
done
# Bracket trick: plain -f terminal64.exe also matches this
# session's own bash -lc argv (script text) and would skip
# the launch. Terminal stderr goes to a file, not /dev/null,
# so a failed launch leaves evidence.
pgrep -f 'terminal6[4].exe' >/dev/null || \
  (wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable >/tmp/terminal.log 2>&1 &)
# First start runs a full MQL recompilation under FEX; an
# initialize() during it times out and the package kills the
# terminal it launched (2026-12-14). Wait for the terminal log
# MCP line, then give compilation time to finish.
MT5LOG="/root/.mt5/drive_c/Program Files/MetaTrader 5/logs/$(date +%Y%m%d).log"
for i in $(seq 1 60); do
  # MT5 log is UTF-16LE: plain grep never matches.
  grep -aq "M.C.P. .s.t.a.r.t.e.d" "$MT5LOG" 2>/dev/null && break
  sleep 5
done
sleep 120
# Cầu nối chạy TIỀN CẢNH: proot giết tiến trình con khi phiên
# login kết thúc, nên background trong phiên rồi thoát là cầu
# nối chết theo (lỗi thật 2026-12-14: cổng 18812 từ chối dù
# script báo đã bật). Giữ phiên proot sống = cầu nối sống.
echo "MT5 + cầu nối đang bật (cổng 18812) — giữ phiên này mở."
wine python "C:\\bridge_server.py"
'
EOS
chmod +x "$HOME/mt5bridge.sh"

echo "-- 4/4 Cài rpyc phía Termux --"
$PY -m pip install pyyaml >/dev/null 2>&1 || echo "Chưa cài được PyYAML — cần cho backtest Android (pip install pyyaml)."
$PY -c "import yaml; print('PyYAML OK')" || true
PY=$(command -v python3 || command -v python)
$PY -m pip --version >/dev/null 2>&1 || $PY -m ensurepip --default-pip
$PY -m pip install rpyc==5.0.1
$PY -c "import rpyc; print('rpyc client OK')"

echo "Xong. Bật cầu nối: bash ~/mt5bridge.sh (run.sh cũng tự bật)."
echo "Kiểm chứng: cd ~/DiamondX10Trading/phone-ta && python phone_ta.py --test-mt5"
echo "Nhớ: MT5 phải đã đăng nhập tài khoản FTMO thì nến mới là feed FTMO."
