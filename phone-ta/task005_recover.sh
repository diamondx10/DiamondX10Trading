#!/data/data/com.termux/files/usr/bin/bash
# Task 005 (2026-12-15): recover + dismiss wizard, hang-proof.
# Evidence from the 09:52 agent run: the dismiss stage produced
# no output for ~29 min and the agent cap killed autorun
# (EXIT:124) before any upload, stranding the s0 screenshot and
# wizard log on the phone. Bridge still IPC-times-out (-10005)
# on every initialize; port 18812 OPEN; s0 png is 82238 bytes,
# byte-identical size to the 07:36/09:24 wizard screenshots, so
# the modal wizard is still up. Task 005 therefore:
#  0) uploads the stranded 09:52 files first;
#  1) probes which X11 tools exist inside proot (no apt-get:
#     package installs are the prime hang suspect);
#  2) dismisses the wizard with xdotool if present, else pure
#     ctypes libX11/libXtst (no install), else pip python-xlib;
#  3) screenshots + uploads after every stage (nothing strands);
#  4) one time-boxed test-mt5; on "MT5 bridge OK" runs backfill
#     then backtest as far as the agent cap allows, uploading
#     after each. Every external call uses timeout -k so a
#     SIGTERM-ignoring child cannot hang the run again.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-recover-$STAMP.log"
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
  tail -25 "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null
}

mt5log() {
  local L
  L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
  echo "--- MT5 log $L (tail) ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    print(open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")[-3000:])
except Exception as e:
    print("log read failed:", e)
PY
}

{
echo "===== DX10 MT5 RECOVER $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'
echo "--- processes ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
python3 - <<'PY'
import socket
s = socket.socket(); s.settimeout(3)
try:
    s.connect(("127.0.0.1", 18812)); print("port 18812 OPEN")
except Exception as e:
    print("port 18812 CLOSED:", e)
PY

echo "===== STAGE 0: upload stranded 09:52 evidence ====="
ls -la "$HOME"/mt5screen-20261215-0952-*.png "$HOME"/mt5-wizard-20261215-0952.log 2>/dev/null
upload "$HOME/mt5screen-20261215-0952-s0.png" "debug-logs/mt5screen-20261215-0952-s0.png" "mt5 screen s0 20261215-0952 (recovered)"
upload "$HOME/mt5-wizard-20261215-0952.log" "debug-logs/mt5-wizard-20261215-0952.txt" "mt5 wizard fix 20261215-0952 (recovered)"

echo "===== STAGE 1: probe X11 tools inside proot ====="
timeout -k 10 90 proot-distro login ubuntu -- bash -lc '
echo "xdotool: $(command -v xdotool || echo missing)"
python3 -c "import Xlib; print(\"python-xlib: present\")" 2>/dev/null || echo "python-xlib: missing"
ldconfig -p 2>/dev/null | grep -E "libXtst|libX11\.so" | head -5
ls /var/lib/dpkg/lock* /var/cache/apt/archives/lock 2>/dev/null
echo "probe done"'
echo "probe EXIT:$? (t+$(elapsed)s)"
shot s0

echo "===== STAGE 2: dismiss wizard ====="
cat > "$ROOTFS/tmp/dx10-dismiss.py" <<'PY'
# Pure-ctypes X11 dismiss: find the wizard dialog among root
# children, Escape it, else click its Cancel button geometry
# (right-52 / bottom-33). Prints every top-level window so the
# VM can see the real geometry either way.
import ctypes, ctypes.util, sys, time

def load(name):
    p = ctypes.util.find_library(name)
    return ctypes.CDLL(p) if p else None

X11 = load("X11"); Xtst = load("Xtst")
print("libX11:", bool(X11), "libXtst:", bool(Xtst), flush=True)
if not X11 or not Xtst:
    sys.exit(3)

X11.XOpenDisplay.restype = ctypes.c_void_p
X11.XOpenDisplay.argtypes = [ctypes.c_char_p]
dpy = X11.XOpenDisplay(b":55")
if not dpy:
    print("cannot open display :55"); sys.exit(4)
root = X11.XDefaultRootWindow(ctypes.c_void_p(dpy))

class XWindowAttributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int),
                ("visual", ctypes.c_void_p), ("root", ctypes.c_ulong),
                ("class_", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int),
                ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong),
                ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong),
                ("map_installed", ctypes.c_int), ("map_state", ctypes.c_int),
                ("all_event_masks", ctypes.c_long), ("your_event_mask", ctypes.c_long),
                ("do_not_propagate_mask", ctypes.c_long),
                ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p)]

