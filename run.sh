#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — một lệnh chạy hết: kiểm tra MT5, cài đặt, cấu hình, chạy.
# Dùng: bash run.sh                    (chạy TA điện thoại)
#       bash run.sh --install-mt5      (cài MT5 desktop qua Hangover, thử nghiệm)
#       bash run.sh --install-bridge   (cài cầu nối đọc nến từ MT5)
set -e
cd "$(dirname "$0")/phone-ta"
INSTALL_MT5=0
INSTALL_BRIDGE=0
[ "$1" = "--install-mt5" ] && INSTALL_MT5=1
[ "$1" = "--install-bridge" ] && INSTALL_BRIDGE=1

echo "== 0/5 Kiểm tra MT5 =="
MT5_EXE=""
for cand in \
  "$HOME/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
  "$HOME/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
  "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
  "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe"
do
  if [ -f "$cand" ]; then MT5_EXE="$cand"; break; fi
done

if [ -n "$MT5_EXE" ]; then
  if pgrep -f "terminal64\.exe" >/dev/null 2>&1; then
    echo "MT5 desktop: đã cài và đang chạy."
  else
    echo "MT5 desktop: đã cài, chưa chạy — đang bật..."
    PREFIX_DIR=$(dirname "$(dirname "$(dirname "$(dirname "$MT5_EXE")")")")
    export WINEPREFIX="$PREFIX_DIR" WINEDEBUG=-all
    if [ -z "$DISPLAY" ]; then
      command -v Xvfb >/dev/null 2>&1 && (Xvfb :55 -screen 0 1600x900x24 >/dev/null 2>&1 &)
      export DISPLAY=:55
    fi
    (wine "$MT5_EXE" /portable >/dev/null 2>&1 &)
    echo "Đã gửi lệnh bật MT5 (màn hình ảo :55, xem qua VNC/Termux:X11)."
  fi
  # Cầu nối mt5linux: bật nếu đã cài mà chưa chạy
  if [ -f "$HOME/mt5bridge.sh" ]; then
    if python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null; then
      echo "Cầu nối MT5: đang chạy (cổng 8001)."
    else
      echo "Cầu nối MT5: chưa chạy — đang bật..."
      (bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 &)
      for i in 1 2 3 4 5 6 7 8 9 10; do
        sleep 2
        python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null && break
      done
      python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null \
        && echo "Cầu nối MT5: đã bật." \
        || echo "Cầu nối MT5: chưa lên được — TA sẽ dùng Twelve Data dự phòng."
    fi
  elif [ "$INSTALL_BRIDGE" = "1" ]; then
    bash install_bridge.sh
  else
    echo "Cầu nối MT5: chưa cài. Cài bằng: bash run.sh --install-bridge"
  fi
else
  echo "MT5 desktop: chưa thấy bản cài Wine/Hangover trên máy."
  # Thử mở app MT5 Android (Android thường chặn app khác mở app — thử và báo thật)
  if am start -n net.metaquotes.metatrader5/.ui.MainActivity >/dev/null 2>&1; then
    echo "Đã mở app MT5 Android."
  else
    echo "App MT5 Android: script không mở được (Android chặn mở app chéo)."
    echo "Muốn xem chart bằng MT5 Android thì mở app bằng tay; TA điện thoại không cần MT5."
  fi
  if [ "$INSTALL_MT5" = "1" ]; then
    bash install_mt5.sh
  elif [ "$INSTALL_BRIDGE" = "1" ]; then
    echo "Cầu nối cần MT5 desktop trước: bash run.sh --install-mt5"
  else
    echo "Muốn cài MT5 desktop lên điện thoại (Hangover, thử nghiệm, vài GB):"
    echo "  bash run.sh --install-mt5"
  fi
fi

echo "== 1/5 Cài đặt phụ thuộc =="
pkg install -y python termux-api nano >/dev/null 2>&1 || pkg install -y python termux-api nano
PY=$(command -v python3 || command -v python)
echo "Python: $($PY --version)"
if [ -f config.json ] && ! grep -q '"data_source"[[:space:]]*:[[:space:]]*"twelvedata"' config.json; then
  if ! $PY -c "import mt5linux" 2>/dev/null; then
    echo "Cài client mt5linux (đọc nến từ MT5)..."
    $PY -m pip --version >/dev/null 2>&1 || $PY -m ensurepip --default-pip >/dev/null 2>&1 || true
    $PY -m pip install mt5linux || echo "Chưa cài được mt5linux — TA sẽ dùng Twelve Data."
  fi
fi

echo "== 2/5 Cấu hình =="
if [ ! -f config.json ]; then
  cp config.example.json config.json
fi
if grep -q "PASTE" config.json; then
  echo "Điền 3 giá trị vào config.json (lưu: Ctrl+O, Enter; thoát: Ctrl+X):"
  echo "  - twelvedata_api_key : khóa miễn phí từ twelvedata.com"
  echo "  - telegram_bot_token : @BotFather -> /mybots -> API Token"
  echo "  - telegram_chat_id   : ID chat riêng của ông chủ với bot"
  echo "  - mode               : alert (khuyên dùng) / full / both"
  nano config.json
fi
if grep -q "PASTE" config.json; then
  echo "config.json chưa điền xong. Điền đủ 3 giá trị rồi chạy lại: bash run.sh"
  exit 1
fi

echo "== 3/5 Kiểm tra Telegram =="
OUT=$($PY phone_ta.py --test-telegram)
echo "$OUT"
case "$OUT" in
  *FAILED*)
    echo "Telegram chưa kết nối được — kiểm tra lại telegram_bot_token và telegram_chat_id trong config.json."
    exit 1
    ;;
esac

echo "== 4/5 Chạy =="
echo "Nhớ 3 cài đặt HyperOS (làm một lần): Pin của Termux = Không hạn chế;"
echo "Tự khởi động = bật; khóa thẻ Termux ở màn hình đa nhiệm. Cắm sạc khi chạy."
echo "Script chỉ chạy 08:00-12:00 giờ New York (21:00-01:00 SGT mùa đông),"
echo "ngoài khung giờ nó tự ngủ. Dừng bằng Ctrl+C."
termux-wake-lock 2>/dev/null || true
set +e
while true; do
  $PY phone_ta.py
  echo "[run.sh] phone_ta.py đã thoát — chạy lại sau 30 giây (Ctrl+C để dừng hẳn)"
  sleep 30
done
