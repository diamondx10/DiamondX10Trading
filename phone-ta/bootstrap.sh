#!/data/data/com.termux/files/usr/bin/bash
# DX10 bootstrap — dựng lại toàn bộ nút giao dịch Android từ máy trắng.
#
# Chạy trong Termux sau khi: cài Termux + Termux:API từ F-Droid,
# git clone repo này, và chép lại phone-ta/config.json từ bản sao
# lưu (chứa bí mật, không nằm trên GitHub). Script chạy theo giai
# đoạn, mỗi giai đoạn kiểm chứng rồi mới đi tiếp; chạy lại được
# nhiều lần (bước đã xong sẽ bỏ qua).
#
# Giai đoạn:
#   0  Gói Termux nền (git, python, xdotool...)
#   1  proot Ubuntu + Hangover + shim execmod + MT5   (install_mt5.sh)
#   2  Cầu nối MT5 Python + rpyc                       (install_bridge.sh)
#   3  EA DX10Exec: biên dịch + gắn GUI + AutoTrading
#   4  Cấu hình: config.json, config.yaml, agent_loop
#   5  Kiểm chứng: bridge diag, EA order_check, backfill, arm engine
#
# Bước tay duy nhất: đăng nhập MT5 vào FTMO-Server trong giao diện
# MT5 (giai đoạn 3 nhắc rõ), và nhập bí mật vào config.json.
set -u
cd "$HOME/DiamondX10Trading" || { echo "Chưa clone repo DiamondX10Trading"; exit 1; }
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/bootstrap-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== DX10 bootstrap $STAMP $(date -u +%FT%TZ) ==="
fail() { echo "BOOTSTRAP FAILED: $1"; exit 1; }

echo "--- Giai đoạn 0: gói Termux nền ---"
pkg update -y >/dev/null 2>&1 || true
pkg install -y git python python-pip jq curl wget openssh proot-distro termux-api xdotool imagemagick 2>&1 | tail -2
python3 -c "import yaml" 2>/dev/null || pip install -q pyyaml rpyc tzdata
git --version || fail "git missing"

echo "--- Giai đoạn 1: MT5 qua proot/Hangover ---"
if [ -d "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5" ]; then
  echo "MT5 đã có — bỏ qua install_mt5"
else
  bash phone-ta/install_mt5.sh || fail "install_mt5"
fi

echo "--- Giai đoạn 2: cầu nối MT5 ---"
bash phone-ta/install_bridge.sh || fail "install_bridge"

echo "--- Giai đoạn 3: EA DX10Exec ---"
# Biên dịch EA bằng metaeditor (mẫu đã kiểm chứng Task 041):
# exe theo đường Unix, nguồn tại C:\DX10Exec.mq5, /compile + /log
# dạng Windows, chép .ex5 vào MQL5/Experts. Gắn EA bằng GUI:
# Navigator (13,401) mở cây → chuột phải DX10Exec (86,473) →
# Attach to Chart (155,487) → OK (917,648). Chi tiết tọa độ và
# bài học trong phone-ta/REBUILD.md.
bash phone-ta/ea_compile.sh || fail "ea_compile"
bash phone-ta/ea_attach_gui.sh || fail "ea_attach_gui"
bash phone-ta/autotrading_on.sh || fail "autotrading_on"

echo "--- Giai đoạn 4: cấu hình ---"
if [ ! -f phone-ta/config.json ]; then
  echo "THIẾU phone-ta/config.json — chép từ bản sao lưu rồi chạy lại bootstrap."
  fail "config.json missing"
fi
chmod 600 phone-ta/config.json
[ -f config.yaml ] || cp config.example.yaml config.yaml
# agent_loop: vòng lặp nhận task từ GitHub mỗi 5 phút
pgrep -f "agent_loop.sh" >/dev/null || nohup bash phone-ta/agent_loop.sh >/dev/null 2>&1 &
echo "agent_loop: $(pgrep -f agent_loop.sh | head -1)"

echo "--- Giai đoạn 5: kiểm chứng và arm ---"
bash phone-ta/verify_stack.sh || fail "verify_stack"
DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 45
pgrep -f "live_android.py" >/dev/null || fail "engine did not start"
pgrep -f "telegram-listen" >/dev/null || echo "listener chưa lên — kiểm log engine"
echo "BOOTSTRAP OK — engine armed. Kiểm chứng cuối: khuyến nghị thăm dò đầu tiên qua nút bấm Telegram."
echo "DONE=1"
