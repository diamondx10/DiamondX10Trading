#!/data/data/com.termux/files/usr/bin/bash
# DX10 Phone TA — hỏi bổ sung GitHub token nếu config.json chưa có.
#
# Lần đầu chạy run.sh hỏi token cùng lúc đăng nhập; nếu lúc đó bỏ
# qua bằng Enter, các lần chạy sau bước đăng nhập bị bỏ qua nên
# không còn chỗ nhập token (lỗi gặp trên máy thật 2026-12-14).
# Script này chạy mỗi lần run.sh khởi động: config chưa có
# github_token và đang chạy tương tác thì hỏi (gõ ẩn), Enter để
# bỏ qua; đã có token hoặc không tương tác thì im lặng thoát 0.
# Token chỉ lưu trong config.json trên điện thoại (chmod 600),
# không bao giờ in ra màn hình hay ghi log.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)

has_token() {
  $PY - <<'PYEOF'
import json, sys
try:
    cfg = json.load(open("config.json"))
except Exception:
    sys.exit(1)
v = str(cfg.get("github_token", ""))
sys.exit(0 if v and not v.startswith("PASTE") else 1)
PYEOF
}

if has_token; then
  exit 0
fi
if [ ! -t 0 ]; then
  exit 0
fi

echo "Chưa có GitHub token — điện thoại cần token để đẩy TA lên GitHub"
echo "(fine-grained PAT, quyền Contents đọc/ghi riêng repo DiamondX10Trading;"
echo "tạo tại github.com -> Settings -> Developer settings -> Fine-grained tokens)."
read -r -s -p "GitHub token (gõ ẩn, Enter để bỏ qua): " IN_GH_TOKEN; echo
if [ -z "$IN_GH_TOKEN" ]; then
  echo "Bỏ qua GitHub token — điện thoại sẽ không đẩy TA lên GitHub."
  exit 0
fi
IN_GH_TOKEN="$IN_GH_TOKEN" $PY - <<'PYEOF'
import json, os
cfg = json.load(open("config.json"))
cfg["github_token"] = os.environ.get("IN_GH_TOKEN", "")
with open("config.json", "w") as f:
    json.dump(cfg, f, indent=2)
os.chmod("config.json", 0o600)
print("Đã lưu GitHub token vào config.json.")
PYEOF
unset IN_GH_TOKEN
