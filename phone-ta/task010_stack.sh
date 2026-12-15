#!/data/data/com.termux/files/usr/bin/bash
# Task 010 (2026-12-15, v111): single-supervisor Wine stack.
# Task 009 evidence (agent-20261215-1321, autorun EXIT:0,
# DONE=0 at t+854s): Xvfb revived (pid 15026, X55 ACCEPTS);
# terminal64 relaunched 05:23:17 UTC with /config ini
# ("successfully initialized from start config", MCP
# 127.0.0.1:22346) but the journal shows NO Network /
# authorization lines at all (last entry 05:26:34 Tester
# cloud; Market Watch 0/0 on screenshots s1/s2/s3/final);
# the login detector also missed the day-log rollover
# (size 10094 -> 886 -> 3290, new_start stayed False).
# Bridge restart (session pid 15518) never opened port
# 18812 in 300s: bridge stdout is "wine: a wine server
# seems to be running, but I cannot connect to it. (pid
# 15131)" -- the bridge wine client, launched from its own
# proot session with env identical to the terminal's
# (WINEPREFIX=/root/.mt5, DISPLAY=:55, LD_PRELOAD shim),
# cannot attach to the wineserver that the terminal's own
# proot session created. test-mt5 FAILED (Connection
# refused), rpyc probe EXIT:1, direct probe EXIT:1 with
# the same wineserver message; bridge.log still frozen at
# 2026-12-15T03:40:20Z. Backfill/backtest never ran.
# Task 010 removes the cross-session variable and the
# /config wait:
#  S0 diagnostics BEFORE touching the stack: wineserver
#     socket dirs (/tmp/.wine-0, $WINEPREFIX/.wineserver),
#     wineserver /proc cmdline+environ+fds, WINEPREFIX
#     dev/ino stat from TWO separate proot invocations,
#     a WINEDEBUG=+server attach attempt, a unix-socket
#     connect test, plus servers.dat FTMO presence and
#     the full current-day MT5 journal.
#  S1 revive Xvfb :55 if dead (Task 009 logic).
#  S2 kill the stack, clear BOTH wineserver socket homes,
#     then start ONE supervisor proot session that runs
#     terminal64 /portable and bridge_server.py as wine
#     clients of the SAME session (same-session attach
#     check with +server logged first). No /config ini:
#     phone_ta.py --test-mt5 already does initialize ->
#     dx_account -> login(login,password,server) -> rates,
#     so authorization happens through the bridge.
#     Wait for port 18812 <=300s with fail-fast on the
#     wineserver-connect error in the supervisor log.
#  S3 test-mt5 500s. On "MT5 bridge OK": backfill +
#     XA-AW1 backtest (480s caps; fresh-log skip only
#     when the log carries a trades summary). On failure
#     with the port open: rpyc probe 240s. Either way:
#     post-login journal (Network lines), servers diag,
#     screenshots, uploads after every stage.
#  S4 on failure: cross-session attach evidence (fresh
#     proot session, +server) + direct MT5 probe 180s.
# The supervisor is left RUNNING at task end so the stack
# survives for the next task / live use. Hang-proof:
# timeout -k everywhere, uploads after every stage.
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
  echo "--- supervisor log tail ($1) ---"
  tail -40 "$SUPLOG" 2>/dev/null || echo "no supervisor log yet"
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

