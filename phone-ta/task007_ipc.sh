#!/data/data/com.termux/files/usr/bin/bash
# Task 007 (2026-12-15): localize the MT5 IPC hang.
# Evidence at authoring time (Task 006 stage 2, log stamp 1134):
# the bridge restart reported "port 18812 OPEN after ~0s", the
# 360s test-mt5 produced NO output, and bridge.log after stage 2
# is byte-identical to after stage 1 (last line 03:40:20Z) --
# no "portable attempt start", no 30s heartbeat from the v102
# code. So during that test window no initialize call reached
# a bridge writing to C:\bridge.log, and the port-open-in-0s
# suggests the old bridge may never have died (pkill unverified)
# or the new bridge never bound. Task 007 instruments each hop:
#  S0 snapshot: who owns port 18812 (/proc scan), bridge stdout
#     logs (mt5-bridge-*.log, never dumped before), bridge.log
#     candidates, MT5 authorized state, screenshot.
#  S1 test-mt5 with an 850s budget (Task 006 stage 3 may have
#     fixed it via /config auto-login; cheapest success check).
#  S2 verified bridge restart: kill the port owner by pid,
#     prove the port CLOSES, start the bridge with `python -u`,
#     prove the owner pid changed, dump bridge stdout, then a
#     stepwise rpyc probe (connect/auth/constants/initialize,
#     each timed) and test-mt5.
#  S3 direct MT5 probe under wine python, bypassing the bridge
#     entirely: initialize portable/bare with last_error, plus
#     terminal dir listing. Localizes bridge-vs-terminal.
#  S4 terminal relaunch with /config auto-login, only if the
#     MT5 log still lacks "authorized" (Task 006 stage 3 may
#     already have done it), then verified restart + test.
# On "MT5 bridge OK" at any stage: backfill + XA-AW1 backtest
# (skipped if a fresh backtest log <3h old already exists).
# Hang-proof: timeout -k on external calls, upload per stage.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-ipc-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
START=$(date +%s)
DONE=0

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

authorized_now() {
  python3 - "$MT5DIR" <<'PY'
import glob, os, sys
mt5dir = sys.argv[1]
files = sorted(glob.glob(mt5dir + "/logs/*.log"), key=os.path.getmtime)
txt = ""
if files:
    try: txt = open(files[-1], "rb").read().decode("utf-16-le", "replace")
    except Exception: txt = ""
seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
print("authorized" if "authorized" in seg else "not-authorized")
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
  timeout -k 10 900 python3 - <<'PY'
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
                            "sync_request_timeout": 900})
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
  echo "===== SUCCESS: backfill FTMO history (t+$(elapsed)s) ====="
  timeout -k 10 600 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP (post-backfill)"
  echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
  timeout -k 10 600 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
  echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  echo "--- backtest log tail ---"
  tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
  upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
}

{
echo "===== DX10 MT5 IPC PROBE $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "--- port owner (S0) ---"
port_owner
echo "authorized state: $(authorized_now)"
bridgelog S0
mt5log
shot s0
upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP (S0)"

echo "===== STAGE 1: test-mt5 850s (running bridge) ====="
run_test 850
bridgelog after-stage1
upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP (stage1)"
[ "$DONE" = "1" ] && success_path

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 2: verified bridge restart + rpyc probe ====="
  start_bridge_verified
  bridgelog after-restart
  probe_rpc
  bridgelog after-probe
  shot s1
  run_test 850
  bridgelog after-stage2
  upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP (stage2)"
  [ "$DONE" = "1" ] && success_path
fi

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 3: direct MT5 probe (bypass bridge) ====="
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
  shot s2
  upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP (stage3)"
fi

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 4: terminal relaunch with /config (if needed) ====="
  AUTH=$(authorized_now)
  echo "authorized state before stage4: $AUTH"
  if [ "$AUTH" != "authorized" ]; then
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
    shot s3
    start_bridge_verified
    rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
  else
    echo "terminal already authorized; skipping relaunch"
  fi
  run_test 850
  bridgelog after-stage4
  upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP (stage4)"
  [ "$DONE" = "1" ] && success_path
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE (t+$(elapsed)s)"
echo "authorized state: $(authorized_now)"
port_owner
mt5log
bridgelog final
shot final
echo "--- processes at end ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-ipc-$STAMP.txt" "mt5 ipc $STAMP"
