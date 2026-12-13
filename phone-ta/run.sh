#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — runner: wake-lock + auto-restart loop.
# Run: bash run.sh   (cắm sạc trong suốt phiên)
cd "$(dirname "$0")"

termux-wake-lock 2>/dev/null || echo "termux-wake-lock không khả dụng — cài Termux:API"

while true; do
  echo "[run.sh] khởi động phone_ta.py lúc $(date)"
  python phone_ta.py
  echo "[run.sh] phone_ta.py thoát, khởi động lại sau 30 giây"
  sleep 30
done
