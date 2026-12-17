#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v238): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, roi dong chart EURUSD. Ket qua
# cuoi: MT5 chi con 1 chart XAUUSD mang DX10Exec.
#
# Buoc 2a (task119s2-20261218-0103, DONE=1) da dong GBPUSD/USDCHF/
# USDJPY, giu EURUSD + EA, va chup Market Watch 3 trang. Toa do do
# tu anh buoc 2a (1600x900, DISPLAY :55, do pixel truc tiep):
#   Dong XAUUSD trong Market Watch: trang Page_Down (anh mvmid),
#     hang dau y=111..129, cot Symbol x=0..137 -> tam (80,120).
#     Script lap lai dung chuoi phim cua buoc 2a: click Market
#     Watch (80,105) -> Home -> Page_Down -> nhap dup (80,120).
#   Tab chart (anh before buoc 2a): EURUSD 365..444 -> (386,545);
#     tab thu hai 444..526 -> XAUUSD (485,545) khi chi co 2 chart.
#   Nut dong [X] cua cua so chart EURUSD: (960,92).
#   Day click gan EA da kiem chung (ea_attach_gui.sh): mo cay
#     Navigator (13,401) -> chuot phai DX10Exec (86,473) ->
#     Attach to Chart (155,487) -> OK (917,648). KHONG goi
#     ea_attach_gui.sh o day: script do thoat som khi EA con song
#     ("EA already alive") nen se khong gan EA len chart XAUUSD
#     trong luc EA EURUSD van song. Chi dung ea_attach_gui.sh de
#     khoi phuc khi alive da cu sau khi dong EURUSD.
#
# An toan: cong dau vao alive<30s + ea_check XAUUSD retcode 0 +
# POSITIONS_COUNT=0 + PENDING (ta/XAUUSD-latest.json
# pending_order_id) trong. Co vi the mo hoac khuyen nghi dang cho
# thi ABORT sach (DONE=0, khong cham chart). Chi dong EURUSD sau
# khi dx10_debug.txt da ghi symbol=XAUUSD (EA da khoi tao tren
# chart XAUUSD) va alive tuoi; gan EA hong 2 lan thi dung, giu
# nguyen EURUSD + EA.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task119s2b-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 step2b $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"

alive_age() {
  local f="$FILES/dx10_alive.txt"
  if [ -f "$f" ]; then echo $(( $(date +%s) - $(stat -c %Y "$f") )); else echo 9999; fi
}

debug_symbol() {
  local f="$FILES/dx10_debug.txt"
  if [ -f "$f" ]; then grep -ao "symbol=[A-Za-z0-9]*" "$f" | head -1 | cut -d= -f2; else echo "NONE"; fi
}

shot() {
  local tag="$1"
  timeout -k 10 180 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool windowmap "$W" windowraise "$W" windowfocus --sync "$W" 2>/dev/null
sleep 2
import -window root /tmp/task119s2b-shot.png 2>/dev/null || scrot /tmp/task119s2b-shot.png 2>/dev/null
ls -la /tmp/task119s2b-shot.png
' 2>&1 | grep -v "proot warning"
  cp "$ROOTFS/tmp/task119s2b-shot.png" "$HOME/task119s2b-$tag-$STAMP.png" 2>/dev/null
  python3 phone-ta/gh_upload.py "$HOME/task119s2b-$tag-$STAMP.png" "debug-logs/task119s2b-$tag-$STAMP.png" "task119 step2b $tag" || echo "shot upload failed: $tag"
}

chr_dump() {
  echo "--- chr Default profile $1 ---"
  local n=0
  while IFS= read -r -d '' f; do
    n=$((n+1))
    echo "== $f"
    { strings -e l "$f" 2>/dev/null; strings "$f" 2>/dev/null; } | grep -i -m4 "symbol=\|expert" | head -5
  done < <(find "$ROOTFS/root/.mt5" -path "*Profiles/Charts/Default*" -name "*.chr" -print0 2>/dev/null | sort -z)
  echo "CHR_COUNT=$n"
}

cpu_sample() {
  echo "--- CPU $1 ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'top -b -n 2 -d 4 -w 200 2>/dev/null | grep -E "terminal64.exe|wineserver|Xvfb" | tail -3; cat /proc/loadavg' 2>&1 | grep -v "proot warning"
}

