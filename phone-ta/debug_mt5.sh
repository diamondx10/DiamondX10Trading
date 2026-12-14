#!/data/data/com.termux/files/usr/bin/bash
# DX10 MT5 all-in-one: sửa + bật + kiểm chứng + backfill +
# backtest, toàn bộ tee vào log và đẩy lên GitHub debug-logs/.
# Một lệnh duy nhất: bash phone-ta/debug_mt5.sh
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
  echo "--- MT5 log $L ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    print(open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")[-3000:])
except Exception as e:
    print("log read failed:", e)
PY
}

{
echo "===== DX10 MT5 ALL-IN-ONE $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'

echo "--- 1. kill leftovers + clear stale locks ---"
pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'terminal6[4].exe'
pkill -9 wineserver; pkill -9 Xvfb; sleep 2
rm -rf "$ROOTFS/tmp/.wine-*" "$ROOTFS/tmp/.X55-lock" \
       "$ROOTFS/tmp/.X11-unix/X55" 2>/dev/null
echo cleaned

echo "--- 2. sync bridge_server.py into prefix ---"
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" \
  && echo copied

echo "--- 3. write mt5bridge.sh (X-lock fix + compile wait) ---"
cat > "$HOME/mt5bridge.sh" <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock 2>/dev/null
proot-distro login ubuntu -- bash -lc '
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
pgrep Xvfb >/dev/null || rm -f /tmp/.X55-lock /tmp/.X11-unix/X55
pgrep Xvfb >/dev/null || (Xvfb :55 -screen 0 1600x900x24 >/tmp/xvfb.log 2>&1 &)
for i in $(seq 1 20); do [ -S /tmp/.X11-unix/X55 ] && break; sleep 1; done
pgrep -f 'terminal6[4].exe' >/dev/null || (wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable >/tmp/terminal.log 2>&1 &)
MT5LOG="/root/.mt5/drive_c/Program Files/MetaTrader 5/logs/$(date +%Y%m%d).log"
for i in $(seq 1 60); do grep -aq "M.C.P. .s.t.a.r.t.e.d" "$MT5LOG" 2>/dev/null && break; sleep 5; done
echo "MT5 up, waiting 120s for MQL compilation..."
sleep 120
echo "MT5 + bridge starting (port 18812)"
wine python "C:\\bridge_server.py"
'
EOS
chmod +x "$HOME/mt5bridge.sh" && echo written

echo "--- 4. start bridge session ---"
nohup bash "$HOME/mt5bridge.sh" > "$HOME/mt5-session-$STAMP.log" 2>&1 &
echo "bridge session pid: $!"

echo "--- 5. wait for port 18812 (up to 600s) ---"
python3 - <<'PY'
import socket, subprocess, time
for i in range(120):
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812))
        print(f"port OPEN after ~{i*5}s"); break
    except Exception:
        pass
    if i % 6 == 5:
        out = subprocess.run(
            "ps aux | grep -E 'terminal6[4]|Xvfb|bridge_serve[r]' "
            "| grep -v grep | wc -l", shell=True,
            capture_output=True, text=True).stdout.strip()
        print(f"t+{(i+1)*5}s procs(terminal+xvfb+bridge)={out}")
    time.sleep(5)
else:
    print("port still CLOSED after 600s")
PY

echo "--- session log ---"
cat "$HOME/mt5-session-$STAMP.log"
echo "--- terminal stderr ---"
cat "$ROOTFS/tmp/terminal.log" 2>/dev/null | tail -20
echo "--- xvfb log ---"
cat "$ROOTFS/tmp/xvfb.log" 2>/dev/null | tail -5
mt5log

echo "--- 5b. screenshot display :55 + bridge log ---"
proot-distro login ubuntu -- bash -lc 'DISPLAY=:55 import -window root /tmp/mt5screen.png 2>&1; ls -la /tmp/mt5screen.png' | tail -3
cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP.png" 2>/dev/null && echo screenshot-saved
sleep 60
echo "--- 6. test-mt5 ---"
TEST_OUT=$(timeout 700 python3 phone-ta/phone_ta.py --test-mt5)
TEST_EXIT=$?
echo "$TEST_OUT"
echo "test-mt5 EXIT:$TEST_EXIT"
case "$TEST_OUT" in *"MT5 bridge OK"*) TEST_EXIT=0;; *) TEST_EXIT=1;; esac
mt5log

if [ "$TEST_EXIT" = "0" ]; then
  echo "--- 7. backfill FTMO history ---"
  timeout 1200 python3 phone-ta/backfill_ftmo.py
  echo "backfill EXIT:$?"
  echo "--- 8. backtest XA-AW1 ---"
  timeout 1200 bash phone-ta/backtest-aw1.sh
  echo "backtest EXIT:$?"
else
  echo "--- skip backfill/backtest: test-mt5 failed ---"
fi

echo "--- bridge.log ---"
cat "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null | tail -30
echo "--- processes at end ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- uploading log to GitHub ---"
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
import os
shot = os.path.expanduser(f"~/mt5screen-{stamp}.png")
if os.path.exists(shot):
    sdata = open(shot, "rb").read()
    spath = f"debug-logs/mt5screen-{stamp}.png"
    sbody = json.dumps({"message": f"mt5 screen {stamp}",
                        "content": base64.b64encode(sdata).decode()}).encode()
    sreq = urllib.request.Request(
        f"https://api.github.com/repos/diamondx10/DiamondX10Trading/contents/{spath}",
        data=sbody, method="PUT",
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "dx10-phone"})
    try:
        with urllib.request.urlopen(sreq, timeout=60) as r:
            json.load(r)
        print("UPLOADED:", spath)
    except Exception as e:
        print("SCREEN UPLOAD FAILED:", e)
PY
