#!/data/data/com.termux/files/usr/bin/bash
# Task 016 (2026-12-15, v117): log in now that the
# wizard scan REGISTERED the FTMO servers. Three
# routes in order: (1) cold /config restart (server
# known now, /config should really attempt Network),
# (2) wizard "Connect with an existing trade
# account" with grounded coords, (3) GUI login with
# corrected menu/account coords. On "MT5 bridge OK":
# backfill + XA-AW1 backtest (budget-gated).
# Task 015 evidence (agent-20261215-1700, autorun
# EXIT:0, DONE=0 AUTH=0 SCAN_FTMO=0 t+185s): port
# 18812 OPEN at S0 and end, warm stack kept
# (wineserver 24742 / bridge 24905 / terminal
# 25007), battery 100% PLUGGED_AC FULL. Wizard
# Find WORKED: w2/w3 show "FTMO Global Markets
# Ltd" selected; journal 09:02:23-24 UTC Broker
# lines for FTMO-Server/2/3/5/Demo ("no
# demo/preliminary groups"); servers.dat grew
# 37652 -> 55780 (after-search) -> 58944
# (after-next) bytes, but the string search still
# reported hits (none) -- SCAN_FTMO detector is a
# false negative (servers.dat content is not
# plain ascii/utf16). w4 = account-type page:
# "Open a real account" radio selected, Connect
# radio NOT selected, Login/Password empty,
# Server dropdown FTMO-Server3. Wizard window
# geometry from tree dump: 696x518+456+208.
# GUI attempts failed on coords: A double-click
# (90,366) hit the FTMO-Server row (account row
# 510370736 is at (112,384)); B click (150,380)
# hit the menu separator (Login to Trade Account
# is at (176,394), g2 menu still open); C File
# Down x3 opened Profiles (File > Login to Trade
# Account is at (122,412)). Final screenshot
# journal: Network '510370736': connection to
# FTMO-Server lost 09:03:29.558 -- terminal now
# attempts FTMO-Server. bridge.log portable
# initialize -10005 cycles continue (latest
# attempt 1/3 start 09:00:45Z).
# Grounded coords (1600x900, visual grounding on
# Task 015 screenshots): wizard origin (456,208);
# Connect radio (502,537) = origin+(46,329);
# Login field (650,564) = +(194,356); Password
# (650,592) = +(194,384); Server field (709,620)
# = +(253,412); Server arrow (824,620) =
# +(368,412); Next (1002,703) = +(546,495).
# Accounts menu: Open (176,363), Login (176,394).
# File menu: Open (122,344), Login (122,412).
# Account row (112,384), server row (104,366).
# Task 016 fixes: servers_check also trusts
# journal Broker FTMO lines + servers.dat size
# growth; wizard steps compute coords from the
# live 696x518 window origin; GUI account open
# via keyboard tree navigation (Right/Down/Right/
# Down/Return) instead of expander clicks.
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
COLD_DONE=0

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
    if len(data) > 40000:
        print("servers.dat size grew past 40000: FTMO scan registered (size-growth signal)")
import glob
jhit = 0
for lf in glob.glob(mt5dir + "/logs/*.log"):
    try:
        t = open(lf, "rb").read().decode("utf-16-le", "replace")
    except Exception:
        continue
    jhit += t.count("FTMO-Server")
print("journal FTMO-Server mentions:", jhit)
if jhit > 0:
    print("journal Broker FTMO lines present: server scan registered")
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
  if [ "$(elapsed)" -ge 1250 ]; then
    echo "backfill DEFERRED to next task: elapsed $(elapsed)s >= 1250s budget gate (bridge OK proven, stack left authorized)"
    return
  fi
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
  echo "--- cold restart: terminal /config login first, bridge (init-lock build) after MCP journal line ---"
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
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable /config:C:\dx10-start.ini &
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
  rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
}

ensure_xdotool() {
  timeout -k 5 60 proot-distro login ubuntu -- bash -lc 'command -v xdotool' > /dev/null 2>&1 || {
    echo "xdotool missing: bounded apt install attempt (180s)"
    timeout -k 10 180 proot-distro login ubuntu -- bash -lc \
      'apt-get update -qq && apt-get install -y -qq xdotool' 2>&1 | tail -5
  }
}

