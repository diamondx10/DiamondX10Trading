#!/data/data/com.termux/files/usr/bin/bash
# Task 013 (2026-12-15, v114): FTMO server scan first,
# then GUI login, then bridge test on a logged-in
# terminal.
# Task 012 evidence (agent-20261215-1518, autorun
# EXIT:0, DONE=0 AUTH=0 t+1064s): port 18812 opened
# after ~60s (t+73s); Stage 2 test-mt5 FAILED --
# bridge initialize attempt 1/3 started 07:19:24Z
# but the terminal only started 07:21:24Z, so it
# died -10003 (pipe 60s) before the terminal
# existed; attempts 2/3 (357s) and 3/3 (575s) died
# -10005 IPC timeout while the modal Login dialog
# was open. Stage 3 GUI login VERIFIED the dialog
# (win 12582942 "Login" 542,333 525x214), typed the
# len-15 password, clicked OK 742,521; screenshot
# s3 shows the filled dialog (Login 510370736,
# Server FTMO-Server, Save password checked), the
# final screenshot shows the dialog closed -- yet
# the 180s auth wait saw network_lines=0 and
# seg_chars=315 constant: the terminal made ZERO
# Network attempts. S0 forensics: servers.dat
# (37652B) contains none of FTMO-Server/FTMO/
# MetaQuotes-Demo (ASCII search), terminal.ini
# LastScanServer is empty, journal Network lines
# none. Battery 100% PLUGGED_AC FULL.
# Diagnosis: two stacked blockers. (A) FTMO-Server
# is unknown to the terminal's server database, so
# OK closes the dialog without any connection
# attempt. (B) The modal Login dialog blocks the
# bridge IPC pipe, so initialize() cannot succeed
# while it is open. Task 013 therefore: S0 network
# + servers.dat forensics (ASCII and UTF-16LE --
# Task 012 searched ASCII only), S1 warm-stack
# ensure (cold restart only if dead, with the
# supervisor now waiting for the terminal MCP
# journal line before starting the bridge), S2
# Open-an-Account wizard scan for FTMO to populate
# servers.dat (verified windows, screenshot after
# every step), S3 GUI login into a verified dialog
# (OK click corrected to dialog+235,+208 from the
# s3 evidence; pre-OK screenshot; auth wait 240s),
# S4 test-mt5 once authorized (or once more via
# the bridge if the scan populated servers.dat and
# the dialog is closed). On "MT5 bridge OK":
# backfill, then XA-AW1 backtest if elapsed <1050s.
# Supervisor stays running; uploads after every
# stage; timeout -k everywhere.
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
SCAN_FTMO=0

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

servers_check() { # label -- sets SCAN_FTMO=1 if any FTMO string found
  echo "--- servers.dat check ($1) ---"
  OUT=$(python3 - "$MT5DIR" <<'PY'
import os, sys
mt5dir = sys.argv[1]
names = ["FTMO-Server", "FTMO-Demo", "FTMO", "MetaQuotes-Demo"]
found = []
for root, _dirs, files in os.walk(mt5dir):
    for fn in files:
        if fn.lower() == "servers.dat":
            found.append(os.path.join(root, fn))
if not found:
    print("servers.dat: NOT FOUND anywhere under MT5 dir")
for p in found:
    try:
        data = open(p, "rb").read()
    except Exception as e:
        print(p, "read failed:", e); continue
    hits = []
    for n in names:
        if n.encode() in data:
            hits.append(n + " (ascii)")
        if n.encode("utf-16-le") in data:
            hits.append(n + " (utf16)")
    print(f"{p}: {len(data)} bytes, hits: {hits or '(none)'}")
PY
)
  echo "$OUT"
  case "$OUT" in
    *FTMO*) SCAN_FTMO=1; echo "SCAN_FTMO=1 ($1)";;
    *) SCAN_FTMO=0; echo "SCAN_FTMO=0 ($1)";;
  esac
}