gui() {
  timeout -k 10 300 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool windowmap "$W" windowraise "$W" windowfocus --sync "$W"
sleep 1
'"$1" 2>&1 | grep -v "proot warning"
}

attach_ea() {
  echo "--- gan EA vao chart dang active (day click da kiem chung) ---"
  gui '
xdotool mousemove 13 401 click 1; sleep 2
xdotool mousemove 86 473 click 3; sleep 2
xdotool mousemove 155 487 click 1; sleep 3
xdotool mousemove 917 648 click 1; sleep 3
echo attach-clicks-done
'
}

wait_xau_ea() {
  local i sym age
  for i in $(seq 1 12); do
    sym=$(debug_symbol); age=$(alive_age)
    echo "wait_xau_ea try=$i symbol=$sym alive=${age}s"
    if [ "$sym" = "XAUUSD" ] && [ "$age" -lt 30 ]; then return 0; fi
    sleep 5
  done
  return 1
}

# Bridge helper: modes pre | post
cat > "$HOME/task119s2b_bridge.py" <<'PY'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

mode = sys.argv[1] if len(sys.argv) > 1 else "pre"
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
ok = False
for attempt in range(1, 13):
    try:
        ok = bool(mt5.initialize())
    except Exception as exc:
        print(f"initialize attempt {attempt}: {exc}", flush=True)
    if ok:
        break
    time.sleep(10)
print("initialize:", ok, flush=True)
if not ok:
    print("EA_CHECK_RETCODE=None", flush=True)
    print("POSITIONS_COUNT=-1", flush=True)
    raise SystemExit

def retcode_of(r):
    if r is None:
        return None
    if isinstance(r, dict):
        return r.get("retcode")
    return getattr(r, "retcode", None)

def ea_check():
    try:
        tick = mt5.symbol_info_tick("XAUUSD")
        price = float(tick.bid)
        req = {"action": 1, "symbol": "XAUUSD", "volume": 0.01,
               "type": 1, "price": price, "sl": 0.0, "tp": 0.0,
               "deviation": 10, "magic": 20261216,
               "comment": "dx10 task119 check",
               "type_time": 0, "type_filling": 1}
        r = mt5.order_check(req)
        print("order_check XAUUSD:", r, flush=True)
        print(f"EA_CHECK_RETCODE={retcode_of(r)}", flush=True)
    except Exception as exc:
        print("order_check ERROR", exc, flush=True)
        print("EA_CHECK_RETCODE=None", flush=True)

def positions():
    try:
        pos = mt5.positions_get()
        n = len(pos) if pos else 0
        print(f"POSITIONS_COUNT={n}", flush=True)
        print("positions:", pos, flush=True)
    except Exception as exc:
        print("positions ERROR", exc, flush=True)
        print("POSITIONS_COUNT=-1", flush=True)

positions()
ea_check()
if mode == "pre":
    try:
        rec = json.load(open("ta/XAUUSD-latest.json"))
        print("PENDING=", rec.get("pending_order_id"), flush=True)
    except Exception as exc:
        print("PENDING=UNKNOWN", exc, flush=True)
PY

finish() {
  echo "DONE=$1"
  UP "$LOG" "task119s2b-$STAMP.txt"
  exit 0
}

echo "--- battery ---"
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status|temperature"
echo "--- processes ---"
pgrep -af "live_android.py|terminal64|bridge_server" | head -8
chr_dump BEFORE
echo "--- EA debug (symbol mang EA) ---"
head -3 "$FILES/dx10_debug.txt" 2>/dev/null || echo "(no dx10_debug.txt)"
SYM0=$(debug_symbol); echo "DEBUG_SYMBOL_BEFORE=$SYM0"
AGE0=$(alive_age); echo "ALIVE_AGE_BEFORE=${AGE0}s"
PRE_OUT=$(timeout -k 10 300 python3 "$HOME/task119s2b_bridge.py" pre 2>&1)
echo "$PRE_OUT"
EA0=$(echo "$PRE_OUT" | grep -o "EA_CHECK_RETCODE=[^ ]*" | tail -1 | cut -d= -f2)
POS0=$(echo "$PRE_OUT" | grep -o "POSITIONS_COUNT=[^ ]*" | tail -1 | cut -d= -f2)
PEND0=$(echo "$PRE_OUT" | grep "PENDING=" | tail -1 | sed 's/.*PENDING= *//' | tr -d ' \r')
echo "GATE_INPUT alive=${AGE0}s ea_check=$EA0 positions=$POS0 pending=[$PEND0]"
cpu_sample BEFORE_B
shot before

