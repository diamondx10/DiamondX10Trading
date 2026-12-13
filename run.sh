#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — một lệnh chạy hết: cài đặt, cấu hình, kiểm tra, chạy.
# Dùng: bash run.sh   (từ thư mục gốc DiamondX10Trading)
set -e
cd "$(dirname "$0")/phone-ta"

echo "== 1/4 Cài đặt phụ thuộc =="
pkg install -y python termux-api nano >/dev/null 2>&1 || pkg install -y python termux-api nano
PY=$(command -v python3 || command -v python)
echo "Python: $($PY --version)"

echo "== 2/4 Cấu hình =="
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

echo "== 3/4 Kiểm tra Telegram =="
OUT=$($PY phone_ta.py --test-telegram)
echo "$OUT"
case "$OUT" in
  *FAILED*)
    echo "Telegram chưa kết nối được — kiểm tra lại telegram_bot_token và telegram_chat_id trong config.json."
    exit 1
    ;;
esac

echo "== 4/4 Chạy =="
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
