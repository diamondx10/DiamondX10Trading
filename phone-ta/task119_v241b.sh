#!/data/data/com.termux/files/usr/bin/bash
# Task 119 v241b (2026-12-18): mo chart XAUUSD tu Market Watch,
# gan DX10Exec len XAUUSD, roi dong chart AUDCAD + EURUSD.
# Ket qua cuoi: MT5 chi con 1 chart XAUUSD mang DX10Exec.
#
# Boi canh: v240 gan nham EA len AUDCAD (log
# task119s2b-20261218-013359, DEBUG_SYMBOL_ATTACHFAIL=AUDCAD)
# vi click header Symbol lam dao sap xep Market Watch va cong
# OCR vo dung (proot khong co tesseract). v241a (log
# task119v241a-20261218-0143, DONE=1) chup anh filtered:
# XAUUSD o hang dau Market Watch (danh sach chua loc con 1
# dong nhung hang XAUUSD duy nhat, do duoc), DX10Exec hien
# trong Navigator, 2 chart EURUSD + AUDCAD (ca hai mang EA).
#
# Toa do do tu anh task119v241a-filtered-20261218-0143.png
# (1600x900, DISPLAY :55) + anh cung loat 013359:
#   Hang XAUUSD Market Watch: click/chuot phai (80,121).
#   TUYET DOI khong click header Symbol (y~103, dao sap xep).
#   Menu chuot phai: New Order y~134, Chart Window (160,158)
#   (do tren anh ctxmenu-013359 voi chuot phai cung y=120).
#   DX10Exec Navigator (86,473); Attach to Chart (154,488).
#   Hop thoai thay EA: Yes (766,482), No (835,482).
#   OK hop thoai thuoc tinh EA (917,648).
#   Tab EURUSD (403,544), tab AUDCAD (485,544).
#   Nut X chart AUDCAD (1581,236), EURUSD (960,92) (du phong).
#
# Cong kiem chung chinh cua v241b: TIEU DE CUA SO X cua MT5
# chua symbol chart active dang "... - SYMBOL,H1" (log
# win_list v240 da ghi ro). Chi gan EA khi active=XAUUSD;
# mo nham chart thi dong ngay chart do (Ctrl+F4 co kiem
# tieu de) va ABORT. Dong chart: click tab -> kiem tieu de
# dung symbol can dong -> Ctrl+F4 -> kiem tieu de da doi.
#
# An toan: cong dau vao alive<30s + ea_check XAUUSD retcode 0
# + POSITIONS_COUNT=0 + PENDING trong. Co vi the thi ABORT
# DONE=0 khong cham chart. Chi dong AUDCAD/EURUSD sau khi
# debug ghi symbol=XAUUSD (3 lan doc lien tiep) va tieu de
# active la XAUUSD. Gan EA hong 2 lan thi dung, khong dong
# chart nao.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="$HOME/task119v241b-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 v241b $STAMP $(date -u +%FT%TZ) ==="
if command -v flock >/dev/null 2>&1; then
  exec 9>"$HOME/task119v241b.lock"
  if ! flock -n 9; then
    echo "LOCK: mot lan chay v241b khac dang hoat dong - thoat ngay, khong cham GUI"
    exit 0
  fi
  echo "LOCK: flock OK"
else
  if ! mkdir "$HOME/task119v241b.lockdir" 2>/dev/null; then
    echo "LOCK: lockdir ton tai - mot lan chay khac dang hoat dong, thoat ngay"
    exit 0
  fi
  trap 'rmdir "$HOME/task119v241b.lockdir" 2>/dev/null' EXIT
  echo "LOCK: mkdir lockdir OK"
fi
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119v241b $2" || echo "upload failed: $2"; }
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
import -window root /tmp/task119v241b-shot.png 2>/dev/null || scrot /tmp/task119v241b-shot.png 2>/dev/null
ls -la /tmp/task119v241b-shot.png
' 2>&1 | grep -v "proot warning"
  cp "$ROOTFS/tmp/task119v241b-shot.png" "$HOME/task119v241b-$tag-$STAMP.png" 2>/dev/null
  python3 phone-ta/gh_upload.py "$HOME/task119v241b-$tag-$STAMP.png" "debug-logs/task119v241b-$tag-$STAMP.png" "task119 v241b $tag" || echo "shot upload failed: $tag"
}