def windows():
    r_ret = ctypes.c_ulong(); p_ret = ctypes.c_ulong()
    ch = ctypes.POINTER(ctypes.c_ulong)(); n = ctypes.c_uint()
    ok = X11.XQueryTree(ctypes.c_void_p(dpy), ctypes.c_ulong(root),
                        ctypes.byref(r_ret), ctypes.byref(p_ret),
                        ctypes.byref(ch), ctypes.byref(n))
    out = []
    if ok:
        for i in range(n.value):
            w = ch[i]
            at = XWindowAttributes()
            if X11.XGetWindowAttributes(ctypes.c_void_p(dpy), ctypes.c_ulong(w), ctypes.byref(at)):
                name_p = ctypes.c_char_p()
                name = ""
                if X11.XFetchName(ctypes.c_void_p(dpy), ctypes.c_ulong(w), ctypes.byref(name_p)) and name_p.value:
                    name = name_p.value.decode("utf-8", "replace")
                out.append((w, at.x, at.y, at.width, at.height, at.map_state, name))
        X11.XFree(ch)
    return out

def find_dialog():
    for (w, x, y, wd, ht, ms, name) in windows():
        if "Select a company" in name:
            return (w, x, y, wd, ht, name)
    for (w, x, y, wd, ht, ms, name) in windows():
        if ms == 2 and 600 <= wd <= 820 and 480 <= ht <= 720:
            return (w, x, y, wd, ht, name)
    return None

for (w, x, y, wd, ht, ms, name) in windows():
    print(f"win {w:#x} {x},{y} {wd}x{ht} map={ms} name={name!r}", flush=True)

dlg = find_dialog()
print("dialog found:", bool(dlg), dlg, flush=True)
if dlg:
    X11.XSetInputFocus(ctypes.c_void_p(dpy), ctypes.c_ulong(dlg[0]), 1, 0)
    X11.XFlush(ctypes.c_void_p(dpy)); time.sleep(0.5)
esc = X11.XKeysymToKeycode(ctypes.c_void_p(dpy), ctypes.c_ulong(0xff1b))
Xtst.XTestFakeKeyEvent(ctypes.c_void_p(dpy), ctypes.c_uint(esc), 1, 0)
Xtst.XTestFakeKeyEvent(ctypes.c_void_p(dpy), ctypes.c_uint(esc), 0, 50)
X11.XFlush(ctypes.c_void_p(dpy)); time.sleep(2)
dlg = find_dialog()
print("dialog after Escape:", bool(dlg), dlg, flush=True)
if dlg:
    w, x, y, wd, ht, name = dlg
    cx, cy = x + wd - 52, y + ht - 33
    print("clicking Cancel at", cx, cy, flush=True)
    Xtst.XTestFakeMotionEvent(ctypes.c_void_p(dpy), -1, cx, cy, 0)
    Xtst.XTestFakeButtonEvent(ctypes.c_void_p(dpy), 1, 1, 100)
    Xtst.XTestFakeButtonEvent(ctypes.c_void_p(dpy), 1, 0, 100)
    X11.XFlush(ctypes.c_void_p(dpy)); time.sleep(2)
    print("dialog after click:", bool(find_dialog()), flush=True)
print("dismiss script done", flush=True)
PY

timeout -k 10 180 proot-distro login ubuntu -- python3 /tmp/dx10-dismiss.py
DISMISS_EXIT=$?
echo "ctypes dismiss EXIT:$DISMISS_EXIT (t+$(elapsed)s)"
if [ "$DISMISS_EXIT" = "3" ]; then
  echo "--- libXtst missing; pip python-xlib fallback ---"
  timeout -k 10 240 proot-distro login ubuntu -- bash -lc \
    'timeout -k 10 200 pip3 install -q python-xlib 2>&1 | tail -3; python3 -c "import Xlib; print(\"python-xlib ok\")"'
  echo "pip EXIT:$?"
fi
shot s1

echo "===== STAGE 3: test-mt5 ====="
TEST_OUT=$(timeout -k 10 650 python3 phone-ta/phone_ta.py --test-mt5 2>&1)
echo "$TEST_OUT"
case "$TEST_OUT" in *"MT5 bridge OK"*) DONE=1; echo "test-mt5 OK";; *) echo "test-mt5 FAILED";; esac
bridgelog after-test
mt5log
echo "DONE=$DONE (t+$(elapsed)s)"

if [ "$DONE" = "1" ]; then
  echo "===== STAGE 4: backfill FTMO history ====="
  timeout -k 10 700 python3 phone-ta/backfill_ftmo.py 2>&1 | tail -30
  echo "backfill EXIT:$? (t+$(elapsed)s)"
  upload "$LOG" "debug-logs/mt5-recover-$STAMP.txt" "mt5 recover $STAMP (post-backfill)"
  echo "===== STAGE 5: backtest XA-AW1 ====="
  timeout -k 10 700 bash phone-ta/backtest-aw1.sh 2>&1 | tail -40
  echo "backtest EXIT:$? (t+$(elapsed)s)"
else
  echo "test failed; bridge restart / config relaunch deferred to next task"
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE (t+$(elapsed)s)"
shot final
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-recover-$STAMP.txt" "mt5 recover $STAMP"