gui16() { # subcommand -- runs one xdotool step inside proot
  timeout -k 10 240 proot-distro login ubuntu -- bash -lc "bash /root/dx10-gui16.sh $1" 2>&1
}

write_gui16() {
  cat > "$ROOTFS/root/dx10-gui16.sh" <<'GUI16'
#!/bin/bash
export DISPLAY=:55
list_wins() {
  echo "--- visible windows ---"
  xdotool search --onlyvisible --name "." 2>/dev/null | while read w; do
    echo "win $w name=$(xdotool getwindowname $w 2>/dev/null) geo=$(xdotool getwindowgeometry $w 2>/dev/null | tr '\n' ' ')"
  done
  AW=$(xdotool getactivewindow 2>/dev/null)
  echo "active window: $AW name=$(xdotool getwindowname $AW 2>/dev/null) geo=$(xdotool getwindowgeometry $AW 2>/dev/null | tr '\n' ' ')"
}
main_win() {
  W=$(xdotool search --onlyvisible --name "FTMO-Server" 2>/dev/null | head -1)
  [ -z "$W" ] && W=$(xdotool search --onlyvisible --name "MetaTrader 5" 2>/dev/null | head -1)
  echo "$W"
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
STEP="$1"
case "$STEP" in
  close-ai)
    list_wins
    MAIN=$(main_win); TITLE=$(xdotool getwindowname $MAIN 2>/dev/null)
    echo "main title before: $TITLE"
    case "$TITLE" in
      *"AI Assistant"*)
        echo "click AI Assistant close X (1552,207)"
        xdotool mousemove 1552 207 click 1; sleep 2
        list_wins
        TITLE=$(xdotool getwindowname $MAIN 2>/dev/null)
        echo "main title after X click: $TITLE"
        case "$TITLE" in
          *"AI Assistant"*)
            echo "still open: click AI title bar (700,207) then Ctrl+F4"
            xdotool mousemove 700 207 click 1; sleep 1
            xdotool key ctrl+F4; sleep 2
            list_wins
            TITLE=$(xdotool getwindowname $MAIN 2>/dev/null)
            echo "main title after Ctrl+F4: $TITLE"
            ;;
        esac
        ;;
      *) echo "no AI Assistant in main title; nothing to close";;
    esac
    case "$TITLE" in
      *"AI Assistant"*) echo "AI-STILL-OPEN";;
      *) echo "AI-CLOSED";;
    esac
    ;;
  menu-accounts)
    MAIN=$(main_win)
    [ -n "$MAIN" ] && xdotool windowactivate --sync $MAIN 2>/dev/null
    sleep 1
    echo "right-click Navigator Accounts (58,348)"
    xdotool mousemove 58 348 click 3; sleep 2
    list_wins
    echo "MENU-OPEN (Accounts context menu should be open)"
    ;;
  menu-first)
    echo "click first Accounts-menu item (150,360) = Open an Account"
    xdotool mousemove 150 360 click 1; sleep 4
    list_wins
    echo "menu-first clicked (wizard presence is judged from screenshot m2 + tree dump; name search is blind to the wizard)"
    MAIN=$(main_win); TITLE=$(xdotool getwindowname $MAIN 2>/dev/null)
    case "$TITLE" in *"AI Assistant"*) echo "AI-APPEARED";; esac
    ;;
  menu-second)
    MAIN=$(main_win)
    [ -n "$MAIN" ] && xdotool windowactivate --sync $MAIN 2>/dev/null
    sleep 1
    echo "right-click Accounts (58,348), click Login to Trade Account (176,394) grounded from g2"
    xdotool mousemove 58 348 click 3; sleep 2
    xdotool mousemove 176 394 click 1; sleep 4
    list_wins
    ;;
  file-login)
    MAIN=$(main_win)
    [ -n "$MAIN" ] && xdotool windowactivate --sync $MAIN 2>/dev/null
    sleep 1
    echo "File menu (24,41), click Login to Trade Account (122,412) grounded from final screenshot"
    xdotool mousemove 24 41 click 1; sleep 2
    xdotool mousemove 122 412 click 1; sleep 4
    list_wins
    ;;
  tree-dump)
    echo "--- xdotool search --all visible (head 40) ---"
    xdotool search --all --onlyvisible --name "." 2>/dev/null | head -40 | while read w; do
      echo "win $w name=$(xdotool getwindowname $w 2>/dev/null) geo=$(xdotool getwindowgeometry $w 2>/dev/null | tr '\n' ' ')"
    done
    AW=$(xdotool getactivewindow 2>/dev/null)
    echo "active window: $AW name=$(xdotool getwindowname $AW 2>/dev/null) geo=$(xdotool getwindowgeometry $AW 2>/dev/null | tr '\n' ' ')"
    echo "--- xwininfo tree (head 80) ---"
    xwininfo -root -tree 2>/dev/null | head -80
    ;;
  wiz-reset)
    echo "Escape x2 (close any open wizard/dialog for a deterministic start)"
    xdotool key Escape; sleep 1
    xdotool key Escape; sleep 2
    list_wins
    ;;
  wiz-field)
    echo "click wizard search field (733,297), clear, type FTMO"
    xdotool mousemove 733 297 click 1; sleep 1
    xdotool key ctrl+a; sleep 1
    xdotool type --clearmodifiers --delay 80 "FTMO"; sleep 2
    list_wins
    ;;
  wiz-find)
    echo "click Find your company (1067,298), wait 25s for the company scan"
    xdotool mousemove 1067 298 click 1; sleep 25
    list_wins
    ;;
  wiz-row)
    echo "click first result row (805,337)"
    xdotool mousemove 805 337 click 1; sleep 3
    list_wins
    ;;
  wiz-next)
    echo "click Next (1002,702), wait 8s"
    xdotool mousemove 1002 702 click 1; sleep 8
    list_wins
    ;;
  wiz-escape)
    echo "Escape x2 to close the wizard"
    xdotool key Escape; sleep 1
    xdotool key Escape; sleep 2
    list_wins
    ;;
  acct-select)
    MAIN=$(main_win)
    [ -n "$MAIN" ] && xdotool windowactivate --sync $MAIN 2>/dev/null
    sleep 1
    echo "click Accounts row (58,348), keyboard Right Down Right Down to account 510370736"
    xdotool mousemove 58 348 click 1; sleep 1
    xdotool key Right; sleep 1
    xdotool key Down; sleep 1
    xdotool key Right; sleep 1
    xdotool key Down; sleep 2
    list_wins
    ;;
  acct-open)
    echo "Return on selected account row (opens login dialog)"
    xdotool key Return; sleep 4
    list_wins
    ;;
  wiz-radio)
    G=$(xwininfo -root -tree 2>/dev/null | grep -oE '696x518\+[0-9]+\+[0-9]+' | head -1)
    OX=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\1/'); OY=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\2/')
    [ -z "$OX" ] && { OX=456; OY=208; }
    echo "wizard origin $OX,$OY (tree: $G); click Connect radio $((OX+46)),$((OY+329))"
    xdotool mousemove $((OX+46)) $((OY+329)) click 1; sleep 2
    list_wins
    ;;
  wiz-creds)
    G=$(xwininfo -root -tree 2>/dev/null | grep -oE '696x518\+[0-9]+\+[0-9]+' | head -1)
    OX=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\1/'); OY=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\2/')
    [ -z "$OX" ] && { OX=456; OY=208; }
    echo "wizard origin $OX,$OY; click Login field $((OX+194)),$((OY+356)), type login"
    xdotool mousemove $((OX+194)) $((OY+356)) click 1; sleep 1
    xdotool key ctrl+a; sleep 1
    xdotool type --clearmodifiers --delay 60 --file /tmp/dx10-login.txt; sleep 1
    echo "click Password field $((OX+194)),$((OY+384)), type password"
    xdotool mousemove $((OX+194)) $((OY+384)) click 1; sleep 1
    xdotool key ctrl+a; xdotool key Delete; sleep 1
    xdotool type --clearmodifiers --delay 40 --file /tmp/dx10-pw.txt; sleep 1
    list_wins
    ;;
  wiz-server-open)
    G=$(xwininfo -root -tree 2>/dev/null | grep -oE '696x518\+[0-9]+\+[0-9]+' | head -1)
    OX=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\1/'); OY=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\2/')
    [ -z "$OX" ] && { OX=456; OY=208; }
    echo "wizard origin $OX,$OY; click Server dropdown arrow $((OX+368)),$((OY+412)) for dropdown screenshot"
    xdotool mousemove $((OX+368)) $((OY+412)) click 1; sleep 3
    list_wins
    ;;
  wiz-server-type)
    G=$(xwininfo -root -tree 2>/dev/null | grep -oE '696x518\+[0-9]+\+[0-9]+' | head -1)
    OX=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\1/'); OY=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\2/')
    [ -z "$OX" ] && { OX=456; OY=208; }
    echo "Escape closes dropdown; click Server field $((OX+253)),$((OY+412)), type FTMO-Server, Tab"
    xdotool key Escape; sleep 1
    xdotool mousemove $((OX+253)) $((OY+412)) click 1; sleep 1
    xdotool key ctrl+a; sleep 1
    xdotool type --clearmodifiers --delay 60 "FTMO-Server"; sleep 1
    xdotool key Tab; sleep 2
    list_wins
    ;;
  wiz-next2)
    G=$(xwininfo -root -tree 2>/dev/null | grep -oE '696x518\+[0-9]+\+[0-9]+' | head -1)
    OX=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\1/'); OY=$(echo "$G" | sed -E 's/696x518\+([0-9]+)\+([0-9]+)/\2/')
    [ -z "$OX" ] && { OX=456; OY=208; }
    echo "wizard origin $OX,$OY; click Next $((OX+546)),$((OY+495)), wait 10s"
    xdotool mousemove $((OX+546)) $((OY+495)) click 1; sleep 10
    list_wins
    ;;
  login-type)
    D=$(find_dialog)
    if [ -z "$D" ]; then
      echo "DIALOG NOT VERIFIED: password NOT typed (blind typing forbidden)"
      exit 3
    fi
    set -- $D; DX=$1; DY=$2
    echo "dialog verified at $DX,$DY size $3x$4 (win $5, $6)"
    PWX=$((DX+195)); PWY=$((DY+105)); CBX=$((DX+139)); CBY=$((DY+158)); OKX=$((DX+214)); OKY=$((DY+196))
    echo "click password field $PWX,$PWY"
    xdotool mousemove $PWX $PWY click 1; sleep 1
    xdotool key ctrl+a; xdotool key Delete; sleep 1
    echo "type password from tmp file"
    xdotool type --clearmodifiers --delay 40 --file /tmp/dx10-pw.txt; sleep 1
    echo "click save-password checkbox $CBX,$CBY"
    xdotool mousemove $CBX $CBY click 1; sleep 1
    echo "pre-OK screenshot"
    import -window root /tmp/mt5screen-preok.png; echo "preok import-exit:$?"; ls -la /tmp/mt5screen-preok.png
    echo "click OK $OKX,$OKY (grounded center from Task 012 s3)"
    xdotool mousemove $OKX $OKY click 1; sleep 3
    list_wins
    echo "gui login clicks done (dialog was verified)"
    ;;