win_list() {
  echo "--- X windows ($1) ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
for W in $(xdotool search --onlyvisible --name ".*" 2>/dev/null); do
  echo "WIN $W [$(xdotool getwindowname "$W" 2>/dev/null)]"
done
' 2>&1 | grep -v "proot warning" | head -25
}

main_title() {
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool getwindowname "$W" 2>/dev/null
' 2>&1 | grep -v "proot warning" | tail -1
}

active_symbol() {
  local t
  t=$(main_title)
  echo "$t" | sed -n 's/.*- \([A-Z][A-Z0-9]*\),.*/\1/p' | tail -1
}

# Hinh hoc cua so: nho (w<500,h<250) = xac nhan thay EA Yes/No;
# lon (500<=w<1500) = hop thoai thuoc tinh EA. In GEO + DLG_*.
dialogs() {
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
SMALL=0; LARGE=0
for W in $(xdotool search --onlyvisible --name ".*" 2>/dev/null); do
  N=$(xdotool getwindowname "$W" 2>/dev/null)
  eval $(xdotool getwindowgeometry --shell "$W" 2>/dev/null)
  echo "GEO $W [$N] ${WIDTH}x${HEIGHT}+${X}+${Y}"
  if [ "$WIDTH" -lt 500 ] && [ "$HEIGHT" -lt 250 ] && [ "$WIDTH" -gt 150 ]; then SMALL=1; fi
  if [ "$WIDTH" -ge 500 ] && [ "$WIDTH" -lt 1500 ]; then LARGE=1; fi
done
echo "DLG_SMALL=$SMALL"
echo "DLG_LARGE=$LARGE"
' 2>&1 | grep -v "proot warning"
}

chr_dump() {
  echo "--- chr Default profile $1 ---"
  local n=0
  while IFS= read -r -d '' f; do
    n=$((n+1))
    echo "== $f"
    { strings -e l "$f" 2>/dev/null; strings "$f" 2>/dev/null; } | grep -i -m6 "symbol\|DX10Exec\|expert" | head -6
  done < <(find "$ROOTFS/root/.mt5" -path "*Profiles/Charts/Default*" -name "*.chr" -print0 2>/dev/null | sort -z)
  echo "CHR_COUNT=$n"
}

