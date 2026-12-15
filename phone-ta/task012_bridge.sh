#!/data/data/com.termux/files/usr/bin/bash
# Task 012 (2026-12-15, v113): bridge-first proof on the
# warm stack, verified-dialog GUI login as fallback.
# Task 011 evidence (agent-20261215-1417, autorun
# EXIT:124): Stage 2 opened port 18812 after ~60s
# (t+137s); Stage 3 /config authorization wait timed
# out at 420s with AUTH=0 and network_lines=0 on every
# poll (the terminal made zero Network attempts);
# Stage 4 GUI login found no dialog window (only the
# 1592x866 main window) and its fixed-coordinate clicks
# changed nothing, auth wait 300s AUTH=0 at t+1124s;
# Stage 5 test-mt5 started at t+1133s and the 1800s
# autorun cap killed it before any result or final
# upload. Screenshots show the Navigator Accounts node
# collapsed, which is why no login dialog ever opened.
# Backfill/backtest never ran. Battery 97% PLUGGED_AC
# CHARGING at S0.
# Task 012 inverts the order and budgets every stage
# against the 1800s cap (worst failure path ~1560s):
#  S0 diagnostics (<=120s): battery, processes, port,
#     bridge.log, journal Network lines, redacted ini
#     key dump, servers.dat FTMO check, screenshot.
#  S1 stack ensure (<=240s): keep the warm supervisor
#     stack if port 18812 is open and terminal64 runs;
#     else cold-restart one supervisor session (terminal
#     /portable, no /config -- it proved inert; bridge
#     login authorizes instead), port wait <=210s.
#  S2 test-mt5 FIRST (780s): bridge initialize retries
#     3x180s portable, then bridge login, then bars.
#     The terminal has been warm since 06:21 UTC, so
#     the cold-start pipe failure should not recur.
#  S3 GUI fallback only if S2 failed and elapsed
#     <1000s (<=420s): open the login dialog for real --
#     Navigator Accounts keyboard route (click, Right,
#     Down, Enter), then double-click route -- and
#     verify a dialog-sized window exists before typing
#     anything. Password is typed only into a verified
#     dialog; auth poll 180s; short test-mt5 retry if
#     authorized and budget remains.
#  Success: backfill (420s cap), then XA-AW1 backtest
#     (420s cap) only if elapsed <950s, else the log
#     states the backtest is deferred to the next task.
# Supervisor stays running; uploads after every stage;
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
  tail -30 "$SUPLOG" 2>/dev/null || echo "no supervisor log yet"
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
    time.sleep(15)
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

success_path() {
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (pre-backfill)"
  echo "===== SUCCESS: backfill FTMO history (t+$(elapsed)s) ====="
  timeout -k 10 420 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (post-backfill)"
  if [ "$(elapsed)" -lt 950 ]; then
    echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
    timeout -k 10 420 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
    echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
    echo "--- backtest log tail ---"
    tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
    upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
  else
    echo "backtest DEFERRED to next task: elapsed $(elapsed)s >= 950s budget gate (backfill done, bridge OK)"
  fi
}

cold_restart() {
  echo "--- cold restart: one supervisor session, terminal /portable (no /config) ---"
  timeout -k 5 30 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; wineserver -k' 2>&1
  pkill -9 -x wineserver; sleep 3
  pkill -9 -f 'terminal6[4].exe'; pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'dx10-superviso[r]'; sleep 2
  rm -rf "$ROOTFS/root/.mt5/.wineserver" 2>/dev/null
  rm -rf "$ROOTFS/tmp/.wine-0" "$ROOTFS/tmp/.wine-1000" 2>/dev/null
  echo "wineserver sockets cleared"
  ps aux | grep -E 'wineserver|terminal64|bridge_server' | grep -v grep || echo "wine stack clear"
  cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
  cat > "$ROOTFS/root/dx10-supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
echo "supervisor start $(date -u +%FT%TZ)"
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable &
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
while time.time() - t0 < 210:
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
print("port 18812 not open after 210s"); sys.exit(1)
PY
  echo "port wait EXIT:$? (t+$(elapsed)s)"
  tail -20 "$SUPLOG" 2>/dev/null
}

