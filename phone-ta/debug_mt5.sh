#!/data/data/com.termux/files/usr/bin/bash
# DX10 MT5 bridge debug collector v2.
# Một phiên proot duy nhất: bật Xvfb + terminal64 (ghi stderr),
# theo dõi terminal sống/chết trong 5 phút, đếm file .ex5 biên
# dịch, rồi bật cầu nối trong cùng phiên và chạy --test-mt5.
# Toàn bộ tee vào log và đẩy lên GitHub debug-logs/.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-debug-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"

mt5log() {
  local L
  L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
  echo "--- MT5 log $L (UTF-16 decoded) ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    data = open(sys.argv[1], "rb").read()
    print(data.decode("utf-16-le", "replace")[-4000:])
except Exception as e:
    print("log read failed:", e)
PY
}

{
echo "===== DX10 MT5 DEBUG v2 $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- kill leftovers ---"
pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'terminal6[4].exe'
pkill -9 wineserver; sleep 2
rm -rf "$ROOTFS/tmp/.wine-*" 2>/dev/null
echo "--- .ex5 count before ---"
find "$MT5DIR/MQL5" -name '*.ex5' 2>/dev/null | wc -l
echo "--- start single proot session: Xvfb + terminal + bridge ---"
nohup proot-distro login ubuntu -- bash -lc '
export WINEPREFIX=/root/.mt5 DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
Xvfb :55 -screen 0 1600x900x24 >/tmp/xvfb.log 2>&1 &
sleep 2
echo "Xvfb pid: $(pgrep Xvfb)"
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable >/tmp/terminal.log 2>&1 &
echo "terminal launched"
sleep 300
echo "--- bridge start (same session) ---"
wine python "C:\\bridge_server.py"
' > "$HOME/mt5-session-$STAMP.log" 2>&1 &
echo "session pid: $!"
echo "--- watch terminal for 300s ---"
for i in $(seq 1 20); do
  sleep 15
  T=$(ps aux | grep 'terminal6[4]' | grep -v grep | wc -l)
  X=$(ps aux | grep 'Xvfb' | grep -v grep | wc -l)
  E=$(find "$MT5DIR/MQL5" -name '*.ex5' 2>/dev/null | wc -l)
  echo "t+$((i*15))s terminal_procs=$T xvfb=$X ex5=$E"
  if [ "$T" = "0" ]; then echo "TERMINAL DIED"; break; fi
done
echo "--- session log ---"
cat "$HOME/mt5-session-$STAMP.log"
echo "--- terminal stderr (wine) ---"
python3 - "$ROOTFS/tmp/terminal.log" <<'PY'
import sys
try:
    print(open(sys.argv[1], "rb").read().decode("utf-8", "replace")[-4000:])
except Exception as e:
    print("no terminal.log:", e)
PY
echo "--- xvfb log ---"
cat "$ROOTFS/tmp/xvfb.log" 2>/dev/null | tail -10
mt5log
echo "--- metaeditor log ---"
python3 - "$MT5DIR/logs/metaeditor.log" <<'PY'
import sys
try:
    print(open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")[-2000:])
except Exception as e:
    print("no metaeditor.log:", e)
PY
echo "--- wait for bridge port (up to 180s) ---"
python3 - <<'PY'
import socket, time
for i in range(36):
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812)); print("port OPEN after", i*5, "s"); break
    except Exception:
        time.sleep(5)
else:
    print("port still CLOSED")
PY
echo "--- test-mt5 ---"
timeout 220 python3 phone-ta/phone_ta.py --test-mt5
echo "test-mt5 EXIT:$?"
mt5log
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- uploading ---"
python3 - "$LOG" "$STAMP" <<'PY'
import base64, json, sys, urllib.request
log_path, stamp = sys.argv[1], sys.argv[2]
cfg = json.load(open("phone-ta/config.json"))
token = cfg.get("github_token") or ""
if not token:
    print("NO github_token — log at", log_path); sys.exit(0)
data = open(log_path, "rb").read()
path = f"debug-logs/mt5-debug-{stamp}.txt"
body = json.dumps({"message": f"mt5 debug log {stamp}",
                   "content": base64.b64encode(data).decode()}).encode()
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
    print("UPLOAD FAILED:", e)
PY
