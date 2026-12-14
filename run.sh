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
    "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
    "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" \
    "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.wine/drive_c/Program Files/MetaTrader 5/terminal64.exe"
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
  if python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; then
    echo "MT5 + cầu nối: đang chạy (cổng 18812)."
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
      python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null && break
    done
    python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null \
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
  if ! $PY -c "import rpyc" 2>/dev/null; then
    echo "Cài rpyc (client đọc nến từ MT5)..."
    $PY -m pip --version >/dev/null 2>&1 || $PY -m ensurepip --default-pip >/dev/null 2>&1 || true
    $PY -m pip install rpyc==5.0.1 || echo "Chưa cài được rpyc — TA sẽ dùng Twelve Data."
  fi
fi

echo "== 2/5 Đăng nhập (lần đầu) / kiểm tra thông tin đã lưu =="
login_complete() {
  $PY - <<'PYEOF'
import json, os, sys
try:
    cfg = json.load(open("config.json"))
except Exception:
    sys.exit(1)
def filled(k):
    v = str(cfg.get(k, ""))
    return bool(v) and not v.startswith("PASTE")
ok = filled("telegram_bot_token") and filled("telegram_chat_id") \
    and filled("mt5_login") and filled("mt5_password") \
    and filled("mt5_server")
sys.exit(0 if ok else 1)
PYEOF
}
if login_complete; then
  echo "Đã có thông tin đăng nhập trong config.json — bỏ qua bước đăng nhập."
else
  echo "Lần đầu chạy: nhập thông tin đăng nhập một lần, script lưu vào"
  echo "config.json (chỉ trên điện thoại này, không lên GitHub)."
  echo "Những lần chạy sau không cần nhập lại."
  read -r -p "Telegram bot token (@BotFather -> /mybots -> API Token): " IN_TG_TOKEN
  read -r -p "Telegram chat ID (ID chat riêng của ông chủ với bot): " IN_TG_CHAT
  read -r -p "MT5 login (số tài khoản FTMO): " IN_MT5_LOGIN
  read -r -s -p "MT5 password (gõ ẩn): " IN_MT5_PW; echo
  read -r -p "MT5 server [FTMO-Server]: " IN_MT5_SERVER
  IN_MT5_SERVER=${IN_MT5_SERVER:-FTMO-Server}
  read -r -p "Twelve Data API key (tùy chọn, Enter để bỏ qua): " IN_TD_KEY
  read -r -p "GitHub token (tùy chọn, Enter để bỏ qua — cần để điện thoại đẩy TA thay Windows): " IN_GH_TOKEN
  read -r -p "Mode gửi Telegram [alert]: " IN_MODE
  IN_MODE=${IN_MODE:-alert}
  read -r -p "Khung chạy [full] (full = 3 phiên như Windows / us_morning = chỉ sáng Mỹ): " IN_WINDOW
  IN_WINDOW=${IN_WINDOW:-full}
  export IN_TG_TOKEN IN_TG_CHAT IN_MT5_LOGIN IN_MT5_PW IN_MT5_SERVER IN_TD_KEY IN_GH_TOKEN IN_MODE IN_WINDOW
  $PY - <<'PYEOF'
import json, os, secrets
cfg = {
    "bridge_secret": secrets.token_hex(32),
    "mode": os.environ.get("IN_MODE") or "alert",
    "window": os.environ.get("IN_WINDOW") or "full",
    "data_source": "mt5",
    "mt5_bridge_host": "127.0.0.1",
    "mt5_bridge_port": 18812,
    "mt5_symbol": "XAUUSD",
    "mt5_login": os.environ.get("IN_MT5_LOGIN", ""),
    "mt5_password": os.environ.get("IN_MT5_PW", ""),
    "mt5_server": os.environ.get("IN_MT5_SERVER") or "FTMO-Server",
    "telegram_bot_token": os.environ.get("IN_TG_TOKEN", ""),
    "telegram_chat_id": os.environ.get("IN_TG_CHAT", ""),
    "twelvedata_api_key": os.environ.get("IN_TD_KEY", ""),
    "github_token": os.environ.get("IN_GH_TOKEN", ""),
}
with open("config.json", "w") as f:
    json.dump(cfg, f, indent=2)
os.chmod("config.json", 0o600)
print("Đã lưu thông tin đăng nhập vào config.json.")
PYEOF
  unset IN_MT5_PW
  if ! login_complete; then
    echo "Thông tin chưa đủ (cần Telegram token/chat ID + MT5 login/password/server). Chạy lại: bash run.sh"
    exit 1
  fi
fi

# Hỏi bổ sung GitHub token nếu config đã có nhưng chưa có token
# (bước đăng nhập bị bỏ qua ở các lần chạy sau nên không còn
# chỗ nhập — gh_token_prompt.sh xử lý, Enter để bỏ qua).
bash gh_token_prompt.sh || true

