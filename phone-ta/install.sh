#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — Termux installer. Run once: bash install.sh
set -e
cd "$(dirname "$0")"

echo "== Cài Python và Termux:API =="
pkg update -y
pkg install -y python termux-api

echo "== Kiểm tra script =="
python -m py_compile phone_ta.py && echo "phone_ta.py OK"

if [ ! -f config.json ]; then
  cp config.example.json config.json
  echo ""
  echo "Đã tạo config.json từ mẫu. Mở file và điền 3 giá trị:"
  echo "  nano config.json"
  echo "  - twelvedata_api_key: khóa miễn phí từ twelvedata.com"
  echo "  - telegram_bot_token: lấy từ @BotFather (/mybots -> API Token)"
  echo "  - telegram_chat_id: ID chat riêng của ông chủ với bot"
  echo "Sau khi điền xong, chạy: python phone_ta.py --test-telegram"
else
  echo "config.json đã có, giữ nguyên."
fi

echo ""
echo "== Việc còn lại (làm trong Cài đặt của máy, một lần) =="
echo "1. Cài đặt -> Ứng dụng -> Termux -> Pin -> Không hạn chế"
echo "2. Cài đặt -> Ứng dụng -> Quyền -> Tự khởi động -> bật Termux"
echo "3. Màn hình đa nhiệm -> khóa (ổ khóa) thẻ Termux"
echo "4. Cài app Termux:API từ F-Droid (để termux-wake-lock hoạt động)"
echo ""
echo "Chạy thử một chu kỳ:  python phone_ta.py --once --dry-run"
echo "Chạy thật:            bash run.sh"