net_forensics() {
  echo "--- network forensics (termux side) ---"
  python3 - <<'PY'
import socket, ssl
for host in ("www.mql5.com", "www.metaquotes.net"):
    try:
        ip = socket.gethostbyname(host)
        print(f"dns {host} -> {ip}")
    except Exception as e:
        print(f"dns {host} FAILED: {e}")
        continue
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=10) as s:
            with ctx.wrap_socket(s, server_hostname=host) as ss:
                ss.sendall(f"HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                print(f"https {host}: {ss.recv(120).splitlines()[0].decode('utf-8','replace')}")
    except Exception as e:
        print(f"https {host} FAILED: {e}")
PY
  echo "--- network forensics (proot side) ---"
  timeout -k 5 90 proot-distro login ubuntu -- bash -lc \
    'cat /etc/resolv.conf 2>/dev/null; getent hosts www.mql5.com; getent hosts www.metaquotes.net; curl -sI --max-time 15 https://www.mql5.com | head -3; curl -sI --max-time 15 https://www.metaquotes.net | head -3' 2>&1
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
  if [ "$(elapsed)" -lt 1050 ]; then
    echo "===== SUCCESS: backtest XA-AW1 (t+$(elapsed)s) ====="
    timeout -k 10 420 bash phone-ta/backtest-aw1.sh 2>&1 | tail -20
    echo "backtest EXIT:${PIPESTATUS[0]} (t+$(elapsed)s)"
    echo "--- backtest log tail ---"
    tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
    upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
  else
    echo "backtest DEFERRED to next task: elapsed $(elapsed)s >= 1050s budget gate (backfill done, bridge OK)"
  fi
}

cold_restart() {
  echo "--- cold restart: terminal first, bridge after MCP journal line ---"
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
MT5LOGS="/root/.mt5/drive_c/Program Files/MetaTrader 5/logs"
echo "supervisor start $(date -u +%FT%TZ)"
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable &
echo "terminal wine pid $!"
echo "--- waiting for terminal MCP journal line (<=240s) ---"
MCP_OK=0
for i in $(seq 1 48); do
  L=$(ls -t "$MT5LOGS" 2>/dev/null | head -1)
  if [ -n "$L" ] && python3 -c "
import sys
txt = open(sys.argv[1], 'rb').read().decode('utf-16-le', 'replace')
seg = txt[txt.rfind('MetaTrader 5 x64 build'):]
sys.exit(0 if 'MCP' in seg else 1)
" "$MT5LOGS/$L" 2>/dev/null; then
    echo "MCP journal line seen after $((i*5))s (log $L)"; MCP_OK=1; break
  fi
  sleep 5
done
[ "$MCP_OK" = "1" ] || echo "MCP journal line NOT seen in 240s; starting bridge anyway"
sleep 15
echo "--- same-session attach check ---"
WINEDEBUG=+server timeout 60 wine cmd /c echo SAME-SESSION-ATTACH-OK 2>&1 | tail -10
echo "same-session attach EXIT:${PIPESTATUS[0]}"
echo "--- bridge start (same session, terminal warm) ---"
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
while time.time() - t0 < 420:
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
print("port 18812 not open after 420s"); sys.exit(1)
PY
  echo "port wait EXIT:$? (t+$(elapsed)s)"
  tail -20 "$SUPLOG" 2>/dev/null
}

ensure_xdotool() {
  timeout -k 5 60 proot-distro login ubuntu -- bash -lc 'command -v xdotool' > /dev/null 2>&1 || {
    echo "xdotool missing: bounded apt install attempt (180s)"
    timeout -k 10 180 proot-distro login ubuntu -- bash -lc \
      'apt-get update -qq && apt-get install -y -qq xdotool' 2>&1 | tail -5
  }
}

