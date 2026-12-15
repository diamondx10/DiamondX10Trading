#!/data/data/com.termux/files/usr/bin/bash
# Task 004 (2026-12-15): dismiss the MT5 first-run wizard.
# Evidence from the 07:36 round: terminal warm for hours, port
# 18812 OPEN, but every initialize() fails (-10005, 'IPC
# timeout') and test-mt5 timed out after 1500s. The 07:36
# screenshot (1600x900) shows why: a modal dialog "Select a
# company to open an account with" (MetaQuotes Ltd., Next /
# Cancel) sits on top of an unconnected terminal (empty Market
# Watch, black charts, Journal stops at 18:51:24Z start lines).
# The fresh portable profile has no saved account, so the
# wizard blocks the terminal main thread and IPC never answers.
# Stages: 1) dismiss wizard via X11 automation (Escape, then
# click Cancel at dialog geometry; Cancel center was ~(1103,
# 782) on the 1600x900 display, i.e. right-52 / bottom-33 of
# the ~699x607 dialog). 2) test-mt5 against the running
# bridge. 3) if still failing, restart the bridge with the
# current bridge_server.py (the running bridge predates v102).
# 4) if still failing, relaunch the terminal with a /config
# auto-login ini built from phone-ta/config.json (password is
# never printed or uploaded; ini deleted after use), then
# start the bridge and test again. On "MT5 bridge OK": backfill
# + XA-AW1 backtest. Uploads log + per-stage screenshots.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-wizard-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
DONE=0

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

bridgelog() {
  echo "--- bridge.log ($1) ---"
  cat "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null | tail -40
}

shot() {
  echo "--- screenshot $1 ---"
  proot-distro login ubuntu -- bash -lc 'DISPLAY=:55 import -window root /tmp/mt5screen.png 2>/dev/null; ls -la /tmp/mt5screen.png; echo ---window-tree---; xwininfo -root -tree 2>/dev/null | head -40' | tail -45
  cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP-$1.png" 2>/dev/null && echo "screenshot $1 saved"
}

wait_port() {
  python3 - "$1" <<'PY'
import socket, sys, time
limit = int(sys.argv[1]); t0 = time.time()
while time.time() - t0 < limit:
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812))
        print(f"port OPEN after ~{time.time()-t0:.0f}s"); sys.exit(0)
    except Exception:
        time.sleep(5)
print(f"port still CLOSED after {limit}s"); sys.exit(1)
PY
}

run_test() {
  echo "--- test-mt5 (timeout $1) ---"
  TEST_OUT=$(timeout "$1" python3 phone-ta/phone_ta.py --test-mt5)
  echo "$TEST_OUT"
  case "$TEST_OUT" in *"MT5 bridge OK"*) DONE=1; echo "test-mt5 OK";; *) echo "test-mt5 FAILED";; esac
}

success_path() {
  echo "--- backfill FTMO history ---"
  timeout 1200 python3 phone-ta/backfill_ftmo.py
  echo "backfill EXIT:$?"
  echo "--- backtest XA-AW1 ---"
  timeout 1200 bash phone-ta/backtest-aw1.sh
  echo "backtest EXIT:$?"
}

start_bridge() {
  echo "--- starting bridge (current bridge_server.py) ---"
  cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
  nohup proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so; wine python "C:\bridge_server.py"' > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
  echo "bridge session pid: $!"
  wait_port 600
}