esac
GUI16
}

close_ai() {
  echo "===== STAGE 2: close AI Assistant window (t+$(elapsed)s) ====="
  ensure_xdotool
  write_gui16
  gui16 close-ai
  shot c1
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2-close-ai)"
}

wizard_connect() {
  echo "===== STAGE 3: wizard Connect with existing account (t+$(elapsed)s) ====="
  ensure_xdotool
  write_gui16
  python3 - "$ROOTFS" <<'PYEOF'
import json, os, sys
rootfs = sys.argv[1]
cfg = json.load(open("phone-ta/config.json"))
for name, val in (("dx10-login.txt", str(cfg.get("mt5_login", ""))),
                  ("dx10-pw.txt", str(cfg.get("mt5_password", "")))):
    p = rootfs + "/tmp/" + name
    with open(p, "w") as f:
        f.write(val)
    os.chmod(p, 0o600)
    print(name, "written, len", len(val))
PYEOF
  gui16 wiz-reset
  shot w0
  gui16 menu-accounts
  shot m1
  gui16 menu-first
  shot m2
  gui16 wiz-field
  shot w2a
  gui16 wiz-find
  shot w2
  servers_check after-search
  gui16 wiz-row
  shot w3
  gui16 wiz-next
  shot w4
  gui16 tree-dump
  gui16 wiz-radio
  shot c1
  gui16 wiz-creds
  shot c2
  gui16 wiz-server-open
  shot d1
  gui16 wiz-server-type
  shot c3
  gui16 wiz-next2
  shot c4
  gui16 tree-dump
  rm -f "$ROOTFS/tmp/dx10-pw.txt" "$ROOTFS/tmp/dx10-login.txt" && echo "credential tmp files deleted"
  wait_auth 240
  shot c5
  mt5log_full
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-wizard-connect)"
  if [ "$AUTH" = "1" ] && [ "$(elapsed)" -lt 1400 ]; then
    run_test 300
    bridgelog after-wizard-test
    upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage3-test)"
    if [ "$DONE" = "1" ]; then
      success_path
    fi
  fi
}