wizard_scan() {
  echo "===== STAGE 2: Open-an-Account wizard scan for FTMO (t+$(elapsed)s) ====="
  ensure_xdotool
  cat > "$ROOTFS/root/dx10-wizard13.sh" <<'WIZ'
#!/bin/bash
export DISPLAY=:55
list_wins() {
  echo "--- visible windows ---"
  xdotool search --onlyvisible --name "." 2>/dev/null | while read w; do
    echo "win $w name=$(xdotool getwindowname $w 2>/dev/null) geo=$(xdotool getwindowgeometry $w 2>/dev/null | tr '\n' ' ')"
  done
}
win_by_name() { # pattern -> first matching window id or empty
  xdotool search --onlyvisible --name "$1" 2>/dev/null | head -1
}
STEP="$1"
case "$STEP" in
  w1)
    MAIN=$(win_by_name "MetaTrader 5")
    [ -z "$MAIN" ] && MAIN=$(win_by_name "FTMO-Server")
    echo "main window: ${MAIN:-not found}"
    [ -n "$MAIN" ] && xdotool windowactivate --sync $MAIN
    sleep 1
    list_wins
    echo "right-click Navigator Accounts (60,376)"
    xdotool mousemove 60 376 click 3; sleep 2
    list_wins
    echo "W1-DONE (context menu should be open)"
    ;;
  w2)
    echo "click first context-menu item (110,388)"
    xdotool mousemove 110 388 click 1; sleep 4
    list_wins
    W=$(win_by_name "Open an Account")
    [ -z "$W" ] && W=$(win_by_name "account")
    if [ -n "$W" ]; then echo "WIZARD-OPEN win=$W"; else echo "WIZARD-NOT-FOUND"; fi
    ;;
  w3)
    W=$(win_by_name "Open an Account")
    [ -z "$W" ] && W=$(win_by_name "account")
    if [ -z "$W" ]; then echo "WIZARD-NOT-FOUND at w3"; exit 2; fi
    xdotool windowactivate --sync $W; sleep 1
    echo "type FTMO into wizard search, wait 25s for scan"
    xdotool type --clearmodifiers --delay 60 "FTMO"; sleep 25
    list_wins
    echo "W3-DONE (company results should be listed)"
    ;;
  w4)
    W=$(win_by_name "Open an Account")
    [ -z "$W" ] && W=$(win_by_name "account")
    if [ -z "$W" ]; then echo "WIZARD-NOT-FOUND at w4"; exit 2; fi
    xdotool windowactivate --sync $W; sleep 1
    echo "select first company (Down, Return)"
    xdotool key Down; sleep 1
    xdotool key Return; sleep 4
    list_wins
    echo "W4-DONE (server list should be shown)"
    ;;
  w5)
    W=$(win_by_name "Open an Account")
    [ -z "$W" ] && W=$(win_by_name "account")
    if [ -z "$W" ]; then echo "WIZARD-NOT-FOUND at w5"; exit 2; fi
    xdotool windowactivate --sync $W; sleep 1
    echo "advance past server selection (Return), then Escape to leave wizard"
    xdotool key Return; sleep 4
    list_wins
    xdotool key Escape; sleep 2
    list_wins
    echo "W5-DONE"
    ;;
  close)
    echo "closing wizard if present (Escape, then Cancel area click)"
    xdotool key Escape; sleep 1
    W=$(win_by_name "Open an Account")
    [ -z "$W" ] && W=$(win_by_name "account")
    if [ -n "$W" ]; then
      geo=$(xdotool getwindowgeometry $W | awk '/Position:/ {split($2,a,","); x=a[1]; y=a[2]} /Geometry:/ {split($2,b,"x"); gw=b[1]; gh=b[2]} END {print x, y, gw, gh}')
      set -- $geo
      echo "wizard at $1,$2 size $3x$4; click Cancel ($(( $1 + $3 - 60 )),$(( $2 + $4 - 25 )))"
      xdotool mousemove $(( $1 + $3 - 60 )) $(( $2 + $4 - 25 )) click 1; sleep 2
    fi
    list_wins
    echo "CLOSE-DONE"
    ;;
esac
WIZ
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-wizard13.sh w1' 2>&1
  shot w1
  W2OUT=$(timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-wizard13.sh w2' 2>&1)
  echo "$W2OUT"
  shot w2
  case "$W2OUT" in
    *WIZARD-OPEN*)
      timeout -k 10 180 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-wizard13.sh w3' 2>&1
      shot w3
      servers_check after-w3-search
      if [ "$(elapsed)" -lt 800 ]; then
        timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-wizard13.sh w4' 2>&1
        shot w4
        servers_check after-w4-company
      else
        echo "w4 skipped: elapsed $(elapsed)s >= 800s wizard gate"
      fi
      if [ "$(elapsed)" -lt 950 ]; then
        timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-wizard13.sh w5' 2>&1
        shot w5
      else
        echo "w5 skipped: elapsed $(elapsed)s >= 950s wizard gate"
      fi
      ;;
    *)
      echo "wizard did not open: w3-w5 skipped, screenshots w1/w2 carry the evidence"
      ;;
  esac
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-wizard13.sh close' 2>&1
  shot w6
  servers_check after-wizard
  mt5log_full
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2-wizard)"
}