gui_login() {
  echo "===== STAGE 3: GUI login, verified dialog only (t+$(elapsed)s) ====="
  timeout -k 5 60 proot-distro login ubuntu -- bash -lc 'command -v xdotool' > /dev/null 2>&1 || {
    echo "xdotool missing: bounded apt install attempt (180s)"
    timeout -k 10 180 proot-distro login ubuntu -- bash -lc \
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
  cat > "$ROOTFS/root/dx10-gui-login12.sh" <<'GUI'
#!/bin/bash
export DISPLAY=:55
list_wins() {
  echo "--- visible windows ---"
  xdotool search --onlyvisible --name "." 2>/dev/null | while read w; do
    echo "win $w name=$(xdotool getwindowname $w 2>/dev/null) geo=$(xdotool getwindowgeometry $w 2>/dev/null | tr '\n' ' ')"
  done
}
find_dialog() {
  xdotool search --onlyvisible --name "." 2>/dev/null | while read w; do
    name=$(xdotool getwindowname $w 2>/dev/null)
    geo=$(xdotool getwindowgeometry $w 2>/dev/null | awk '
      /Position:/ {split($2,a,","); x=a[1]; y=a[2]}
      /Geometry:/ {split($2,b,"x"); gw=b[1]; gh=b[2]}
      END {print x, y, gw, gh}')
    set -- $geo
    case "$name" in
      *[Ll]ogin*|*[Aa]uthorization*) echo "$1 $2 $3 $4 $w name-match";;
      *) if [ "${3:-0}" -ge 480 ] && [ "${3:-0}" -le 620 ] && [ "${4:-0}" -ge 170 ] && [ "${4:-0}" -le 300 ]; then echo "$1 $2 $3 $4 $w geo-match"; fi;;
    esac
  done | head -1
}
MAIN=$(xdotool search --onlyvisible --name "FTMO-Server" 2>/dev/null | head -1)
echo "main window: ${MAIN:-not found}"
[ -n "$MAIN" ] && xdotool windowactivate --sync $MAIN
sleep 1
list_wins
D=$(find_dialog)
if [ -z "$D" ]; then
  echo "attempt A: Navigator keyboard route (click Accounts, Right, Down, Enter)"
  xdotool mousemove 60 376 click 1; sleep 1
  xdotool key Right; sleep 1
  xdotool key Down; sleep 1
  echo "navigator expanded/selected (screenshot taken by caller)"
  xdotool key Return; sleep 4
  list_wins
  D=$(find_dialog)
fi
if [ -z "$D" ]; then
  echo "attempt B: Navigator double-click route (expander, then account row)"
  xdotool mousemove 18 376 click 1; sleep 1
  xdotool mousemove 90 394 click 1; sleep 1
  xdotool mousemove 90 394 click 1 click 1; sleep 4
  list_wins
  D=$(find_dialog)
fi
if [ -z "$D" ]; then
  echo "DIALOG NOT VERIFIED: password NOT typed (blind typing forbidden)"
  exit 2
fi
set -- $D; DX=$1; DY=$2
echo "dialog verified at $DX,$DY size $3x$4 (win $5, $6)"
PWX=$((DX+190)); PWY=$((DY+100)); CBX=$((DX+150)); CBY=$((DY+153)); OKX=$((DX+200)); OKY=$((DY+188))
echo "click password field $PWX,$PWY"
xdotool mousemove $PWX $PWY click 1; sleep 1
xdotool key ctrl+a; xdotool key Delete; sleep 1
echo "type password from tmp file"
xdotool type --clearmodifiers --delay 40 --file /tmp/dx10-pw.txt; sleep 1
echo "click save-password checkbox $CBX,$CBY"
xdotool mousemove $CBX $CBY click 1; sleep 1
echo "click OK $OKX,$OKY"
xdotool mousemove $OKX $OKY click 1; sleep 2
echo "gui login clicks done (dialog was verified)"
GUI
  timeout -k 10 240 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-gui-login12.sh' 2>&1
  GUI_EXIT=$?
  echo "gui EXIT:$GUI_EXIT (t+$(elapsed)s)"
  rm -f "$ROOTFS/tmp/dx10-pw.txt" && echo "password tmp file deleted"
  shot s3
  if [ "$GUI_EXIT" = "0" ]; then
    wait_auth 180
    shot s4
  else
    echo "gui dialog not verified: auth poll skipped, screenshots carry the evidence"
  fi
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-gui)"
}

