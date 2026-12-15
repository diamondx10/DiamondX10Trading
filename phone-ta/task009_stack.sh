#!/data/data/com.termux/files/usr/bin/bash
# Task 009 (2026-12-15, v110): cold-restart the whole Wine stack
# (Task 008 plan, retimed after Task 007 ran to completion).
# Evidence at authoring time (Task 006 final state, t+1591s):
# only phone_ta.py and wineserver remain -- Xvfb :55, the
# bridge and terminal64 are all dead. Xvfb died between the
# s0 screenshot (t+2s) and s1 (t+371s): every later screenshot
# re-uploaded the same stale PNG (mtime frozen 03:34, blob
# f1cc572b) because `import` failed silently with 2>/dev/null.
# Stage 3's terminal relaunch therefore had no display and
# never logged a start; the bridge restart bound nothing
# durable (bridge.log frozen at 03:40:20Z, no bridge process
# at end). Task 007 (IPC probes) cannot fix a dead display,
# so Task 009 rebuilds the stack in order:
#  S0 snapshot: processes, port owner, bridge stdout tails,
#     Xvfb/socket state, MT5 log state.
#  S1 revive Xvfb :55 (clear stale lock/socket, start, prove
#     the X socket accepts), then a screenshot that deletes
#     the stale PNG first and verifies a fresh mtime.
#  S2 reset wineserver (no wine clients remain anyway), start
#     terminal64 /portable with the /config auto-login ini,
#     require a NEW start segment in the MT5 log (growth past
#     the pre-launch size), wait for "authorized" <=420s.
#  S3 verified bridge start (port closed proof, owner pid),
#     stepwise rpyc probe, test-mt5 850s.
#  S4 on IPC failure with an authorized terminal: direct MT5
#     probe under wine python bypassing the bridge.
# On "MT5 bridge OK": backfill + XA-AW1 backtest (skipped if a
# fresh backtest log <3h old exists). Hang-proof: timeout -k
# everywhere, upload after every stage, screenshot stderr kept.
# Task 007 final evidence (agent-20261215-1246, autorun
# EXIT:124): Stage 1 test-mt5 FAILED with bridge.log frozen at
# 2026-12-15T03:40:20Z (bare attempt start, no result for >1h);
# Stage 2 bridge restart: port 18812 not closed after 60s
# pkill, new bridge session pid 13942, port OPEN after ~0s,
# rpyc probe connected in 0.3s then hung with no authenticate
# return until the 1800s autorun cap. So TCP/rpyc accept works;
# the hang is inside the bridge->MT5 IPC call under the wedged
# wineserver 15705 (CPU 117:41). Task 009 therefore hard-kills
# wineserver FIRST (Stage 2), runs test-mt5 BEFORE the rpyc
# probe, caps probe at 420s and test at 500s, and uploads
# after the test so a later hang cannot eat the verdict or
# the Stage 4 direct probe.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-stack-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
START=$(date +%s)
DONE=0

elapsed() { echo $(( $(date +%s) - START )); }

upload() { # localfile remotepath msg
  [ -f "$1" ] && timeout -k 10 180 python3 phone-ta/gh_upload.py "$1" "$2" "$3" \
    && echo "uploaded $2" || echo "upload skipped/failed: $1"
}

