#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — một lệnh chạy hết: MT5 (kiểm tra/cài/bật), cầu nối
# dữ liệu, cấu hình, chạy TA. Dữ liệu mặc định lấy từ MT5 trên máy
# (feed FTMO); Twelve Data chỉ là dự phòng khi có khóa.
# Dùng: bash run.sh
set -e
cd "$(dirname "$0")/phone-ta"

echo "== 0/5 MT5: kiểm tra, cài nếu thiếu, bật =="
find_mt5() {
  MT5_EXE=""
  for cand in \
    "$HOME/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
    "$HOME/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
    "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
    "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe"
  do
    if [ -f "$cand" ]; then MT5_EXE="$cand"; break; fi
  done
}
find_mt5
if [ -z "$MT5_EXE" ]; then
  echo "MT5: chưa cài — cài ngay (Hangover, khoảng 20-40 phút, cắm sạc)..."
  bash install_mt5.sh || echo "Cài MT5 chưa xong — xem lỗi ở trên, lần chạy sau sẽ thử lại."
  find_mt5
fi
if [ -n "$MT5_EXE" ]; then
  echo "MT5: đã cài."
  if [ ! -f "$HOME/mt5bridge.sh" ]; then
    echo "Cầu nối dữ liệu MT5: chưa cài — cài ngay (khoảng 10-20 phút)..."
    bash install_bridge.sh || echo "Cài cầu nối chưa xong — xem lỗi ở trên, lần chạy sau sẽ thử lại."
  fi
  if python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null; then
    echo "MT5 + cầu nối: đang chạy (cổng 8001)."
  else
    echo "MT5 + cầu nối: đang bật..."
    if [ -f "$HOME/mt5bridge.sh" ]; then
      (bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 &)
    elif [ -f "$HOME/mt5.sh" ]; then
      (bash "$HOME/mt5.sh" >/dev/null 2>&1 &)
    else
      PREFIX_DIR=$(dirname "$(dirname "$(dirname "$(dirname "$MT5_EXE")")")")
      export WINEPREFIX="$PREFIX_DIR" WINEDEBUG=-all
      if [ -z "$DISPLAY" ]; then
        command -v Xvfb >/dev/null 2>&1 && (Xvfb :55 -screen 0 1600x900x24 >/dev/null 2>&1 &)
        export DISPLAY=:55
      fi
      (wine "$MT5_EXE" /portable >/dev/null 2>&1 &)
    fi
    for i in $(seq 1 30); do
      sleep 2
      python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null && break
    done
    python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null \
      && echo "MT5 + cầu nối: đã bật. (MT5 cần đã đăng nhập FTMO mới có nến.)" \
      || echo "Cầu nối chưa lên — TA sẽ thử lại mỗi chu kỳ; có khóa Twelve Data thì dùng dự phòng."
  fi
else
  echo "MT5: chưa cài được. TA sẽ dùng Twelve Data nếu có khóa trong config.json."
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
needs_config() {
  grep -q "PASTE_BOT_TOKEN\|PASTE_CHAT_ID" config.json
}
if needs_config; then
  echo "Điền 2 giá trị Telegram vào config.json (lưu: Ctrl+O, Enter; thoát: Ctrl+X):"
  echo "  - telegram_bot_token : @BotFather -> /mybots -> API Token"
  echo "  - telegram_chat_id   : ID chat riêng của ông chủ với bot"
  echo "  - twelvedata_api_key : tùy chọn (dự phòng khi MT5 trục trặc)"
  echo "  - mode               : alert (khuyên dùng) / full / both"
  nano config.json
fi
if needs_config; then
  echo "config.json chưa điền Telegram. Điền 2 giá trị Telegram rồi chạy lại: bash run.sh"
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
echo "Tắt màn hình vẫn chạy: wake-lock giữ CPU thức suốt phiên."
echo "Script chỉ chạy 08:00-12:00 giờ New York (21:00-01:00 SGT mùa đông),"
echo "ngoài khung giờ nó tự ngủ. Dừng bằng Ctrl+C."
termux-wake-lock 2>/dev/null || true
set +e
while true; do
  # Hồi sinh MT5 + cầu nối nếu HyperOS giết ngầm giữa chừng
  if [ -f "$HOME/mt5bridge.sh" ] && ! python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',8001)); s.close()" 2>/dev/null; then
    echo "[run.sh] Cầu nối MT5 không phản hồi — bật lại..."
    (bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 &)
    sleep 10
  fi
  $PY phone_ta.py
  echo "[run.sh] phone_ta.py đã thoát — chạy lại sau 30 giây (Ctrl+C để dừng hẳn)"
  sleep 30
done