gui_login() {
  echo "===== STAGE 4: GUI login, verified dialog only (t+$(elapsed)s) ====="
  ensure_xdotool
  write_gui16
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
  GUI_EXIT=3
  echo "attempt A: keyboard tree navigation to account row, Return"
  gui16 acct-select
  shot g1
  gui16 acct-open
  shot g1b
  gui16 login-type; GUI_EXIT=$?
  if [ "$GUI_EXIT" = "3" ]; then
    echo "attempt B: Accounts menu, Login to Trade Account"
    gui16 menu-second
    shot g2
    gui16 login-type; GUI_EXIT=$?
  fi
  if [ "$GUI_EXIT" = "3" ]; then
    echo "attempt C: File menu, Login to Trade Account"
    gui16 file-login
    shot g3
    gui16 login-type; GUI_EXIT=$?
  fi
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
    if [ "$AUTH" = "1" ] && [ "$(elapsed)" -lt 1400 ]; then
      run_test 300
      bridgelog after-gui-test
      if [ "$DONE" = "1" ]; then
        success_path
      fi
    fi
  else
    echo "gui dialog not verified: auth poll skipped, screenshots carry the evidence"
  fi
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage4-gui)"
}

cold_config_test() {
  COLD_DONE=1
  echo "===== STAGE: cold /config restart + test (t+$(elapsed)s) ====="
  cold_restart
  shot s5
  wait_auth 240
  run_test 300
  bridgelog after-cold-test
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage6-cold-test)"
  if [ "$DONE" = "1" ]; then
    success_path
  fi
}

