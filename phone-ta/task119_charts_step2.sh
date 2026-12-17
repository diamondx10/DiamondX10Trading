#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2a (2026-12-18, v237): dong 3 chart khong mang EA
# (GBPUSD, USDCHF, USDJPY), giu nguyen EURUSD + DX10Exec, chuan bi
# XAUUSD trong Market Watch cho buoc 2b.
#
# Ly do chia 2 nhip: anh buoc 1 (debug-logs/mt5-charts-20261218-0055.png,
# 1600x900) cho thay 4 chart dang mo la EURUSD/GBPUSD/USCHF/USDJPY,
# KHONG co chart XAUUSD, va EA DX10Exec dang nam tren chart EURUSD.
# Dong EURUSD luc nay se giet EA va duong lenh. Buoc 2b (soan tu anh
# Market Watch cua buoc nay) se mo chart XAUUSD, chuyen EA sang, roi
# moi dong EURUSD.
#
# Toa do nut dong [X] do tu anh buoc 1 (1600x900, DISPLAY :55):
#   GBPUSD (1580,92)  USDCHF (960,321)  USDJPY (1580,321)
#   EURUSD (960,92) -- KHONG dong o buoc nay.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task119s2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 step2a $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"

alive_age() {
  local f="$FILES/dx10_alive.txt"
  if [ -f "$f" ]; then echo $(( $(date +%s) - $(stat -c %Y "$f") )); else echo 9999; fi
}

shot() {
  local tag="$1"
  timeout -k 10 180 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool windowmap "$W" windowraise "$W" windowfocus --sync "$W" 2>/dev/null
sleep 2
import -window root /tmp/task119s2-shot.png 2>/dev/null || scrot /tmp/task119s2-shot.png 2>/dev/null
ls -la /tmp/task119s2-shot.png
' 2>&1 | grep -v "proot warning"
  cp "$ROOTFS/tmp/task119s2-shot.png" "$HOME/task119s2-$tag-$STAMP.png" 2>/dev/null
  python3 phone-ta/gh_upload.py "$HOME/task119s2-$tag-$STAMP.png" "debug-logs/task119s2-$tag-$STAMP.png" "task119 step2 $tag" || echo "shot upload failed: $tag"
}

chr_dump() {
  echo "--- chr Default profile $1 ---"
  local n=0
  while IFS= read -r -d '' f; do
    n=$((n+1))
    echo "== $f"
    grep -a -m4 -i "symbol=\|expert" "$f" | head -5
  done < <(find "$ROOTFS/root/.mt5" -path "*Profiles/Charts/Default*" -name "*.chr" -print0 2>/dev/null | sort -z)
  echo "CHR_COUNT=$n"
}

cpu_sample() {
  echo "--- CPU $1 ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'top -b -n 2 -d 4 -w 200 2>/dev/null | grep -E "terminal64.exe|wineserver|Xvfb" | tail -3; cat /proc/loadavg' 2>&1 | grep -v "proot warning"
}

# Bridge helper: modes pre | select | post
cat > "$HOME/task119s2_bridge.py" <<'PY'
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

if mode == "select":
    try:
        print("SYMBOL_SELECT=", mt5.symbol_select("XAUUSD", True), flush=True)
    except Exception as exc:
        print("SYMBOL_SELECT=ERROR", exc, flush=True)
else:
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
  UP "$LOG" "task119s2-$STAMP.txt"
  exit 0
}

echo "--- battery ---"
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status|temperature"
echo "--- processes ---"
pgrep -af "live_android.py|terminal64|bridge_server" | head -8
chr_dump BEFORE
echo "--- EA debug (symbol mang EA) ---"
head -3 "$FILES/dx10_debug.txt" 2>/dev/null || echo "(no dx10_debug.txt)"
AGE0=$(alive_age); echo "ALIVE_AGE_BEFORE=${AGE0}s"
PRE_OUT=$(timeout -k 10 300 python3 "$HOME/task119s2_bridge.py" pre 2>&1)
echo "$PRE_OUT"
EA0=$(echo "$PRE_OUT" | grep -o "EA_CHECK_RETCODE=[^ ]*" | tail -1 | cut -d= -f2)
cpu_sample BEFORE
shot before

if [ "$AGE0" -ge 30 ] || [ "$EA0" != "0" ]; then
  echo "ABORT: EA khong khoe truoc khi dong chart (alive=${AGE0}s ea_check=$EA0) - khong dong chart nao"
  shot abort
  finish 0
fi
echo "GATE0=PASS"

echo "--- dong 3 chart khong mang EA ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool windowmap "$W" windowraise "$W" windowfocus --sync "$W"
sleep 1
xdotool mousemove 1580 92 click 1; echo close-gbpusd-sent
sleep 3
xdotool mousemove 960 321 click 1; echo close-usdchf-sent
sleep 3
xdotool mousemove 1580 321 click 1; echo close-usdjpy-sent
sleep 3
echo closes-done
' 2>&1 | grep -v "proot warning"
shot mid

echo "--- chuan bi XAUUSD trong Market Watch ---"
timeout -k 10 300 python3 "$HOME/task119s2_bridge.py" select 2>&1 | tail -4
sleep 2

mw_shot() {
  local key="$1" tag="$2"
  timeout -k 10 180 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool windowmap "$W" windowraise "$W" windowfocus --sync "$W"
sleep 1
xdotool mousemove 80 105 click 1
sleep 1
xdotool key '"$key"'
sleep 1
echo mw-key-done
' 2>&1 | grep -v "proot warning"
  shot "$tag"
}
mw_shot Home mwtop
mw_shot Page_Down mvmid
mw_shot End mwbottom

echo "--- cho 30s cho CPU on dinh ---"
sleep 30
cpu_sample AFTER_A
AGE1=$(alive_age); echo "ALIVE_AGE_AFTER=${AGE1}s"
POST_OUT=$(timeout -k 10 300 python3 "$HOME/task119s2_bridge.py" post 2>&1)
echo "$POST_OUT"
EA1=$(echo "$POST_OUT" | grep -o "EA_CHECK_RETCODE=[^ ]*" | tail -1 | cut -d= -f2)

if [ "$AGE1" -ge 30 ] || [ "$EA1" != "0" ]; then
  echo "RECOVERY: EA yeu sau khi dong chart (alive=${AGE1}s ea_check=$EA1) - thu gan lai EA vao chart dang active (EURUSD)"
  bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
  AGE1=$(alive_age); echo "ALIVE_AGE_RECOVERY=${AGE1}s"
  POST_OUT=$(timeout -k 10 300 python3 "$HOME/task119s2_bridge.py" post 2>&1)
  echo "$POST_OUT"
  EA1=$(echo "$POST_OUT" | grep -o "EA_CHECK_RETCODE=[^ ]*" | tail -1 | cut -d= -f2)
  echo "RECOVERY_EA_CHECK=$EA1"
fi

chr_dump AFTER
head -3 "$FILES/dx10_debug.txt" 2>/dev/null || true
shot after
echo "VERDICT alive_after=${AGE1}s ea_check_after=$EA1 closes_sent=3 eur_usd_kept=1"
if [ "$AGE1" -lt 30 ] && [ "$EA1" = "0" ]; then
  finish 1
else
  finish 0
fi
