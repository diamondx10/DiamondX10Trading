#!/data/data/com.termux/files/usr/bin/bash
# DX10 Android LIVE — chay engine live day du tren dien thoai
# (Phase B parity). Mac dinh OBSERVE: chay du chu ky, ghi would-be,
# KHONG dat lenh, KHONG gui khuyen nghi Telegram. Mo lenh that can
# CA HAI khoa (Phase D): android_live.arm_orders=true trong
# config.yaml VA DX10_ARM_ORDERS=1 o shell nay.
# Dùng: bash run-live.sh [--check-only]
# Lan dau: chay `bash run.sh` mot lan de cai MT5 + cau noi + dang
# nhap (config.json), Ctrl+C, roi chay lenh nay.
set -e
cd "$(dirname "$0")"

echo "== Android live (observe mac dinh) =="
termux-wake-lock 2>/dev/null || true
trap 'termux-wake-unlock 2>/dev/null || true' EXIT

PY=$(command -v python3 || command -v python)
echo "Python: $($PY --version)"

# Phu thuoc engine: PyYAML + rpyc (client cau noi MT5)
$PY -c "import yaml" 2>/dev/null || {
  echo "Cai PyYAML..."
  pkg install -y python-yaml >/dev/null 2>&1 || $PY -m pip install pyyaml
}
$PY -c "import rpyc" 2>/dev/null || {
  echo "Cai rpyc..."
  $PY -m pip install rpyc==5.0.1
}

# MT5 + cau noi: bat neu chua chay (launcher se kiem tra suc khoe
# cau noi + xac thuc truoc khi chay live; that bai thi dung han).
if python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; then
  echo "MT5 + cau noi: dang chay (cong 18812)."
elif [ -f "$HOME/mt5bridge.sh" ]; then
  echo "MT5 + cau noi: dang bat..."
  (bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 &)
  for i in $(seq 1 30); do
    sleep 2
    python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null && break
  done
else
  echo "Chua co cau noi MT5 (~/mt5bridge.sh). Chay `bash run.sh` mot lan de cai dat, roi chay lai lenh nay."
  exit 1
fi

# Che do live giu quyen ghi TA: dung phone_ta.py neu dang chay
# (run.sh loop cung se tu dung ghi TA nho khoa che do; dung han
# run.sh bang Ctrl+C o phien cua no neu muon tiet kiem pin).
pkill -f "phone_ta.py" 2>/dev/null || true

echo "Khoi dong live engine (watchdog tu khoi dong lai khi crash)."
echo "Dung: Ctrl+C. Sau khi dung, `bash run.sh` quay ve che do TA-only."
exec $PY phone-ta/live_android.py "$@"