echo "== 2b/5 Khóa cầu nối MT5 (bridge_secret) =="
# Cầu nối MT5 (Phase A) chỉ nhận kết nối có khóa bí mật dùng chung.
# Tạo khóa nếu config chưa có, rồi ghi bản sao vào Wine prefix cạnh
# bridge_server.py để phía cầu nối đọc được.
$PY - <<'PYEOF'
import json, os, secrets
cfg = json.load(open("config.json"))
secret = str(cfg.get("bridge_secret") or "")
if not secret or secret.startswith("GENERATED"):
    secret = secrets.token_hex(32)
    cfg["bridge_secret"] = secret
    with open("config.json", "w") as f:
        json.dump(cfg, f, indent=2)
    os.chmod("config.json", 0o600)
    print("Đã tạo bridge_secret mới trong config.json.")
prefix = os.environ.get("PREFIX", "")
drive_c = ""
for cand in (
    "var/lib/proot-distro/installed-rootfs/ubuntu/root/.mt5/drive_c",
    "var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c",
):
    p = os.path.join(prefix, cand)
    if os.path.isdir(p):
        drive_c = p
        break
if os.path.isdir(drive_c):
    with open(os.path.join(drive_c, "bridge_secret.txt"), "w") as f:
        f.write(secret + "\n")
    print("Đã đồng bộ khóa cầu nối sang phía MT5.")
else:
    print("Chưa thấy Wine prefix — khóa cầu nối sẽ đồng bộ khi cài MT5 xong.")
PYEOF

# Cầu nối cũ (bản trước Phase A, chưa có khóa) còn chạy sau khi
# git pull sẽ từ chối client mới. Thử xác thực: thất bại thì chép
# bridge_server.py mới vào Wine prefix, giết cầu nối cũ và bật lại.
if [ -f "$HOME/mt5bridge.sh" ] && python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; then
  if ! $PY - <<'PYEOF'
import json, sys
try:
    import rpyc
    cfg = json.load(open("config.json"))
    conn = rpyc.connect("127.0.0.1", int(cfg.get("mt5_bridge_port", 18812)),
                        config={"allow_pickle": False})
    ok = bool(conn.root.authenticate(str(cfg.get("bridge_secret") or "")))
    conn.close()
    sys.exit(0 if ok else 1)
except Exception:
    sys.exit(1)
PYEOF
  then
    echo "Cầu nối MT5 bản cũ hoặc sai khóa — cập nhật và bật lại cầu nối..."
    DRIVE_C="$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu/root/.mt5/drive_c"
    [ -d "$DRIVE_C" ] || DRIVE_C="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c"
    cp bridge_server.py "$DRIVE_C/bridge_server.py" 2>/dev/null || true
    proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 1' >/dev/null 2>&1 || true
    bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 || true
    sleep 8
  fi
fi

echo "== 3/5 Kiểm tra đăng nhập =="
OUT=$($PY phone_ta.py --test-telegram)
echo "$OUT"
case "$OUT" in
  *FAILED*)
    echo "Telegram chưa kết nối được — kiểm tra lại telegram_bot_token và telegram_chat_id trong config.json."
    exit 1
    ;;
esac
$PY phone_ta.py --test-mt5 || echo "MT5 chưa đăng nhập được — TA sẽ thử lại mỗi chu kỳ; kiểm tra mt5_login/mt5_password/mt5_server trong config.json nếu lỗi kéo dài."

echo "== 4/5 Chạy =="
echo "Nhớ 3 cài đặt HyperOS (làm một lần): Pin của Termux = Không hạn chế;"
echo "Tự khởi động = bật; khóa thẻ Termux ở màn hình đa nhiệm. Cắm sạc khi chạy."
echo "Tắt màn hình vẫn chạy: wake-lock giữ CPU thức suốt phiên."
echo "Script chạy như TA trên Windows: cả tuần giao dịch, 3 phiên Á/Âu/Mỹ"
echo "(thứ 2 06:00 đến thứ 7 06:00 SGT), mỗi chu kỳ 15 phút; cuối tuần tự ngủ."
echo "Đổi khung bằng dòng \"window\" trong config.json (full / us_morning). Dừng bằng Ctrl+C."
termux-wake-lock 2>/dev/null || true
set +e
while true; do
  # Che do live Android (run-live.sh) dang giu quyen ghi TA thi
  # TA-only dung han o day (khong chay phone_ta.py song song).
  if $PY -c "import node_mode, sys; sys.exit(0 if node_mode.live_mode_active() else 1)" 2>/dev/null; then
    echo "[run.sh] Che do live Android dang chay (run-live.sh giu quyen ghi TA) — TA-only tam dung. Dung live bang Ctrl+C o phien run-live.sh, hoac Ctrl+C o day de thoat han."
    sleep 60
    continue
  fi
  # Hồi sinh MT5 + cầu nối nếu HyperOS giết ngầm giữa chừng
  if [ -f "$HOME/mt5bridge.sh" ] && ! python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; then
    echo "[run.sh] Cầu nối MT5 không phản hồi — bật lại..."
    (bash "$HOME/mt5bridge.sh" >/dev/null 2>&1 &)
    sleep 10
  fi
  $PY phone_ta.py
  echo "[run.sh] phone_ta.py đã thoát — chạy lại sau 30 giây (Ctrl+C để dừng hẳn)"
  sleep 30
done