{
echo "===== DX10 MT5 BRIDGE-FIRST STACK $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes (S0) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
if port_open; then echo "port 18812 OPEN at S0"; else echo "port 18812 CLOSED at S0"; fi
bridgelog S0
mt5log_full
echo "--- ini diagnostics (keys only, password values redacted to length) ---"
python3 - "$MT5DIR" <<'PY'
import os, sys
mt5dir = sys.argv[1]
for name in ("common.ini", "terminal.ini", "settings.ini"):
    p = os.path.join(mt5dir, "Config", name)
    print(f"--- {name} ---")
    try:
        raw = open(p, "rb").read()
        txt = raw.decode("utf-16-le", "replace") if b"\x00" in raw[:200] else raw.decode("utf-8", "replace")
    except Exception as e:
        print("read failed:", e); continue
    shown = 0
    for ln in txt.splitlines():
        ln = ln.strip()
        if not ln: continue
        if "=" in ln:
            k, v = ln.split("=", 1)
            if any(s in k.lower() for s in ("pass", "pwd")):
                print(f"{k}=<redacted len={len(v.strip())}>")
            elif any(s in k.lower() for s in ("login", "server", "account", "proxy", "keepprivate")):
                print(f"{k}={v.strip()[:80]}")
                shown += 1
        elif ln.startswith("["):
            print(ln)
    if shown == 0:
        print("(no login/server keys shown)")
for name in ("servers.dat", "accounts.dat"):
    p = os.path.join(mt5dir, "Config", name)
    try:
        st = os.stat(p)
        print(f"{name}: {st.st_size} bytes")
        if name == "servers.dat":
            data = open(p, "rb").read()
            hits = [s for s in (b"FTMO-Server", b"FTMO", b"MetaQuotes-Demo") if s in data]
            print("servers.dat contains:", [h.decode() for h in hits] or "(none of FTMO-Server/FTMO/MetaQuotes-Demo)")
    except Exception as e:
        print(f"{name}: MISSING ({e})")
PY
shot s0
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (S0)"

echo "===== STAGE 1: stack ensure ====="
if ps aux | grep -E 'Xvfb :55' | grep -v grep > /dev/null; then
  echo "Xvfb already running"
else
  rm -f "$ROOTFS/tmp/.X55-lock" "$ROOTFS/tmp/.X11-unix/X55"
  nohup proot-distro login ubuntu -- bash -lc 'Xvfb :55 -screen 0 1600x900x24' > "$HOME/mt5-xvfb-$STAMP.log" 2>&1 &
  echo "Xvfb session pid: $!"
  timeout -k 5 120 proot-distro login ubuntu -- bash -lc \
    'for i in $(seq 1 24); do python3 -c "import socket; s=socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect(\"/tmp/.X11-unix/X55\")" 2>/dev/null && { echo "X55 socket ready"; exit 0; }; sleep 5; done; echo "X55 socket NOT ready after 120s"'
fi
if port_open && ps aux | grep -E 'terminal64' | grep -v grep > /dev/null; then
  echo "warm stack kept: port 18812 open and terminal64 running (Task 011 supervisor survived)"
else
  cold_restart
fi
shot s1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1)"

echo "===== STAGE 2: test-mt5 first (bridge initialize + login) ====="
run_test 780
bridgelog after-test
mt5log_full
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2-test)"

if [ "$DONE" = "1" ]; then
  success_path
elif [ "$(elapsed)" -lt 1000 ]; then
  gui_login
  if [ "$AUTH" = "1" ] && [ "$(elapsed)" -lt 1250 ]; then
    echo "===== STAGE 3b: test-mt5 retry after GUI authorization ====="
    run_test 300
    bridgelog after-retest
    upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3b-retest)"
    if [ "$DONE" = "1" ]; then
      success_path
    fi
  fi
else
  echo "GUI fallback skipped: elapsed $(elapsed)s >= 1000s budget gate"
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE AUTH=$AUTH (t+$(elapsed)s)"
if port_open; then echo "port 18812 OPEN at end"; else echo "port 18812 CLOSED at end"; fi
mt5log_full
bridgelog final
shot final
echo "--- processes at end (supervisor left running) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP"