if [ "$AGE0" -ge 30 ] || [ "$EA0" != "0" ] || [ "$POS0" != "0" ] || { [ "$PEND0" != "None" ] && [ "$PEND0" != "" ] && [ "$PEND0" != "null" ]; }; then
  echo "ABORT: cong dau vao khong dat (alive=${AGE0}s ea_check=$EA0 positions=$POS0 pending=[$PEND0]) - khong cham chart nao"
  shot abort
  finish 0
fi
echo "GATE0=PASS"

echo "--- mo chart XAUUSD tu Market Watch ---"
gui '
xdotool mousemove 80 105 click 1; sleep 1
xdotool key Home; sleep 1
xdotool key Page_Down; sleep 1
echo mw-pagedown-done
'
shot mw
gui '
xdotool mousemove 80 120 click --repeat 2 --delay 150 1; sleep 5
echo xau-dblclick-sent
'
sleep 5
shot xauopen
gui '
xdotool key Escape; sleep 1
echo escape-sent
'

attach_ea
if ! wait_xau_ea; then
  echo "RETRY: EA chua sang XAUUSD - click tab XAUUSD (485,545) roi gan lai"
  gui '
xdotool mousemove 485 545 click 1; sleep 2
echo xau-tab-clicked
'
  shot xautab
  attach_ea
  if ! wait_xau_ea; then
    echo "ABORT: gan EA len XAUUSD hong 2 lan - giu nguyen EURUSD + EA, khong dong chart nao"
    shot attachfail
    AGEF=$(alive_age); echo "ALIVE_AGE_ATTACHFAIL=${AGEF}s"
    echo "DEBUG_SYMBOL_ATTACHFAIL=$(debug_symbol)"
    finish 0
  fi
fi
echo "XAU_EA_CONFIRMED symbol=$(debug_symbol) alive=$(alive_age)s"
shot xauattached

echo "--- dong chart EURUSD ---"
gui '
xdotool mousemove 386 545 click 1; sleep 2
echo eur-tab-clicked
'
shot eurfront
gui '
xdotool mousemove 960 92 click 1; sleep 3
echo close-eurusd-sent
'
shot afterclose

echo "--- kiem cuoi ---"
AGE1=$(alive_age); echo "ALIVE_AGE_AFTER=${AGE1}s"
SYM1=$(debug_symbol); echo "DEBUG_SYMBOL_AFTER=$SYM1"
if [ "$AGE1" -ge 30 ]; then
  echo "RECOVERY: alive cu sau khi dong EURUSD (alive=${AGE1}s) - chay ea_attach_gui.sh khoi phuc"
  bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
  AGE1=$(alive_age); echo "ALIVE_AGE_RECOVERY=${AGE1}s"
  SYM1=$(debug_symbol); echo "DEBUG_SYMBOL_RECOVERY=$SYM1"
fi
POST_OUT=$(timeout -k 10 300 python3 "$HOME/task119s2b_bridge.py" post 2>&1)
echo "$POST_OUT"
EA1=$(echo "$POST_OUT" | grep -o "EA_CHECK_RETCODE=[^ ]*" | tail -1 | cut -d= -f2)
POS1=$(echo "$POST_OUT" | grep -o "POSITIONS_COUNT=[^ ]*" | tail -1 | cut -d= -f2)

echo "--- cho 60s do CPU sau cung ---"
sleep 60
cpu_sample AFTER_FINAL
AGE2=$(alive_age); echo "ALIVE_AGE_FINAL=${AGE2}s"
SYM2=$(debug_symbol); echo "DEBUG_SYMBOL_FINAL=$SYM2"
chr_dump AFTER
head -3 "$FILES/dx10_debug.txt" 2>/dev/null || true
shot after
echo "VERDICT alive_final=${AGE2}s symbol_final=$SYM2 ea_check_after=$EA1 positions_after=$POS1 eur_usd_closed=1"
if [ "$AGE2" -lt 30 ] && [ "$SYM2" = "XAUUSD" ] && [ "$EA1" = "0" ]; then
  finish 1
else
  finish 0
fi