shot() { # tag -- deletes stale png, keeps import stderr, verifies freshness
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
  echo "--- bridge stdout logs ---"
  ls -lt "$HOME"/mt5-bridge-*.log 2>/dev/null | head -3
  for f in $(ls -t "$HOME"/mt5-bridge-*.log 2>/dev/null | head -2); do
    echo "--- tail $f ---"
    tail -25 "$f"
  done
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

x_state() {
  echo "--- Xvfb state ---"
  ps aux | grep -E 'Xvfb' | grep -v grep || echo "no Xvfb process"
  ls -la "$ROOTFS/tmp/.X11-unix/" 2>/dev/null || echo "no X socket dir"
  ls -la "$ROOTFS/tmp/.X55-lock" 2>/dev/null || echo "no X55 lock file"
  timeout -k 5 30 proot-distro login ubuntu -- bash -lc \
    'python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect(\"/tmp/.X11-unix/X55\"); print(\"X55 socket ACCEPTS\")" 2>&1 || echo "X55 socket REFUSES"'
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
found = False
for pid in filter(str.isdigit, os.listdir("/proc")):
    try: fds = os.listdir("/proc/%s/fd" % pid)
    except Exception: continue
    for fd in fds:
        try: tgt = os.readlink("/proc/%s/fd/%s" % (pid, fd))
        except Exception: continue
        if tgt.startswith("socket:[") and tgt[8:-1] in inodes:
            try: cmd = open("/proc/%s/cmdline" % pid, "rb").read().replace(b"\0", b" ").decode("utf-8", "replace")
            except Exception: cmd = "?"
            print("owner pid=%s cmd=%s" % (pid, cmd))
            found = True
if inodes and not found:
    print("owner pid not visible from this /proc view")
PY
}

wait_port() { # seconds, mode open|closed
  python3 - "$1" "$2" <<'PY'
import socket, sys, time
limit = int(sys.argv[1]); mode = sys.argv[2]; t0 = time.time()
while time.time() - t0 < limit:
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812)); s.close()
        if mode == "open":
            print(f"port 18812 OPEN after ~{time.time()-t0:.0f}s"); sys.exit(0)
    except Exception:
        if mode == "closed":
            print(f"port 18812 CLOSED after ~{time.time()-t0:.0f}s"); sys.exit(0)
    time.sleep(5)
print(f"port 18812 not {mode} after {limit}s"); sys.exit(1)
PY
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
  timeout -k 10 420 python3 - <<'PY'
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
                            "sync_request_timeout": 400})
log("connected")
root = conn.root
log("authenticate ->", root.authenticate(secret))
try:
    log("constants ok:", bool(root.constants()))
except Exception as e:
    log("constants raised:", type(e).__name__, e)
log("initialize single attempt start")
ok = root.initialize()
log("initialize ->", ok, "last_error=", tuple(root.last_error()))
if ok:
    try: log("dx_account ->", root.dx_account())
    except Exception as e: log("dx_account raised:", type(e).__name__, e)
conn.close()
log("probe done")
PY
  echo "probe EXIT:$? (t+$(elapsed)s)"
}

start_bridge_verified() {
  echo "--- verified bridge restart (t+$(elapsed)s) ---"
  echo "port owner BEFORE:"
  port_owner
  pkill -9 -f 'bridge_serve[r].py'; sleep 3
  wait_port 60 closed || echo "WARNING: port still open after pkill"
  echo "port owner AFTER kill:"
  port_owner
  cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
  echo "=== bridge start $STAMP $(date -u +%FT%TZ) ===" >> "$HOME/mt5-bridge-$STAMP.log"
  nohup proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine python -u "C:\bridge_server.py"' >> "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
  echo "bridge session pid: $!"
  wait_port 300 open
  echo "port owner AFTER start:"
  port_owner
}

success_path() {
  if [ -f backtest-xauusd-aw1-ftmo.log ] && [ -n "$(find backtest-xauusd-aw1-ftmo.log -mmin -180 2>/dev/null)" ]; then
    echo "===== SUCCESS: fresh backtest log (<3h) exists, skipping rerun ====="
    tail -80 backtest-xauusd-aw1-ftmo.log
    upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP (fresh, from earlier task)"
    return
  fi
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (pre-backfill)"
  echo "===== SUCCESS: backfill FTMO history (t+$(elapsed)s) ====="
  timeout -k 10 600 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (post-backfill)"
  echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
  timeout -k 10 600 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
  echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  echo "--- backtest log tail ---"
  tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
  upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
}

{
echo "===== DX10 MT5 STACK RESTART $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "--- port owner (S0) ---"
port_owner
x_state
bridgelog S0
mt5log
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
x_state
shot s0
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1)"

echo "===== STAGE 2: reset wineserver, start terminal with /config ====="
# Task 007 S0 (12:46) proved wineserver 15705 is wedged: bridge
# stdout says "wine: a wine server seems to be running, but I
# cannot connect to it", and its CPU time grew 72:24 -> 117:41
# in 46 min (spinning). `wineserver -k` needs a working server
# connection, so hard-kill by name/pid and clear the socket dir.
timeout -k 5 30 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; wineserver -k' 2>&1
pkill -9 -x wineserver; sleep 3
if ps aux | grep -E 'wineserver' | grep -v grep > /dev/null; then
  echo "wineserver still alive after pkill -x; killing by pid"
  ps aux | grep -E 'wineserver' | grep -v grep | awk '{print $2}' | while read p; do kill -9 "$p" 2>/dev/null && echo "killed wineserver pid $p"; done
  sleep 3