{
echo "===== DX10 MT5 LOGIN STACK $STAMP ====="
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
  COLD_DONE=1
fi
shot s1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1)"

echo "===== STAGE 2: cold /config login (FTMO servers registered by Task 015 scan) ====="
if [ "$COLD_DONE" = "1" ]; then
  echo "stage1 already cold-restarted with /config; auth poll + test directly"
  wait_auth 240
  shot s5
  if [ "$AUTH" = "1" ] && [ "$(elapsed)" -lt 1400 ]; then
    run_test 300
    bridgelog after-cold-test
    upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2-test)"
    if [ "$DONE" = "1" ]; then
      success_path
    fi
  fi
else
  cold_config_test
fi

if [ "$DONE" = "0" ] && [ "$AUTH" = "0" ] && [ "$(elapsed)" -lt 900 ]; then
  wizard_connect
fi

if [ "$DONE" = "0" ] && [ "$AUTH" = "0" ] && [ "$(elapsed)" -lt 1150 ]; then
  echo "GUI login attempt (wizard closed first so the modal cannot block the menus)"
  gui16 wiz-escape
  shot w5
  gui_login
fi

if [ "$DONE" = "0" ] && [ "$AUTH" = "1" ] && [ "$(elapsed)" -lt 1400 ]; then
  echo "===== STAGE: test-mt5 on authorized terminal (t+$(elapsed)s) ====="
  run_test 300
  bridgelog after-test
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage-test)"
  if [ "$DONE" = "1" ]; then
    success_path
  elif [ "$COLD_DONE" = "0" ] && [ "$SCAN_FTMO" = "1" ] && [ "$(elapsed)" -lt 900 ]; then
    echo "warm test failed on an authorized terminal; falling back to cold /config restart with the init-lock bridge"
    cold_config_test
  else
    echo "cold fallback skipped: COLD_DONE=$COLD_DONE SCAN_FTMO=$SCAN_FTMO elapsed=$(elapsed)s"
  fi
fi

if [ "$DONE" = "0" ]; then
  echo "test-mt5 not OK: DONE=$DONE AUTH=$AUTH SCAN_FTMO=$SCAN_FTMO elapsed=$(elapsed)s (c3/d1 screenshots carry the wizard server-field state for the next grounding cycle)"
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