mt5log_full() { # whole current-day journal + Network grep (small file)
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

port_open() { # exit 0 if 18812 accepts
  python3 - <<'PY'
import socket, sys
s = socket.socket(); s.settimeout(3)
try:
    s.connect(("127.0.0.1", 18812)); s.close(); sys.exit(0)
except Exception:
    sys.exit(1)
PY
}

ws_diag() { # wineserver socket forensics, run BEFORE killing anything
  echo "--- wineserver socket dirs (Termux view) ---"
  ls -la "$ROOTFS/tmp/" 2>/dev/null | grep -i wine || echo "no .wine* in rootfs/tmp"
  ls -la "$ROOTFS/tmp/.wine-0/" 2>/dev/null
  ls -la "$ROOTFS/tmp/.wine-0"/server-*/ 2>/dev/null | head -30
  ls -la "$ROOTFS/root/.mt5/.wineserver" 2>/dev/null || echo "no prefix .wineserver dir"
  echo "--- wineserver /proc state ---"
  for p in $(pgrep -x wineserver 2>/dev/null); do
    echo "wineserver pid $p cmdline:"; tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null; echo
    echo "environ (wine/tmp/home):"; tr '\0' '\n' < "/proc/$p/environ" 2>/dev/null | grep -iE 'WINE|TMP|DISPLAY|HOME'
    echo "fds:"; ls -l "/proc/$p/fd" 2>/dev/null | head -25
  done
  echo "--- WINEPREFIX stat from proot session A ---"
  timeout -k 5 60 proot-distro login ubuntu -- bash -lc \
    'stat -c "A dev=%d ino=%i %n" /root/.mt5; ls -la /tmp/.wine-0/ 2>/dev/null; ls -la /tmp/.wine-0/server-*/ 2>/dev/null | head -20'
  echo "--- WINEPREFIX stat from proot session B (separate invocation) ---"
  timeout -k 5 60 proot-distro login ubuntu -- bash -lc \
    'stat -c "B dev=%d ino=%i %n" /root/.mt5; python3 - <<PYEOF
import glob, socket
for s in glob.glob("/tmp/.wine-0/server-*/socket"):
    sk = socket.socket(socket.AF_UNIX); sk.settimeout(3)
    try:
        sk.connect(s); print("unix connect OK:", s)
    except Exception as e:
        print("unix connect FAIL:", s, type(e).__name__, e)
    sk.close()
else:
    print("no wineserver socket file found under /tmp/.wine-0")
PYEOF'
  echo "--- cross-session attach attempt (WINEDEBUG=+server, 60s) ---"
  timeout -k 5 90 proot-distro login ubuntu -- bash -lc \
    'export WINEPREFIX=/root/.mt5 DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; WINEDEBUG=+server timeout 60 wine cmd /c echo ATTACH-OK 2>&1 | tail -25; echo attach-exit:${PIPESTATUS[0]}'
}

srv_diag() { # does this MT5 install know the FTMO server?
  echo "--- MT5 config dir ---"
  ls -la "$MT5DIR/config/" 2>/dev/null | head -30
  echo "--- MT5 Bases dirs ---"
  ls "$MT5DIR/Bases" 2>/dev/null; ls "$MT5DIR/bases" 2>/dev/null
  echo "--- servers.dat FTMO presence ---"
  python3 - "$MT5DIR/config/servers.dat" <<'PY'
import sys
try:
    raw = open(sys.argv[1], "rb").read()
    print("servers.dat bytes:", len(raw))
    for enc in ("utf-16-le", "latin-1"):
        txt = raw.decode(enc, "replace")
        n = txt.upper().count("FTMO")
        print(enc, "FTMO count:", n)
        if n:
            for ln in txt.splitlines():
                if "FTMO" in ln.upper():
                    print("  hit:", ln.strip()[:160])
                    break
except Exception as e:
    print("servers.dat read failed:", e)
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

probe_rpc() { # cap 240s; only meaningful when the port is open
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
  timeout -k 10 480 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (post-backfill)"
  echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
  timeout -k 10 480 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
  echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  echo "--- backtest log tail ---"
  tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
  upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
}

{
echo "===== DX10 MT5 SUPERVISOR STACK $STAMP ====="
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
ws_diag
srv_diag
mt5log_full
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

echo "===== STAGE 2: single-supervisor stack (terminal + bridge, one proot session) ====="
timeout -k 5 30 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; wineserver -k' 2>&1
pkill -9 -x wineserver; sleep 3
if ps aux | grep -E 'wineserver' | grep -v grep > /dev/null; then
  echo "wineserver still alive after pkill -x; killing by pid"
  ps aux | grep -E 'wineserver' | grep -v grep | awk '{print $2}' | while read p; do kill -9 "$p" 2>/dev/null && echo "killed wineserver pid $p"; done
fi
pkill -9 -f 'terminal6[4].exe'; pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'dx10-superviso[r]'; sleep 2
rm -rf "$ROOTFS/root/.mt5/.wineserver" 2>/dev/null
rm -rf "$ROOTFS/tmp/.wine-0" "$ROOTFS/tmp/.wine-1000" 2>/dev/null
echo "wineserver sockets cleared (both homes)"
ps aux | grep -E 'wineserver|terminal64|bridge_server' | grep -v grep || echo "wine stack clear"
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
cat > "$ROOTFS/root/dx10-supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
echo "supervisor start $(date -u +%FT%TZ)"
stat -c "supervisor dev=%d ino=%i %n" /root/.mt5
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable &
echo "terminal wine pid $!"
sleep 45
echo "--- same-session attach check ---"
WINEDEBUG=+server timeout 60 wine cmd /c echo SAME-SESSION-ATTACH-OK 2>&1 | tail -25
echo "same-session attach EXIT:${PIPESTATUS[0]}"
ls -la /tmp/.wine-0/server-*/ 2>/dev/null | head -20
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
# wait for port 18812 <=300s, fail fast on wineserver-connect error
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
        print(f"FAIL-FAST: wineserver-connect error in supervisor log at t+{time.time()-t0:.0f}s")
        sys.exit(2)
    if "bridge exited" in tail:
        print(f"FAIL-FAST: bridge exited at t+{time.time()-t0:.0f}s")
        sys.exit(3)
    print(f"wait port t+{time.time()-t0:.0f}s closed", flush=True)
    time.sleep(15)
print("port 18812 not open after 300s"); sys.exit(1)
PY
echo "port wait EXIT:$? (t+$(elapsed)s)"
echo "--- supervisor log (stage2) ---"
tail -60 "$SUPLOG" 2>/dev/null
port_owner
mt5log
shot s1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2)"

echo "===== STAGE 3: test-mt5 (initialize + login via bridge) ====="
run_test 500
bridgelog after-test
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-test)"
if [ "$DONE" = "1" ]; then
  success_path
else
  if port_open; then
    probe_rpc
    bridgelog after-probe
    upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-probe)"
  else
    echo "port 18812 closed: rpyc probe skipped (nothing to probe)"
  fi
  srv_diag
  mt5log_full
  shot s2
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3)"
fi

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 4: cross-session attach evidence + direct MT5 probe ====="
  echo "--- cross-session attach (fresh proot session, +server) ---"
  timeout -k 5 90 proot-distro login ubuntu -- bash -lc \
    'export WINEPREFIX=/root/.mt5 DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; WINEDEBUG=+server timeout 60 wine cmd /c echo CROSS-SESSION-ATTACH-OK 2>&1 | tail -25; echo cross-attach-exit:${PIPESTATUS[0]}'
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
  timeout -k 10 180 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine python -u "C:\dx10_probe.py"' 2>&1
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
echo "--- processes at end (supervisor left running) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP"