gui_login() {
  echo "===== STAGE 3: GUI login, verified dialog only (t+$(elapsed)s) ====="
  ensure_xdotool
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
  cat > "$ROOTFS/root/dx10-gui-login13.sh" <<'GUI'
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
MAIN=$(xdotool search --onlyvisible --name "MetaTrader 5" 2>/dev/null | head -1)
[ -z "$MAIN" ] && MAIN=$(xdotool search --onlyvisible --name "FTMO-Server" 2>/dev/null | head -1)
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
  echo "attempt C: File menu, Login to Trade Account (keyboard Down x6, Return)"
  xdotool mousemove 13 42 click 1; sleep 1
  xdotool key Down Down Down Down Down Down; sleep 1
  xdotool key Return; sleep 4
  list_wins
  D=$(find_dialog)
fi
if [ -z "$D" ]; then
  echo "DIALOG NOT VERIFIED: password NOT typed (blind typing forbidden)"
  exit 2
fi
set -- $D; DX=$1; DY=$2
echo "dialog verified at $DX,$DY size $3x$4 (win $5, $6)"
PWX=$((DX+190)); PWY=$((DY+100)); CBX=$((DX+150)); CBY=$((DY+153)); OKX=$((DX+235)); OKY=$((DY+208))
echo "click password field $PWX,$PWY"
xdotool mousemove $PWX $PWY click 1; sleep 1
xdotool key ctrl+a; xdotool key Delete; sleep 1
echo "type password from tmp file"
xdotool type --clearmodifiers --delay 40 --file /tmp/dx10-pw.txt; sleep 1
echo "click save-password checkbox $CBX,$CBY"
xdotool mousemove $CBX $CBY click 1; sleep 1
echo "pre-OK screenshot"
import -window root /tmp/mt5screen-preok.png; echo "preok import-exit:$?"; ls -la /tmp/mt5screen-preok.png
echo "click OK $OKX,$OKY (corrected center from Task 012 s3 evidence)"
xdotool mousemove $OKX $OKY click 1; sleep 3
list_wins
echo "gui login clicks done (dialog was verified)"
GUI
  timeout -k 10 240 proot-distro login ubuntu -- bash -lc 'bash /root/dx10-gui-login13.sh' 2>&1
  GUI_EXIT=$?
  echo "gui EXIT:$GUI_EXIT (t+$(elapsed)s)"
  rm -f "$ROOTFS/tmp/dx10-pw.txt" && echo "password tmp file deleted"
  if [ -f "$ROOTFS/tmp/mt5screen-preok.png" ]; then
    cp "$ROOTFS/tmp/mt5screen-preok.png" "$HOME/mt5screen-$STAMP-preok.png" \
      && upload "$HOME/mt5screen-$STAMP-preok.png" "debug-logs/mt5screen-$STAMP-preok.png" "mt5 screen preok $STAMP"
  else
    echo "preok screenshot missing"
  fi
  shot s3
  if [ "$GUI_EXIT" = "0" ]; then
    wait_auth 240
    shot s4
  else
    echo "gui dialog not verified: auth poll skipped, screenshots carry the evidence"
  fi
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-gui)"
}

{
echo "===== DX10 MT5 SERVER-SCAN STACK $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes (S0) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
if port_open; then echo "port 18812 OPEN at S0"; else echo "port 18812 CLOSED at S0"; fi
bridgelog S0
mt5log_full
servers_check S0
echo "--- dx10-start.ini (password redacted to length) ---"
python3 - "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" <<'PY'
import sys
try:
    raw = open(sys.argv[1], "rb").read()
    txt = raw.decode("utf-16-le", "replace") if b"\x00" in raw[:200] else raw.decode("utf-8", "replace")
    for ln in txt.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        if "=" in ln:
            k, v = ln.split("=", 1)
            if any(s in k.lower() for s in ("pass", "pwd")):
                print(f"{k}=<redacted len={len(v.strip())}>")
            else:
                print(f"{k}={v.strip()[:80]}")
        else:
            print(ln)
except Exception as e:
    print("dx10-start.ini read failed:", e)
PY
net_forensics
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
  echo "warm stack kept: port 18812 open and terminal64 running (Task 012 supervisor survived)"
else
  cold_restart
fi
shot s1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1)"

wizard_scan

if [ "$AUTH" = "1" ]; then
  echo "already authorized (wizard login path); skipping GUI login"
elif [ "$(elapsed)" -lt 1150 ]; then
  gui_login
else
  echo "GUI login skipped: elapsed $(elapsed)s >= 1150s budget gate"
fi

if [ "$AUTH" = "1" ] && [ "$(elapsed)" -lt 1400 ]; then
  echo "===== STAGE 4: test-mt5 on authorized terminal ====="
  run_test 300
  bridgelog after-test
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage4-test)"
  if [ "$DONE" = "1" ]; then
    success_path
  fi
elif [ "$AUTH" = "0" ] && [ "$SCAN_FTMO" = "1" ] && [ "$(elapsed)" -lt 1250 ]; then
  echo "===== STAGE 4b: bridge test-mt5 retry (scan populated servers.dat, dialog closed) ====="
  run_test 240
  bridgelog after-test
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage4b-test)"
  if [ "$DONE" = "1" ]; then
    success_path
  fi
else
  echo "test-mt5 skipped: AUTH=$AUTH SCAN_FTMO=$SCAN_FTMO elapsed=$(elapsed)s"
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE AUTH=$AUTH SCAN_FTMO=$SCAN_FTMO (t+$(elapsed)s)"
if port_open; then echo "port 18812 OPEN at end"; else echo "port 18812 CLOSED at end"; fi
mt5log_full
servers_check final
bridgelog final
shot final
echo "--- processes at end (supervisor left running) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP"
