#!/data/data/com.termux/files/usr/bin/bash
# DX10 MT5 bridge debug collector.
# Thu thập toàn bộ trạng thái MT5/cầu nối vào một log và đẩy
# lên GitHub (debug-logs/) để kiểm tra từ xa. Không in giá trị
# bí mật nào (chỉ tên khóa + độ dài).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-debug-$STAMP.log"

{
echo "===== DX10 MT5 DEBUG $STAMP ====="
echo "--- git ---"
git log --oneline -3
git status --porcelain | head -20
echo "--- date / battery ---"
date
termux-battery-status 2>/dev/null | head -20
echo "--- processes ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "--- bridge port 18812 ---"
python3 - <<'PY'
import socket
s = socket.socket()
s.settimeout(5)
try:
    s.connect(("127.0.0.1", 18812))
    print("port 18812: OPEN")
except Exception as e:
    print("port 18812: CLOSED:", e)
PY
echo "--- config keys (no values) ---"
python3 - <<'PY'
import json
try:
    cfg = json.load(open("phone-ta/config.json"))
    for k in sorted(cfg):
        v = cfg[k]
        print(k, "len=", len(str(v)) if v is not None else None)
except Exception as e:
    print("config read failed:", e)
PY
echo "--- MT5 terminal logs ---"
MT5DIR="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5"
ls -la "$MT5DIR/logs" 2>&1 | tail -10
L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
echo "newest log: $L"
tail -80 "$MT5DIR/logs/$L" 2>&1
echo "--- prefix bridge_server.py present? ---"
ls -la "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/bridge_server.py" 2>&1
grep -n "sync_request_timeout\|terminal64.exe\|initialize" phone-ta/phone_ta.py phone-ta/bridge_server.py | head -20
echo "--- screenshot display :55 ---"
proot-distro login ubuntu -- bash -lc 'which import || apt-get install -y imagemagick >/dev/null 2>&1; DISPLAY=:55 import -window root /tmp/mt5screen.png && ls -la /tmp/mt5screen.png' 2>&1 | tail -5
echo "--- wineserver from a fresh proot session ---"
proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; timeout 20 wine cmd /c echo WINE-OK; echo EXIT:$?' 2>&1 | tail -5
echo "--- test-mt5 (timeout 220s) ---"
timeout 220 python3 phone-ta/phone_ta.py --test-mt5
echo "test-mt5 EXIT:$?"
echo "--- processes after test ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server' | grep -v grep
echo "--- MT5 log tail after test ---"
L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
tail -40 "$MT5DIR/logs/$L" 2>&1
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- uploading log to GitHub ---"
python3 - "$LOG" "$STAMP" <<'PY'
import base64, json, sys, urllib.request
log_path, stamp = sys.argv[1], sys.argv[2]
cfg = json.load(open("phone-ta/config.json"))
token = cfg.get("github_token") or cfg.get("github_pat") or ""
if not token:
    print("NO github_token in config.json — log kept at", log_path)
    sys.exit(0)
data = open(log_path, "rb").read()
path = f"debug-logs/mt5-debug-{stamp}.txt"
body = json.dumps({
    "message": f"mt5 debug log {stamp}",
    "content": base64.b64encode(data).decode(),
}).encode()
req = urllib.request.Request(
    f"https://api.github.com/repos/diamondx10/DiamondX10Trading/contents/{path}",
    data=body, method="PUT",
    headers={"Authorization": f"Bearer {token}",
             "Accept": "application/vnd.github+json",
             "User-Agent": "dx10-phone"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    print("UPLOADED:", path, out.get("commit", {}).get("sha", "")[:8])
except Exception as e:
    print("UPLOAD FAILED:", e, "— log kept at", log_path)
PY