{
echo "===== DX10 MT5 WIZARD FIX $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes + port ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
wait_port 10
bridgelog before
mt5log
shot s0

echo "===== STAGE 1: dismiss wizard ====="
cat > "$ROOTFS/tmp/dx10-click.py" <<'PY'
# Xlib fallback: Escape, then click Cancel by dialog geometry.
import sys, time
from Xlib import X, display
from Xlib.ext import xtest
d = display.Display(":55")
root = d.screen().root
def find_dialog():
    best = None
    for w in root.query_tree().children:
        try:
            g = w.get_geometry()
        except Exception:
            continue
        if 600 <= g.width <= 800 and 500 <= g.height <= 700:
            best = (w, g)
    return best
def click(x, y):
    xtest.fake_input(d, X.MotionNotify, x=int(x), y=int(y))
    d.sync(); time.sleep(0.3)
    xtest.fake_input(d, X.ButtonPress, 1)
    d.sync(); time.sleep(0.2)
    xtest.fake_input(d, X.ButtonRelease, 1)
    d.sync()
def key_escape():
    kc = d.keysym_to_keycode(0xff1b)
    xtest.fake_input(d, X.KeyPress, kc)
    d.sync(); time.sleep(0.2)
    xtest.fake_input(d, X.KeyRelease, kc)
    d.sync()
found = find_dialog()
print("dialog found:", bool(found))
if found:
    w, g = found
    print("dialog geometry:", g.x, g.y, g.width, g.height)
    w.set_input_focus(X.RevertToParent, X.CurrentTime)
    d.sync(); time.sleep(0.5)
key_escape(); time.sleep(2)
found = find_dialog()
print("dialog after Escape:", bool(found))
if found:
    w, g = found
    cx, cy = g.x + g.width - 52, g.y + g.height - 33
    print("clicking Cancel at", cx, cy)
    click(cx, cy); time.sleep(2)
    print("dialog after click:", bool(find_dialog()))
PY
cat > "$ROOTFS/tmp/dx10-dismiss.sh" <<'EOS'
export DISPLAY=:55
echo "xdotool: $(command -v xdotool || echo missing)"
if ! command -v xdotool >/dev/null 2>&1; then
  echo "installing xdotool (time-boxed)..."
  timeout 180 apt-get update -qq 2>&1 | tail -2
  timeout 240 apt-get install -y -qq xdotool 2>&1 | tail -3
  echo "xdotool after install: $(command -v xdotool || echo missing)"
fi
if command -v xdotool >/dev/null 2>&1; then
  WID=$(xdotool search --name "Select a company" 2>/dev/null | head -1)
  echo "dialog window id: ${WID:-none}"
  if [ -n "$WID" ]; then xdotool windowactivate "$WID" 2>/dev/null; sleep 1; fi
  xdotool key Escape; sleep 2
  WID=$(xdotool search --name "Select a company" 2>/dev/null | head -1)
  echo "dialog after Escape: ${WID:-gone}"
  if [ -n "$WID" ]; then
    eval $(xdotool getwindowgeometry --shell "$WID")
    CX=$((X + WIDTH - 52)); CY=$((Y + HEIGHT - 33))
    echo "clicking Cancel at $CX $CY (dialog $X,$Y ${WIDTH}x${HEIGHT})"
    xdotool mousemove "$CX" "$CY" click 1; sleep 2
    WID=$(xdotool search --name "Select a company" 2>/dev/null | head -1)
    echo "dialog after click: ${WID:-gone}"
  fi
else
  echo "xdotool unavailable; trying Xlib fallback"
  python3 -c "import Xlib" 2>/dev/null || timeout 240 pip3 install -q python-xlib 2>&1 | tail -2
  timeout 120 python3 /tmp/dx10-click.py
fi
EOS
proot-distro login ubuntu -- bash /tmp/dx10-dismiss.sh 2>&1 | tail -30
sleep 5
shot s1

echo "===== STAGE 2: test-mt5 (running bridge) ====="
run_test 700
bridgelog after-stage2
[ "$DONE" = "1" ] && success_path

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 3: restart bridge with current code ====="
  pkill -9 -f 'bridge_serve[r].py'; sleep 3
  start_bridge
  shot s2
  run_test 900
  bridgelog after-stage3
  [ "$DONE" = "1" ] && success_path
fi

if [ "$DONE" != "1" ]; then
  echo "===== STAGE 4: relaunch terminal with /config auto-login ====="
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
while time.time() - t0 < 900:
    txt = tail()
    seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
    auth = "authorized" in seg
    mcp = "MCP" in seg and "started on 127.0.0.1" in seg
    print(f"login wait t+{time.time()-t0:.0f}s mcp={mcp} authorized={auth}", flush=True)
    if auth: print("terminal authorized"); break
    if mcp and time.time() - t0 > 300: print("MCP up, no authorized yet; continuing wait")
    time.sleep(30)
else:
    print("login wait timed out after 900s")
PY
  shot s3
  start_bridge
  run_test 1200
  bridgelog after-stage4
  rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
  [ "$DONE" = "1" ] && success_path
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE"
mt5log
shot final
echo "--- processes at end ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- uploading log + screenshots to GitHub ---"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/mt5-wizard-$STAMP.txt" "mt5 wizard fix $STAMP"
for tag in s0 s1 s2 s3 final; do
  F="$HOME/mt5screen-$STAMP-$tag.png"
  [ -f "$F" ] && python3 phone-ta/gh_upload.py "$F" "debug-logs/mt5screen-$STAMP-$tag.png" "mt5 screen $tag $STAMP"
done
