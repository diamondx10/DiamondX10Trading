#!/data/data/com.termux/files/usr/bin/bash
# Task 011 (2026-12-15, v112): get the terminal authorized,
# then prove the bridge.
# Task 010 evidence (mt5-stack-20261215-1345, DONE=0 at
# t+1012s): the single-supervisor session fixed the
# cross-session wineserver attach (port 18812 OPEN after
# ~75s, one wineserver at end), but test-mt5 still FAILED.
# bridge.log: portable initialize start 05:48:59Z failed
# 05:50:44Z elapsed=104s (-10003, "Pipe server didn't
# answer in 60 sec") while the terminal journal start
# segment only appeared 05:51:12Z -- the pipe wait expired
# before the cold terminal finished starting. The bare
# fallback wasted 384s (-10005) and the journal logged
# "terminal process already started" at 05:50:45Z and
# 05:54:08Z. Screenshots s2/final: MT5 sits at the login
# dialog (login + FTMO-Server pre-filled, password empty,
# save-password unchecked), Market Watch 0/0, journal has
# zero Network/authorized lines; servers.dat missing
# (Errno 2). rpyc probe connected in 0.2s then timed out
# on root (bridge busy inside initialize).
# Task 011 attacks authorization first, initialize second:
#  S0 lean diagnostics: battery, processes, port owner,
#     bridge.log, full journal, config-file find
#     (servers.dat/accounts.dat/terminal.ini), xdotool and
#     Xlib availability, screenshot.
#  S1 revive Xvfb :55 if dead.
#  S2 single-supervisor stack again, but the terminal
#     launches WITH /config dx10-start.ini (login/password/
#     server from phone-ta/config.json; only login, server
#     and password length are logged). Bridge copy carries
#     the v112 initialize retry (3 portable attempts, no
#     bare fallback). Wait for port 18812 <=300s.
#  S3 wait up to 420s for journal authorization (segment
#     after the last "MetaTrader 5 x64 build" in the
#     newest day log; Network + authorized). Screenshot.
#  S4 if not authorized: GUI login on Xvfb :55 via
#     xdotool -- click the password field, type the
#     password from a chmod-600 tmp file (deleted right
#     after; only its length is logged), tick
#     save-password, click OK; poll authorization 300s.
#     Coordinates come from the dialog window geometry
#     when xdotool finds it, else the fixed 1600x900
#     positions seen on the Task 010 screenshots.
#     Delete dx10-start.ini once S3/S4 ends.
#  S5 test-mt5 1000s. On "MT5 bridge OK": backfill +
#     XA-AW1 backtest (420s caps). On failure with the
#     port open: rpyc probe 240s. Journal, bridge.log and
#     screenshots either way; uploads after every stage.
# The supervisor is left RUNNING at task end. Hang-proof:
# timeout -k everywhere.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-stack-$STAMP.log"
SUPLOG="$HOME/mt5-supervisor-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
START=$(date +%s)
DONE=0
AUTH=0

elapsed() { echo $(( $(date +%s) - START )); }

upload() { # localfile remotepath msg
  [ -f "$1" ] && timeout -k 10 180 python3 phone-ta/gh_upload.py "$1" "$2" "$3" \
    && echo "uploaded $2" || echo "upload skipped/failed: $1"
}

shot() { # tag
  echo "--- screenshot $1 (t+$(elapsed)s) ---"
  rm -f "$ROOTFS/tmp/mt5screen.png"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc \
    'DISPLAY=:55 import -window root /tmp/mt5screen.png; echo import-exit:$?; ls -la /tmp/mt5screen.png'
  if [ -f "$ROOTFS/tmp/mt5screen.png" ]; then
    cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP-$1.png" \
      && echo "screenshot $1 saved (fresh)" \
      && upload "$HOME/mt5screen-$STAMP-$1.png" "debug-logs/mt5screen-$STAMP-$1.png" "mt5 screen $1 $STAMP"
  else
    echo "screenshot $1 FAILED: no png produced (X display down?)"
  fi
}

bridgelog() {
  echo "--- bridge.log ($1) ---"
  tail -30 "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null
  echo "--- supervisor log tail ($1) ---"
  tail -40 "$SUPLOG" 2>/dev/null || echo "no supervisor log yet"
}

mt5log_full() {
  local L
  L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
  echo "--- MT5 log $L (FULL, cap 12000 chars) ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    txt = open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")
    print(txt[-12000:])
    print("--- Network/authorized/failed lines ---")
    hits = [ln for ln in txt.splitlines()
            if any(k in ln for k in ("Network", "authorized", "failed",
                                     "Authorization", "login"))]
    print("\n".join(hits[-30:]) if hits else "(none)")