cpu_sample() {
  echo "--- CPU $1 ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'top -b -n 2 -d 4 -w 200 > /tmp/task119v241b-top.txt 2>/dev/null; grep -E "terminal64.exe|wineserver|Xvfb" /tmp/task119v241b-top.txt | tail -3; cat /proc/loadavg' 2>&1 | grep -v "proot warning"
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

wait_symbol() {
  local want="$1" tries="${2:-12}" i sym age
  for i in $(seq 1 "$tries"); do
    sym=$(debug_symbol); age=$(alive_age)
    echo "wait_symbol want=$want try=$i symbol=$sym alive=${age}s"
    if [ "$sym" = "$want" ] && [ "$age" -lt 30 ]; then return 0; fi
    sleep 5
  done
  return 1
}

cycle_to_symbol() {
  local want="$1" i cur
  for i in 1 2 3 4; do
    cur=$(active_symbol)
    echo "cycle_to_symbol want=$want try=$i active=$cur"
    if [ "$cur" = "$want" ]; then return 0; fi
    gui '
xdotool key ctrl+F6; sleep 2
echo ctrl-f6-sent
'
  done
  cur=$(active_symbol)
  echo "cycle_to_symbol final active=$cur"
  [ "$cur" = "$want" ]
}

# Dong chart active bang Ctrl+F4, chi khi tieu de dung symbol
# can dong ($1). Neu Ctrl+F4 khong an thi click nut X du phong
# ($2,$3) sau khi kiem lai tieu de.
close_active_chart() {
  local want="$1" xx="$2" xy="$3" cur
  cur=$(active_symbol)
  echo "close_active_chart want=$want active=$cur"
  if [ "$cur" != "$want" ]; then
    echo "close_active_chart: active khong phai $want - khong dong"
    return 1
  fi
  gui '
xdotool key ctrl+F4; sleep 3
echo ctrl-f4-sent
'
  cur=$(active_symbol)
  echo "close_active_chart after1 active=$cur"
  if [ "$cur" = "$want" ]; then
    gui "
xdotool mousemove $xx $xy click 1; sleep 3
echo close-x-clicked
"
    cur=$(active_symbol)
    echo "close_active_chart after2 active=$cur"
  fi
  [ "$cur" != "$want" ]
}

# Dong chart theo symbol: click tab ($2,$3), kiem tieu de;
# neu tab lech thi Ctrl+F6 xoay den dung symbol roi dong.
close_chart() {
  local want="$1" tx="$2" ty="$3" xx="$4" xy="$5" cur
  gui "
xdotool mousemove $tx $ty click 1; sleep 2
echo tab-clicked-$want
"
  cur=$(active_symbol)
  echo "close_chart $want after-tab active=$cur"
  if [ "$cur" != "$want" ]; then
    cycle_to_symbol "$want" || return 1
  fi
  close_active_chart "$want" "$xx" "$xy"
}

# Mo chart XAUUSD: chuot phai hang XAUUSD (80,121) -> chup menu
# -> click Chart Window (160,158). Tra 0 khi tieu de la XAUUSD,
# 1 khi tieu de khong doi (thu lai duoc), 2 khi mo nham chart
# khac (da dong chart nham, phai ABORT de do lai toa do).
open_xau_chart() {
  local before after
  before=$(active_symbol)
  echo "open_xau_chart before active=$before"
  gui '
xdotool mousemove 80 121 click 1; sleep 1
xdotool mousemove 80 121 click 3; sleep 2
echo xau-rightclick-sent
'
  shot ctxmenu
  gui '
xdotool mousemove 160 158 click 1; sleep 4
echo chart-window-clicked
'
  sleep 3
  shot xauopen
  win_list xauopen
  after=$(active_symbol)
  echo "open_xau_chart after active=$after"
  if [ "$after" = "XAUUSD" ]; then return 0; fi
  if [ "$after" = "$before" ] || [ -z "$after" ]; then return 1; fi
  echo "WRONG_CHART: mo nham chart $after - dong ngay chart nay"
  shot wrongchart
  close_active_chart "$after" 1581 236 || echo "WARN: dong chart nham $after chua xac nhan"
  shot wrongchart-closed
  return 2
}

# Gan DX10Exec vao chart active (phai la XAUUSD). Phan biet hop
# thoai bang hinh hoc cua so: nho = thay EA -> Yes roi OK;
# lon = thuoc tinh -> OK. Khong thay hop thoai thi click OK
# du phong (click vao vung chart vo hai neu khong co hop thoai).
attach_ea() {
  local cur dlg
  cur=$(active_symbol)
  echo "attach_ea active=$cur"
  if [ "$cur" != "XAUUSD" ]; then
    echo "attach_ea: active khong phai XAUUSD - khong gan"
    return 2
  fi
  gui '
xdotool mousemove 86 473 click 3; sleep 2
echo ea-rightclick-sent
'
  shot eamenu
  gui '
xdotool mousemove 154 488 click 1; sleep 3
echo attach-menu-clicked
'
  shot eaattachdlg
  dlg=$(dialogs)
  echo "$dlg"
  if echo "$dlg" | grep -q "DLG_SMALL=1"; then
    echo "DLG: xac nhan thay EA tren XAUUSD - click Yes (766,482)"
    gui '
xdotool mousemove 766 482 click 1; sleep 3
echo replace-yes-clicked
'
    shot afteryes
    gui '
xdotool mousemove 917 648 click 1; sleep 3
echo attach-ok-clicked
'
  elif echo "$dlg" | grep -q "DLG_LARGE=1"; then
    echo "DLG: thuoc tinh EA - click OK (917,648)"
    gui '
xdotool mousemove 917 648 click 1; sleep 3
echo attach-ok-clicked
'
  else
    echo "DLG: chua thay hop thoai - cho 3s kiem lai"
    sleep 3
    shot eaattachdlg2
    dlg=$(dialogs)
    echo "$dlg"
    if echo "$dlg" | grep -q "DLG_SMALL=1"; then
      gui '
xdotool mousemove 766 482 click 1; sleep 3
echo replace-yes-clicked-2
'
      gui '
xdotool mousemove 917 648 click 1; sleep 3
echo attach-ok-clicked-2
'
    else
      gui '
xdotool mousemove 917 648 click 1; sleep 3
echo attach-ok-fallback-clicked
'
    fi
  fi
  return 0
}

# Xac nhan EA da o XAUUSD ben vung: 3 lan doc lien tiep cach 5s
# deu symbol=XAUUSD + alive tuoi + tieu de XAUUSD.
confirm_xau_ea() {
  local i sym age cur
  for i in 1 2 3; do
    sym=$(debug_symbol); age=$(alive_age); cur=$(active_symbol)
    echo "confirm_xau_ea read=$i symbol=$sym alive=${age}s active=$cur"
    if [ "$sym" != "XAUUSD" ] || [ "$age" -ge 30 ]; then return 1; fi
    sleep 5
  done
  return 0
}

cat > "$HOME/task119v241b_bridge.py" <<'PY'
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
  UP "$LOG" "task119v241b-$STAMP.txt"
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
echo "TITLE_BEFORE=$(main_title)"
PRE_OUT=$(timeout -k 10 300 python3 "$HOME/task119v241b_bridge.py" pre 2>&1)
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

echo "--- don hop thoai treo neu co (chi No/Escape, khong doi EA) ---"
DLG0=$(dialogs); echo "$DLG0"
if echo "$DLG0" | grep -q "DLG_SMALL=1"; then
  gui '
xdotool mousemove 835 482 click 1; sleep 2
echo cleanup-no-clicked
'
fi
gui '
xdotool key Escape; sleep 1
echo cleanup-escape-sent
'
shot cleanup
DLG0B=$(dialogs); echo "$DLG0B"
if echo "$DLG0B" | grep -q "DLG_SMALL=1"; then
  echo "ABORT: hop thoai Yes/No con treo sau don dep - khong cham chart"
  shot cleanupfail
  finish 0
fi
echo "CLEANUP=PASS active=$(active_symbol)"

echo "--- mo chart XAUUSD tu hang Market Watch (80,121) ---"
OPEN_RC=0
open_xau_chart || OPEN_RC=$?
if [ "$OPEN_RC" -eq 2 ]; then
  echo "ABORT: mo nham chart khac (toa do hang/menu lech) - da dong chart nham, can do lai tu anh ctxmenu"
  finish 0
fi
if [ "$OPEN_RC" -ne 0 ]; then
  echo "RETRY mo chart: tieu de chua doi sau lan 1"
  OPEN_RC=0
  open_xau_chart || OPEN_RC=$?
  if [ "$OPEN_RC" -ne 0 ]; then
    echo "ABORT: mo chart XAUUSD hong 2 lan (rc=$OPEN_RC) - khong gan EA"
    shot chartopenfail
    finish 0
  fi
fi
echo "XAU_CHART_OPEN active=$(active_symbol)"
shot xauchart

echo "--- gan DX10Exec len XAUUSD ---"
ATTACH_RC=0
attach_ea || ATTACH_RC=$?
if [ "$ATTACH_RC" -ne 0 ] || ! wait_symbol XAUUSD 12; then
  echo "RETRY gan EA: attach_rc=$ATTACH_RC symbol=$(debug_symbol) active=$(active_symbol)"
  cycle_to_symbol XAUUSD || { echo "ABORT: khong dua duoc XAUUSD len active de gan lai"; shot attachfail; finish 0; }
  shot xautab
  ATTACH_RC=0
  attach_ea || ATTACH_RC=$?
  if [ "$ATTACH_RC" -ne 0 ] || ! wait_symbol XAUUSD 12; then
    echo "ABORT: gan EA len XAUUSD hong 2 lan - khong dong chart nao (symbol=$(debug_symbol) active=$(active_symbol))"
    shot attachfail
    echo "ALIVE_AGE_ATTACHFAIL=$(alive_age)s"
    echo "DEBUG_SYMBOL_ATTACHFAIL=$(debug_symbol)"
    finish 0
  fi
fi
if ! confirm_xau_ea; then
  echo "ABORT: EA chua ben vung tren XAUUSD (symbol=$(debug_symbol) alive=$(alive_age)s) - khong dong chart nao"
  shot attachfail
  finish 0
fi
echo "XAU_EA_CONFIRMED symbol=$(debug_symbol) alive=$(alive_age)s active=$(active_symbol)"
shot xauattached

echo "--- dong chart AUDCAD (tab 485,544 -> Ctrl+F4, kiem tieu de) ---"
if ! close_chart AUDCAD 485 544 1581 236; then
  echo "ABORT: dong AUDCAD khong xac nhan - EA da o XAUUSD, giu cac chart con lai, DONE=0"
  shot audclosefail
  finish 0
fi
shot afterclose-audcad
if ! wait_symbol XAUUSD 6; then
  echo "RECOVERY sau khi dong AUDCAD: symbol=$(debug_symbol) - gan lai len XAUUSD"
  cycle_to_symbol XAUUSD && attach_ea && wait_symbol XAUUSD 12 || { echo "ABORT: khoi phuc EA XAUUSD hong sau khi dong AUDCAD"; shot attachfail; finish 0; }
fi
echo "AUDCAD_CLOSED symbol=$(debug_symbol) alive=$(alive_age)s active=$(active_symbol)"

echo "--- dong chart EURUSD (tab 403,544 -> Ctrl+F4, kiem tieu de) ---"
if ! close_chart EURUSD 403 544 960 92; then
  echo "ABORT: dong EURUSD khong xac nhan - EA da o XAUUSD, giu chart EURUSD, DONE=0"
  shot eurclosefail
  finish 0
fi
shot afterclose-eurusd
if ! wait_symbol XAUUSD 6; then
  echo "RECOVERY sau khi dong EURUSD: symbol=$(debug_symbol) - gan lai len XAUUSD"
  cycle_to_symbol XAUUSD && attach_ea && wait_symbol XAUUSD 12 || { echo "ABORT: khoi phuc EA XAUUSD hong sau khi dong EURUSD"; shot attachfail; finish 0; }
fi
echo "EURUSD_CLOSED symbol=$(debug_symbol) alive=$(alive_age)s active=$(active_symbol)"

echo "--- kiem cuoi ---"
cycle_to_symbol XAUUSD || echo "WARN: active chua phai XAUUSD o kiem cuoi"
AGE1=$(alive_age); echo "ALIVE_AGE_AFTER=${AGE1}s"
SYM1=$(debug_symbol); echo "DEBUG_SYMBOL_AFTER=$SYM1"
echo "TITLE_AFTER=$(main_title)"
if [ "$AGE1" -ge 30 ]; then
  echo "RECOVERY: alive cu sau khi dong chart (alive=${AGE1}s) - chay ea_attach_gui.sh khoi phuc"
  bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5
  AGE1=$(alive_age); echo "ALIVE_AGE_RECOVERY=${AGE1}s"
  SYM1=$(debug_symbol); echo "DEBUG_SYMBOL_RECOVERY=$SYM1"
fi
POST_OUT=$(timeout -k 10 300 python3 "$HOME/task119v241b_bridge.py" post 2>&1)
echo "$POST_OUT"
EA1=$(echo "$POST_OUT" | grep -o "EA_CHECK_RETCODE=[^ ]*" | tail -1 | cut -d= -f2)
POS1=$(echo "$POST_OUT" | grep -o "POSITIONS_COUNT=[^ ]*" | tail -1 | cut -d= -f2)

echo "--- cho 60s do CPU sau cung ---"
sleep 60
cpu_sample AFTER_FINAL
AGE2=$(alive_age); echo "ALIVE_AGE_FINAL=${AGE2}s"
SYM2=$(debug_symbol); echo "DEBUG_SYMBOL_FINAL=$SYM2"
ACT2=$(active_symbol); echo "ACTIVE_FINAL=$ACT2"
chr_dump AFTER
head -3 "$FILES/dx10_debug.txt" 2>/dev/null || true
shot after
echo "VERDICT alive_final=${AGE2}s symbol_final=$SYM2 active_final=$ACT2 ea_check_after=$EA1 positions_after=$POS1 audcad_closed=1 eurusd_closed=1"
if [ "$AGE2" -lt 30 ] && [ "$SYM2" = "XAUUSD" ] && [ "$EA1" = "0" ] && [ "$ACT2" = "XAUUSD" ]; then
  finish 1
else
  finish 0
fi