fi
pkill -9 -f 'terminal6[4].exe'; pkill -9 -f 'bridge_serve[r].py'; sleep 2
rm -rf "$ROOTFS/root/.mt5/.wineserver" 2>/dev/null
rm -rf "$ROOTFS"/tmp/.wine-* 2>/dev/null
echo "wineserver sockets cleared"
ps aux | grep -E 'wineserver|terminal64|bridge_server' | grep -v grep || echo "wine stack clear"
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
PRE_SIZE=$(python3 - "$MT5DIR" <<'PY'
import glob, os, sys
files = sorted(glob.glob(sys.argv[1] + "/logs/*.log"), key=os.path.getmtime)
print(os.path.getsize(files[-1]) if files else 0)
PY
)
echo "MT5 log size before launch: $PRE_SIZE"
nohup proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable /config:C:\dx10-start.ini' > "$HOME/mt5-terminal-$STAMP.log" 2>&1 &
echo "terminal session pid: $!"
python3 - "$MT5DIR" "$PRE_SIZE" <<'PY'
import glob, os, sys, time
mt5dir = sys.argv[1]; pre = int(sys.argv[2])
def read_latest():
    files = sorted(glob.glob(mt5dir + "/logs/*.log"), key=os.path.getmtime)
    if not files: return "", 0
    try:
        raw = open(files[-1], "rb").read()
        return raw.decode("utf-16-le", "replace"), len(raw)
    except Exception:
        return "", 0
t0 = time.time(); new_start = False
while time.time() - t0 < 480:
    txt, size = read_latest()
    seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
    if size > pre and "MetaTrader 5 x64 build" in seg:
        new_start = True
    auth = "authorized" in seg
    mcp = "MCP" in seg and "started on 127.0.0.1" in seg
    print(f"login wait t+{time.time()-t0:.0f}s size={size} new_start={new_start} mcp={mcp} authorized={auth}", flush=True)
    if auth and new_start:
        print("terminal authorized (new start segment)"); break
    time.sleep(20)
else:
    print("login wait timed out after 480s; new_start=%s" % new_start)
PY
rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
mt5log
shot s1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2)"

echo "===== STAGE 3: verified bridge start + test (probe on failure) ====="
start_bridge_verified
bridgelog after-restart
run_test 500
bridgelog after-test
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-test)"
if [ "$DONE" != "1" ]; then
  probe_rpc
  bridgelog after-probe
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-probe)"
fi
shot s2
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3)"
[ "$DONE" = "1" ] && success_path

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 4: direct MT5 probe (bypass bridge) ====="
  cat > "$ROOTFS/root/.mt5/drive_c/dx10_probe.py" <<'PY'
import time, sys
t0 = time.time()
def log(*a): print(f"[{time.time()-t0:7.1f}s]", *a, flush=True)
try:
    import MetaTrader5 as mt5
    log("import ok", getattr(mt5, "__version__", None))
except Exception as e:
    log("import FAILED", type(e).__name__, e); sys.exit(0)
log("initialize portable attempt")
ok = mt5.initialize(path=r"C:\Program Files\MetaTrader 5\terminal64.exe", portable=True, timeout=120000)
log("portable ->", ok, "last_error=", mt5.last_error())
if not ok:
    log("initialize bare attempt")
    ok = mt5.initialize(timeout=60000)
    log("bare ->", ok, "last_error=", mt5.last_error())
if ok:
    ti = mt5.terminal_info()
    log("terminal_info:", ti._asdict() if ti else None)
    ai = mt5.account_info()
    log("account:", (ai.login, ai.server, ai.balance) if ai else None)
    log("symbols_total:", mt5.symbols_total())
    mt5.shutdown(); log("shutdown done")
import os
base = r"C:\Program Files\MetaTrader 5"
for sub in ("", r"\MQL5", r"\config", r"\Bases"):
    p = base + sub
    try: log("dir", p, sorted(os.listdir(p))[:20])
    except Exception as e: log("dir", p, "ERR", e)
PY
  timeout -k 10 300 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine python -u "C:\dx10_probe.py"' 2>&1
  echo "direct probe EXIT:$? (t+$(elapsed)s)"
  shot s3
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage4)"
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE (t+$(elapsed)s)"
port_owner
x_state
mt5log
bridgelog final
shot final
echo "--- processes at end ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP"