except Exception as e:
    print("log read failed:", e)
PY
}

port_owner() {
  python3 - <<'PY'
import os
port = 18812
inodes = set()
for f in ("/proc/net/tcp", "/proc/net/tcp6"):
    try: lines = open(f).read().splitlines()[1:]
    except Exception: continue
    for ln in lines:
        p = ln.split()
        if len(p) > 9 and int(p[1].rsplit(":", 1)[1], 16) == port and p[3] == "0A":
            inodes.add(p[9])
print("listen inodes:", sorted(inodes) if inodes else "none")
PY
}

port_open() {
  python3 - <<'PY'
import socket, sys
s = socket.socket(); s.settimeout(3)
try:
    s.connect(("127.0.0.1", 18812)); s.close(); sys.exit(0)
except Exception:
    sys.exit(1)
PY
}

wait_auth() { # seconds -- sets AUTH=1 when the journal authorizes
  python3 - "$MT5DIR" "$1" <<'PY'
import glob, os, sys, time
mt5dir = sys.argv[1]; budget = int(sys.argv[2])
def read_latest():
    files = sorted(glob.glob(mt5dir + "/logs/*.log"), key=os.path.getmtime)
    if not files: return "", ""
    try:
        return files[-1], open(files[-1], "rb").read().decode("utf-16-le", "replace")
    except Exception:
        return files[-1], ""
t0 = time.time()
while time.time() - t0 < budget:
    name, txt = read_latest()
    seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
    low = seg.lower()
    auth = "authorized" in low
    net = [ln for ln in seg.splitlines() if "Network" in ln]
    print(f"auth wait t+{time.time()-t0:.0f}s log={os.path.basename(name)} "
          f"seg_chars={len(seg)} network_lines={len(net)} authorized={auth}",
          flush=True)
    if net:
        print("last Network line:", net[-1].strip()[:200], flush=True)
    if auth:
        print("AUTHORIZED in journal segment"); sys.exit(0)
    time.sleep(20)
print("auth wait timed out after %ds" % budget)
sys.exit(1)
PY
  if [ $? -eq 0 ]; then AUTH=1; else AUTH=0; fi
  echo "wait_auth result AUTH=$AUTH (t+$(elapsed)s)"
}

run_test() { # timeout seconds
  echo "--- test-mt5 (timeout $1, t+$(elapsed)s) ---"
  TEST_OUT=$(timeout -k 10 "$1" python3 phone-ta/phone_ta.py --test-mt5 2>&1)
  echo "$TEST_OUT"
  case "$TEST_OUT" in
    *"MT5 bridge OK"*) DONE=1; echo "test-mt5 OK";;
    *) echo "test-mt5 FAILED";;
  esac
}

probe_rpc() {
  echo "--- rpyc probe (t+$(elapsed)s) ---"
  timeout -k 10 240 python3 - <<'PY'
import json, time
t0 = time.time()
def log(*a): print(f"[{time.time()-t0:7.1f}s]", *a, flush=True)
cfg = json.load(open("phone-ta/config.json"))
secret = cfg.get("bridge_secret", "")
import rpyc
log("rpyc connect start")
conn = rpyc.connect(cfg.get("mt5_bridge_host", "127.0.0.1"),
                    int(cfg.get("mt5_bridge_port", 18812)),
                    config={"allow_pickle": False,
                            "sync_request_timeout": 200})
log("connected")
root = conn.root
log("authenticate ->", root.authenticate(secret))
log("initialize single attempt start")
ok = root.initialize()
log("initialize ->", ok, "last_error=", tuple(root.last_error()))
if ok:
    try: log("dx_account ->", root.dx_account())
    except Exception as e: log("dx_account raised", type(e).__name__, e)
conn.close()
log("probe done")
PY
  echo "probe EXIT:$? (t+$(elapsed)s)"
}

success_path() {
  if [ -f backtest-xauusd-aw1-ftmo.log ] \
     && [ -n "$(find backtest-xauusd-aw1-ftmo.log -mmin -180 2>/dev/null)" ] \
     && grep -qi "trades" backtest-xauusd-aw1-ftmo.log; then
    echo "===== SUCCESS: fresh backtest log (<3h) with trades summary exists, skipping rerun ====="
    tail -80 backtest-xauusd-aw1-ftmo.log
    upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP (fresh, from earlier task)"
    return
  fi
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (pre-backfill)"
  echo "===== SUCCESS: backfill FTMO history (t+$(elapsed)s) ====="
  timeout -k 10 420 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (post-backfill)"
  echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
  timeout -k 10 420 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
  echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  echo "--- backtest log tail ---"
  tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
  upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
}

