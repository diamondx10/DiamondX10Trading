#!/data/data/com.termux/files/usr/bin/bash
# Task 006 (2026-12-15): get MT5 logged in and the bridge answering.
# Evidence at authoring time (11:17 screenshots from Task 005):
# the first-run wizard dialog is GONE (s1 differs from s0), so the
# modal blocker is cleared; but the terminal is still not logged
# in (Navigator Accounts empty, Market Watch 0/0, black charts,
# Journal stops at the 18:51:24Z start lines, no authorized
# line). Task 006 is conditional so it is correct whatever
# Task 005's test-mt5 concluded:
#  1) test-mt5 against the running bridge;
#  2) on IPC-timeout failure only: restart the bridge with the
#     current bridge_server.py, test again;
#  3) on any remaining failure (incl. login failed): relaunch
#     the terminal with a /config auto-login ini built from
#     phone-ta/config.json (password never printed/uploaded,
#     ini deleted after use), wait for "authorized" in the MT5
#     log, restart bridge, test again;
#  4) on "MT5 bridge OK": backfill FTMO history, then the
#     XA-AW1 backtest, uploading the backtest log.
# Hang-proof like Task 005: timeout -k on external calls and an
# upload after every stage, so the 30-min agent cap cannot
# strand evidence.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-login-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
START=$(date +%s)
DONE=0
FAIL_KIND="none"

elapsed() { echo $(( $(date +%s) - START )); }

upload() { # localfile remotepath msg
  [ -f "$1" ] && timeout -k 10 180 python3 phone-ta/gh_upload.py "$1" "$2" "$3" \
    && echo "uploaded $2" || echo "upload skipped/failed: $1"
}

shot() { # tag
  echo "--- screenshot $1 (t+$(elapsed)s) ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc \
    'DISPLAY=:55 import -window root /tmp/mt5screen.png 2>/dev/null; ls -la /tmp/mt5screen.png'
  cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP-$1.png" 2>/dev/null \
    && echo "screenshot $1 saved" \
    && upload "$HOME/mt5screen-$STAMP-$1.png" "debug-logs/mt5screen-$STAMP-$1.png" "mt5 screen $1 $STAMP"
}

bridgelog() {
  echo "--- bridge.log ($1) ---"
  tail -30 "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null
}

mt5log() {
  local L
  L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
  echo "--- MT5 log $L (tail) ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    print(open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")[-4000:])
except Exception as e:
    print("log read failed:", e)
PY
}

wait_port() { # seconds
  python3 - "$1" <<'PY'
import socket, sys, time
limit = int(sys.argv[1]); t0 = time.time()
while time.time() - t0 < limit:
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812))
        print(f"port 18812 OPEN after ~{time.time()-t0:.0f}s"); sys.exit(0)
    except Exception:
        time.sleep(5)
print(f"port 18812 still CLOSED after {limit}s"); sys.exit(1)
PY
}

run_test() { # timeout seconds
  echo "--- test-mt5 (timeout $1, t+$(elapsed)s) ---"
  TEST_OUT=$(timeout -k 10 "$1" python3 phone-ta/phone_ta.py --test-mt5 2>&1)
  echo "$TEST_OUT"
  case "$TEST_OUT" in
    *"MT5 bridge OK"*) DONE=1; FAIL_KIND="none"; echo "test-mt5 OK";;
    *"login failed"*|*"login không"*) FAIL_KIND="login"; echo "test-mt5 FAILED (login)";;
    *"IPC timeout"*|*"initialize failed"*) FAIL_KIND="ipc"; echo "test-mt5 FAILED (ipc)";;
    *) FAIL_KIND="other"; echo "test-mt5 FAILED (other/timeout)";;
  esac
}

start_bridge() {
  echo "--- starting bridge with current bridge_server.py (t+$(elapsed)s) ---"
  pkill -9 -f 'bridge_serve[r].py'; sleep 3
  cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
  nohup proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine python "C:\bridge_server.py"' > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
  echo "bridge session pid: $!"
  wait_port 300
}

success_path() {
  echo "===== SUCCESS: backfill FTMO history (t+$(elapsed)s) ====="
  timeout -k 10 600 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-login-$STAMP.txt" "mt5 login $STAMP (post-backfill)"
  echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
  timeout -k 10 600 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
  echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  echo "--- backtest log tail ---"
  tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
  upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
}

{
echo "===== DX10 MT5 LOGIN $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
wait_port 10
bridgelog before
mt5log
shot s0

echo "===== STAGE 1: test-mt5 (running bridge) ====="
run_test 360
bridgelog after-stage1
upload "$LOG" "debug-logs/mt5-login-$STAMP.txt" "mt5 login $STAMP (stage1)"
[ "$DONE" = "1" ] && success_path

if [ "$DONE" != "1" ] && [ "$FAIL_KIND" != "login" ]; then
  echo "===== STAGE 2: restart bridge with current code ====="
  start_bridge
  shot s1
  run_test 360
  bridgelog after-stage2
  upload "$LOG" "debug-logs/mt5-login-$STAMP.txt" "mt5 login $STAMP (stage2)"
  [ "$DONE" = "1" ] && success_path
fi

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 3: relaunch terminal with /config auto-login ====="
  python3 - "$ROOTFS" <<'PY'
import json, sys
rootfs = sys.argv[1]
cfg = json.load(open("phone-ta/config.json"))
login = cfg.get("mt5_login"); server = cfg.get("mt5_server", "FTMO-Server")
pwd = cfg.get("mt5_password", "")
ini = rootfs + "/root/.mt5/drive_c/dx10-start.ini"
with open(ini, "w") as f:
    f.write("[Common]\nLogin=%s\nPassword=%s\nServer=%s\n" % (login, pwd, server))
print("ini written for login", login, "server", server, "(password not shown)")
PY
  pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'terminal6[4].exe'; sleep 3
  nohup proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable /config:C:\dx10-start.ini' > "$HOME/mt5-terminal-$STAMP.log" 2>&1 &
  echo "terminal relaunched pid: $!"
  python3 - "$MT5DIR" <<'PY'
import glob, os, sys, time
mt5dir = sys.argv[1]
def tail():
    files = sorted(glob.glob(mt5dir + "/logs/*.log"), key=os.path.getmtime)
    if not files: return ""
    try: return open(files[-1], "rb").read().decode("utf-16-le", "replace")
    except Exception: return ""
t0 = time.time()
while time.time() - t0 < 420:
    txt = tail()
    seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
    auth = "authorized" in seg
    mcp = "MCP" in seg and "started on 127.0.0.1" in seg
    print(f"login wait t+{time.time()-t0:.0f}s mcp={mcp} authorized={auth}", flush=True)
    if auth: print("terminal authorized"); break
    time.sleep(20)
else:
    print("login wait timed out after 420s")
PY
  mt5log
  shot s2
  start_bridge
  run_test 420
  bridgelog after-stage3
  rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
  upload "$LOG" "debug-logs/mt5-login-$STAMP.txt" "mt5 login $STAMP (stage3)"
  [ "$DONE" = "1" ] && success_path
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE FAIL_KIND=$FAIL_KIND (t+$(elapsed)s)"
mt5log
bridgelog final
shot final
echo "--- processes at end ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-login-$STAMP.txt" "mt5 login $STAMP"