{
echo "===== DX10 MT5 LOGIN STACK $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "--- port owner (S0) ---"
port_owner
bridgelog S0
mt5log_full
echo "--- MT5 config files (find) ---"
find "$MT5DIR" -maxdepth 3 \( -name 'servers.dat' -o -name 'accounts.dat' \
  -o -name 'terminal.ini' -o -name 'common.ini' -o -name 'settings.ini' \) \
  -exec ls -la {} \; 2>/dev/null || echo "find failed"
echo "--- install dir top ---"
ls -la "$MT5DIR" 2>/dev/null | head -25
echo "--- xdotool / Xlib availability ---"
timeout -k 5 60 proot-distro login ubuntu -- bash -lc \
  'command -v xdotool || echo "xdotool MISSING"; command -v xwininfo || echo "xwininfo MISSING"; python3 -c "import Xlib; print(\"Xlib ok\")" 2>&1 | tail -1'
shot s0
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (S0)"

echo "===== STAGE 1: revive Xvfb :55 ====="
if ps aux | grep -E 'Xvfb :55' | grep -v grep > /dev/null; then
  echo "Xvfb already running"
else
  rm -f "$ROOTFS/tmp/.X55-lock" "$ROOTFS/tmp/.X11-unix/X55"
  nohup proot-distro login ubuntu -- bash -lc 'Xvfb :55 -screen 0 1600x900x24' > "$HOME/mt5-xvfb-$STAMP.log" 2>&1 &
  echo "Xvfb session pid: $!"
  timeout -k 5 120 proot-distro login ubuntu -- bash -lc \
    'for i in $(seq 1 24); do python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect(\"/tmp/.X11-unix/X55\")" 2>/dev/null && { echo "X55 socket ready"; exit 0; }; sleep 5; done; echo "X55 socket NOT ready after 120s"'
fi
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1)"

echo "===== STAGE 2: supervisor stack, terminal with /config login ====="
timeout -k 5 30 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; wineserver -k' 2>&1
pkill -9 -x wineserver; sleep 3
pkill -9 -f 'terminal6[4].exe'; pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'dx10-superviso[r]'; sleep 2
rm -rf "$ROOTFS/root/.mt5/.wineserver" 2>/dev/null
rm -rf "$ROOTFS/tmp/.wine-0" "$ROOTFS/tmp/.wine-1000" 2>/dev/null
echo "wineserver sockets cleared"
ps aux | grep -E 'wineserver|terminal64|bridge_server' | grep -v grep || echo "wine stack clear"
python3 - "$ROOTFS" <<'PY'
import json, sys
rootfs = sys.argv[1]
cfg = json.load(open("phone-ta/config.json"))
login = cfg.get("mt5_login"); server = cfg.get("mt5_server", "FTMO-Server")
pwd = str(cfg.get("mt5_password", ""))
ini = rootfs + "/root/.mt5/drive_c/dx10-start.ini"
with open(ini, "w") as f:
    f.write("[Common]\nLogin=%s\nPassword=%s\nServer=%s\n" % (login, pwd, server))
print("ini written: login", login, "server", server, "password_len", len(pwd))
PY
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
cat > "$ROOTFS/root/dx10-supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
echo "supervisor start $(date -u +%FT%TZ)"
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable /config:C:\dx10-start.ini &
echo "terminal wine pid $!"
sleep 30
echo "--- same-session attach check ---"
WINEDEBUG=+server timeout 60 wine cmd /c echo SAME-SESSION-ATTACH-OK 2>&1 | tail -10
echo "same-session attach EXIT:${PIPESTATUS[0]}"
echo "--- bridge start (same session) ---"
wine python -u "C:\bridge_server.py" &
BPID=$!
echo "bridge wine pid $BPID"
wait $BPID
echo "bridge exited $? at $(date -u +%FT%TZ)"
SUP
echo "supervisor written"
nohup proot-distro login ubuntu -- bash -lc 'bash /root/dx10-supervisor.sh' >> "$SUPLOG" 2>&1 &
echo "supervisor session pid: $!"
python3 - "$SUPLOG" <<'PY'
import socket, sys, time
suplog = sys.argv[1]; t0 = time.time()
while time.time() - t0 < 300:
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812)); s.close()
        print(f"port 18812 OPEN after ~{time.time()-t0:.0f}s"); sys.exit(0)
    except Exception:
        pass
    try:
        tail = open(suplog, "rb").read()[-4000:].decode("utf-8", "replace")
    except Exception:
        tail = ""
    if "cannot connect to it" in tail:
        print(f"FAIL-FAST: wineserver-connect error at t+{time.time()-t0:.0f}s"); sys.exit(2)
    if "bridge exited" in tail:
        print(f"FAIL-FAST: bridge exited at t+{time.time()-t0:.0f}s"); sys.exit(3)
    print(f"wait port t+{time.time()-t0:.0f}s closed", flush=True)
    time.sleep(15)
print("port 18812 not open after 300s"); sys.exit(1)
PY
echo "port wait EXIT:$? (t+$(elapsed)s)"
tail -30 "$SUPLOG" 2>/dev/null
shot s1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2)"

echo "===== STAGE 3: wait for /config authorization (420s) ====="
wait_auth 420
shot s2
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3)"

if [ "$AUTH" != "1" ]; then
  echo "===== STAGE 4: GUI login via xdotool ====="
  timeout -k 5 60 proot-distro login ubuntu -- bash -lc 'command -v xdotool' > /dev/null 2>&1 || {
    echo "xdotool missing: bounded apt install attempt (240s)"
    timeout -k 10 240 proot-distro login ubuntu -- bash -lc \
      'apt-get update -qq && apt-get install -y -qq xdotool' 2>&1 | tail -5
  }
  python3 - "$ROOTFS" <<'PY'
import json, os, sys
rootfs = sys.argv[1]
cfg = json.load(open("phone-ta/config.json"))
pwd = str(cfg.get("mt5_password", ""))
p = rootfs + "/tmp/dx10-pw.txt"
with open(p, "w") as f:
    f.write(pwd)
os.chmod(p, 0o600)
print("password tmp file written, len", len(pwd))
PY
  cat > "$ROOTFS/root/dx10-gui-login.sh" <<'GUI'
#!/bin/bash
export DISPLAY=:55
echo "--- visible windows ---"
xdotool search --onlyvisible --name "." 2>/dev/null | while read w; do
  echo "win $w name=$(xdotool getwindowname $w 2>/dev/null) geo=$(xdotool getwindowgeometry $w 2>/dev/null | tr '\n' ' ')"
done
# dialog geometry: pick a visible window ~500-600 wide, ~180-260 high
GEO=$(xdotool search --onlyvisible --name "." 2>/dev/null | while read w; do
  xdotool getwindowgeometry $w 2>/dev/null | awk -v w=$w '
    /Position:/ {split($2,a,","); x=a[1]; y=a[2]}
    /Geometry:/ {split($2,b,"x"); gw=b[1]; gh=b[2]}
    END {if (gw>=480 && gw<=620 && gh>=170 && gh<=280) print x, y, gw, gh, w}'
done | head -1)
if [ -n "$GEO" ]; then
  set -- $GEO; DX=$1; DY=$2
  echo "dialog window at $DX,$DY size $3x$4 (win $5)"
  PWX=$((DX+190)); PWY=$((DY+100)); CBX=$((DX+150)); CBY=$((DY+153)); OKX=$((DX+200)); OKY=$((DY+188))
else
  echo "dialog window not found by geometry: fixed 1600x900 coords"
  PWX=720; PWY=440; CBX=680; CBY=493; OKX=730; OKY=528
fi
echo "click password field $PWX,$PWY"
xdotool mousemove $PWX $PWY click 1; sleep 1
xdotool key ctrl+a; xdotool key Delete; sleep 1
echo "type password from tmp file"
xdotool type --clearmodifiers --delay 40 --file /tmp/dx10-pw.txt; sleep 1
echo "click save-password checkbox $CBX,$CBY"
xdotool mousemove $CBX $CBY click 1; sleep 1
echo "click OK $OKX,$OKY"
xdotool mousemove $OKX $OKY click 1; sleep 2
echo "gui login clicks done"
GUI
  timeout -k 10 180 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-gui-login.sh' 2>&1
  echo "gui EXIT:$? (t+$(elapsed)s)"
  rm -f "$ROOTFS/tmp/dx10-pw.txt" && echo "password tmp file deleted"
  shot s3
  wait_auth 300
  shot s4
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage4)"
fi
rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
mt5log_full
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (pre-test)"

echo "===== STAGE 5: test-mt5 (initialize retry + login via bridge) ====="
run_test 1000
bridgelog after-test
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage5-test)"
if [ "$DONE" = "1" ]; then
  success_path
else
  if port_open; then
    probe_rpc
    bridgelog after-probe
  else
    echo "port 18812 closed: rpyc probe skipped"
  fi
  mt5log_full
  shot s5
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage5)"
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE AUTH=$AUTH (t+$(elapsed)s)"
port_owner
mt5log_full
bridgelog final
shot final
echo "--- processes at end (supervisor left running) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP"
