#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v241): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, roi dong chart EURUSD. Ket qua
# cuoi: MT5 chi con 1 chart XAUUSD mang DX10Exec.
#
# v241 sua loi v240 (log task119s2b-20261218-013359, DONE=0
# attachfail, DEBUG_SYMBOL_ATTACHFAIL=AUDCAD):
#   1. NGUYEN NHAN GOC: v240 click Market Watch (80,105) de lay
#      focus - diem nay trung header cot "Symbol" (do duoc
#      y~103 tren anh 1600x900) nen LAM DAO SAP XEP Market
#      Watch (anh before: giam dan, XAUUSD hang dau; anh mw:
#      tang dan, AUDCAD hang dau). Home -> AUDCAD, Chart
#      Window mo chart AUDCAD,H1 (anh xauopen), EA bi gan len
#      AUDCAD (anh xautab: DX10Exec tren AUDCAD; EURUSD van con
#      EA cua minh, debug bi instance AUDCAD ghi de).
#      v241: focus Market Watch bang click hang du lieu
#      (80,142), TUYET DOI khong click header. Mo chart theo
#      chuoi thu co kiem chung: Home+hang122 -> End+hang282
#      -> Page_Down+hang282 -> End+hang262 (XAUUSD la symbol
#      cuc tri bang chu cai: dau khi giam dan, cuoi khi tang
#      dan; hai huong Home/End bao ca hai trang thai sap xep).
#   2. CONG OCR v240 vo dung: proot khong co tesseract
#      (OCR_AVAILABLE=0 o moi cong) nen script di tiep mu va
#      gan EA len chart sai. v241 bo OCR, dung TIEU DE CUA SO
#      X lam cong: ten cua so MT5 chinh chua symbol chart
#      active dang "... - AUDCAD,H1" (log win_list v240 da
#      ghi ro). Chi gan EA khi active_symbol == XAUUSD; mo
#      nham chart thi dong ngay bang Ctrl+F4 (kiem tieu de
#      truoc/sau) roi thu huong ke tiep. Dong EURUSD cung
#      theo cong tieu de (Ctrl+F6 den khi tieu de la EURUSD
#      moi click X (960,92), sau do tieu de phai thanh XAUUSD).
#   3. Hop thoai thay EA (Yes/No) o lan gan thu 2: v240 click
#      OK (917,648) lech nut Yes (768,482) nen hop thoai treo
#      (anh attachfail). v241 phan biet hop thoai bang HINH
#      HOC cua so X (xdotool getwindowgeometry): cua so nho
#      (w<500,h<250) = xac nhan thay EA -> click Yes (768,482)
#      roi OK (917,648) cua hop thoai thuoc tinh; cua so lon
#      = thuoc tinh EA -> OK thang.
#   4. PHA 0 DON TRANG THAI TON TU v240: dong hop thoai Yes/No
#      dang treo (click No (835,482) neu phat hien cua so nho;
#      v241a da Escape dong hop thoai nay luc 01:43, anh
#      task119v241a-filtered-20261218-0143), dong moi chart
#      active khong phai EURUSD/XAUUSD (AUDCAD con EA) bang
#      Ctrl+F4 co kiem tieu de, roi xac nhan debug quay ve
#      symbol=EURUSD (instance EURUSD con song); neu khong
#      quay ve thi gan lai EA len EURUSD va kiem lai, hong thi
#      ABORT DONE=0 khong di tiep.
#   5. Kiem cuoi chat hon: tieu de active phai la XAUUSD va
#      debug symbol=XAUUSD o 3 lan doc lien tiep cach nhau 5s
#      (tranh doc trung luc instance cu ghi de), cong them
#      alive<30s + ea_check 0 nhu cu.
#
# Toa do do lai tren anh stamp 013359 (1600x900, DISPLAY :55):
#   Hang Market Watch: hang dau y=122, hang cuoi thay duoc
#   y=282, buoc hang ~20px; header Symbol y~103 (CAM click).
#   Menu chuot phai: Chart Window = click_y + 36 (x=144).
#   Yes (768,482), No (835,482), OK thuoc tinh EA (917,648).
#   DX10Exec Navigator hang y=473 (chuot phai 86,473), Attach
#   to Chart (155,487). Tab chart y=544 (tab 2: 485,544).
#   Nut X chart EURUSD (960,92). Chart moi mo o phia truoc
#   lon (vung click lay focus chart (900,400) truoc Ctrl+F4).
#
# An toan: cong dau vao alive<30s + ea_check XAUUSD retcode 0 +
# POSITIONS_COUNT=0 + PENDING (ta/XAUUSD-latest.json
# pending_order_id) trong. Co vi the mo hoac khuyen nghi dang
# cho thi ABORT sach (DONE=0, khong cham chart). Chi dong
# EURUSD sau khi tieu de active la XAUUSD va debug ghi
# symbol=XAUUSD; gan EA hong 2 lan thi dung, bao ro EA dang o
# chart nao theo debug + tieu de.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="$HOME/task119s2b-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 step2b $STAMP $(date -u +%FT%TZ) v241 ==="
# Khoa chay don: agent_loop 5 phut/lan co the chay autorun lan
# thu hai khi lan truoc chua xong (loi v238).
if command -v flock >/dev/null 2>&1; then
  exec 9>"$HOME/task119s2b.lock"
  if ! flock -n 9; then
    echo "LOCK: mot lan chay step2b khac dang hoat dong - thoat ngay, khong cham GUI"
    exit 0
  fi
  echo "LOCK: flock OK"
else
  if ! mkdir "$HOME/task119s2b.lockdir" 2>/dev/null; then
    echo "LOCK: lockdir ton tai - mot lan chay khac dang hoat dong, thoat ngay"
    exit 0
  fi
  trap 'rmdir "$HOME/task119s2b.lockdir" 2>/dev/null' EXIT
  echo "LOCK: mkdir lockdir OK"
fi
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

win_list() {
  echo "--- X windows ($1) ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
for W in $(xdotool search --onlyvisible --name ".*" 2>/dev/null); do
  echo "WIN $W [$(xdotool getwindowname "$W" 2>/dev/null)]"
done
' 2>&1 | grep -v "proot warning" | head -25
}

# Ten cua so MT5 chinh; chua symbol chart active dang
# "... - SYMBOL,H1". Day la cong kiem chung chinh cua v241.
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

# Liet ke hinh hoc cac cua so thay duoc va phan loai hop thoai:
# nho (w<500,h<250) = xac nhan thay EA Yes/No; lon (500<=w<1500)
# = thuoc tinh EA. In cac dong GEO + DLG_SMALL/DLG_LARGE.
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
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'top -b -n 2 -d 4 -w 200 > /tmp/task119s2b-top.txt 2>/dev/null; grep -E "terminal64.exe|wineserver|Xvfb" /tmp/task119s2b-top.txt | tail -3; cat /proc/loadavg' 2>&1 | grep -v "proot warning"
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

# Cho debug ghi symbol muc tieu (va alive tuoi). $1=symbol $2=so lan.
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

# Dong chart active bang Ctrl+F4, chi khi tieu de dung la symbol
# can dong ($1). Kiem tieu de truoc va sau.
close_active_chart() {
  local want="$1" cur
  cur=$(active_symbol)
  echo "close_active_chart want=$want active=$cur"
  if [ "$cur" != "$want" ]; then
    echo "close_active_chart: active khong phai $want - khong dong"
    return 1
  fi
  gui '
xdotool mousemove 900 400 click 1; sleep 1
xdotool key ctrl+F4; sleep 3
echo ctrl-f4-sent
'
  cur=$(active_symbol)
  echo "close_active_chart after1 active=$cur"
  if [ "$cur" = "$want" ]; then
    gui '
xdotool mousemove 485 544 click 1; sleep 1
xdotool key ctrl+F4; sleep 3
echo ctrl-f4-retry-sent
'
    cur=$(active_symbol)
    echo "close_active_chart after2 active=$cur"
  fi
  [ "$cur" != "$want" ]
}

# Ctrl+F6 xoay chart active den khi tieu de la symbol muc tieu.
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

# Gan DX10Exec vao chart active. Phan biet hop thoai bang hinh
# hoc cua so: nho -> Yes (768,482) roi OK; lon -> OK thang.
attach_ea() {
  echo "--- gan EA vao chart active (v241: cong tieu de + hinh hoc hop thoai) ---"
  local cur
  cur=$(active_symbol)
  echo "attach_ea active=$cur"
  gui '
xdotool mousemove 86 473 click 3; sleep 2
echo ea-rightclick-sent
'
  shot eamenu
  gui '
xdotool mousemove 155 487 click 1; sleep 3
echo attach-menu-clicked
'
  shot eaattachdlg
  local dlg
  dlg=$(dialogs)
  echo "DIALOGS_BEGIN"
  echo "$dlg" | head -25
  echo "DIALOGS_END"
  if echo "$dlg" | grep -q "DLG_SMALL=1"; then
    echo "REPLACE_DIALOG: cua so nho (xac nhan thay EA) - click Yes (768,482)"
    gui '
xdotool mousemove 768 482 click 1; sleep 2
echo replace-yes-clicked
'
    shot attachyes
    dlg=$(dialogs)
    echo "DIALOGS_AFTER_YES_BEGIN"
    echo "$dlg" | head -25
    echo "DIALOGS_AFTER_YES_END"
  fi
  gui '
xdotool mousemove 917 648 click 1; sleep 3
echo attach-ok-clicked
'
  return 0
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
echo "TITLE_BEFORE=[$(main_title)]"
echo "ACTIVE_SYMBOL_BEFORE=$(active_symbol)"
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

echo "--- PHA 0: don trang thai ton (hop thoai treo / chart sai nhu AUDCAD) ---"
win_list phase0-before
DLG0=$(dialogs)
echo "DIALOGS_PHASE0_BEGIN"
echo "$DLG0" | head -25
echo "DIALOGS_PHASE0_END"
if echo "$DLG0" | grep -q "DLG_SMALL=1"; then
  echo "PHASE0: hop thoai nho dang treo - click No (835,482)"
  gui '
xdotool mousemove 835 482 click 1; sleep 2
echo phase0-no-clicked
'
  shot phase0dialog
fi
for R in 1 2 3; do
  CUR=$(active_symbol)
  echo "PHASE0 round=$R active=$CUR debug=$(debug_symbol) alive=$(alive_age)s"
  if [ "$CUR" = "EURUSD" ] || [ "$CUR" = "XAUUSD" ]; then break; fi
  if [ -z "$CUR" ]; then
    echo "PHASE0: khong doc duoc symbol active tu tieu de - ABORT, khong cham chart"
    shot phase0fail
    finish 0
  fi
  echo "PHASE0: chart active la $CUR (khong phai EURUSD/XAUUSD) - dong chart nay"
  if ! close_active_chart "$CUR"; then
    echo "PHASE0: dong chart $CUR khong thanh - ABORT, giu nguyen trang thai"
    shot phase0fail
    finish 0
  fi
  shot "recover$R"
done
CUR=$(active_symbol)
echo "PHASE0_DONE active=$CUR debug=$(debug_symbol) alive=$(alive_age)s"
if [ "$CUR" = "EURUSD" ]; then
  if ! wait_symbol EURUSD 6; then
    echo "PHASE0: debug chua quay ve EURUSD sau khi dong chart sai - gan lai EA len EURUSD"
    attach_ea
    if ! wait_symbol EURUSD 12; then
      echo "ABORT: khong khoi phuc duoc EA tren EURUSD (debug=$(debug_symbol) alive=$(alive_age)s active=$CUR) - dung, khong mo XAUUSD"
      shot phase0fail
      finish 0
    fi
  fi
  echo "PHASE0_EA_OK symbol=$(debug_symbol) alive=$(alive_age)s"
fi

echo "--- mo chart XAUUSD (cong tieu de sau moi lan thu) ---"
XAU_OPEN=0
CUR=$(active_symbol)
if [ "$CUR" = "XAUUSD" ]; then
  echo "XAUUSD da la chart active tu truoc - bo qua buoc mo chart"
  XAU_OPEN=1
else
  ATTEMPT=0
  for SPEC in "Home 122" "End 282" "Page_Down 282" "End 262"; do
    ATTEMPT=$((ATTEMPT+1))
    set -- $SPEC
    KEY="$1"; ROWY="$2"
    MENY=$((ROWY + 36))
    echo "OPEN_ATTEMPT $ATTEMPT key=$KEY row_y=$ROWY menu_y=$MENY"
    gui "
xdotool mousemove 80 142 click 1; sleep 1
xdotool key $KEY; sleep 1
echo mw-$KEY-done
"
    shot "mw$ATTEMPT"
    gui "
xdotool mousemove 80 $ROWY click 3; sleep 2
echo mw-rightclick-sent
"
    shot "ctxmenu$ATTEMPT"
    gui "
xdotool mousemove 144 $MENY click 1; sleep 4
echo chart-window-clicked
"
    sleep 3
    shot "xauopen$ATTEMPT"
    CUR=$(active_symbol)
    echo "OPEN_ATTEMPT $ATTEMPT active_after=$CUR title=[$(main_title)]"
    if [ "$CUR" = "XAUUSD" ]; then
      XAU_OPEN=1
      echo "XAUOPEN_TITLE=PASS attempt=$ATTEMPT"
      break
    fi
    echo "OPEN_ATTEMPT $ATTEMPT mo nham chart $CUR - dong chart sai, EA chua bi cham"
    if [ -n "$CUR" ] && [ "$CUR" != "EURUSD" ]; then
      if ! close_active_chart "$CUR"; then
        echo "ABORT: dong chart mo nham $CUR khong thanh - dung, EA van tren EURUSD (debug=$(debug_symbol))"
        shot chartopenfail
        finish 0
      fi
    fi
    if ! cycle_to_symbol EURUSD; then
      echo "ABORT: khong quay ve duoc EURUSD active sau lan thu $ATTEMPT (active=$(active_symbol)) - dung"
      shot chartopenfail
      finish 0
    fi
    shot "backeur$ATTEMPT"
  done
fi
if [ "$XAU_OPEN" -ne 1 ]; then
  echo "ABORT: mo chart XAUUSD hong 4 lan thu - EA van tren EURUSD (debug=$(debug_symbol) alive=$(alive_age)s), khong gan EA mu"
  shot chartopenfail
  finish 0
fi
win_list xauopen
echo "TITLE_XAUOPEN=[$(main_title)]"

echo "--- gan EA len XAUUSD (chi khi tieu de active la XAUUSD) ---"
if ! cycle_to_symbol XAUUSD; then
  echo "ABORT: khong dua duoc XAUUSD len active de gan EA (active=$(active_symbol)) - dung"
  shot attachfail
  finish 0
fi
attach_ea
if ! wait_symbol XAUUSD 12; then
  echo "RETRY: EA chua sang XAUUSD - dua XAUUSD len active roi gan lai"
  shot xautab
  if ! cycle_to_symbol XAUUSD; then
    echo "ABORT: khong dua duoc XAUUSD len active o lan thu 2 (active=$(active_symbol) debug=$(debug_symbol)) - dung"
    shot attachfail
    finish 0
  fi
  attach_ea
  if ! wait_symbol XAUUSD 12; then
    echo "ABORT: gan EA len XAUUSD hong 2 lan - EA dang o chart theo debug=$(debug_symbol) alive=$(alive_age)s active=$(active_symbol), khong dong chart nao"
    shot attachfail
    echo "ALIVE_AGE_ATTACHFAIL=$(alive_age)s"
    echo "DEBUG_SYMBOL_ATTACHFAIL=$(debug_symbol)"
    finish 0
  fi
fi
echo "XAU_EA_CONFIRMED symbol=$(debug_symbol) alive=$(alive_age)s active=$(active_symbol)"
shot xauattached

echo "--- dong chart EURUSD (cong tieu de truoc/sau) ---"
if ! cycle_to_symbol EURUSD; then
  echo "ABORT: khong dua duoc EURUSD len active de dong an toan (active=$(active_symbol)) - EA da o XAUUSD, giu ca hai chart, DONE=0"
  shot eurclosefail
  finish 0
fi
shot eurfront
echo "TITLE_EURFRONT=[$(main_title)]"
gui '
xdotool mousemove 960 92 click 1; sleep 3
echo close-eurusd-sent
'
CUR=$(active_symbol)
echo "AFTER_CLOSE_EUR active=$CUR"
if [ "$CUR" = "EURUSD" ]; then
  echo "EURUSD van active sau click X - click X lan 2"
  gui '
xdotool mousemove 960 92 click 1; sleep 3
echo close-eurusd-retry-sent
'
  CUR=$(active_symbol)
  echo "AFTER_CLOSE_EUR_RETRY active=$CUR"
fi
shot afterclose
if [ "$CUR" != "XAUUSD" ]; then
  echo "ABORT: sau khi dong EURUSD, chart active la $CUR (khong phai XAUUSD) - kiem cuoi se bao DONE=0"
  shot eurclosefail
  finish 0
fi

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
TITLE2=$(active_symbol); echo "ACTIVE_SYMBOL_FINAL=$TITLE2"
# 3 lan doc lien tiep phai deu la XAUUSD
CONSEC=0
for i in 1 2 3; do
  S=$(debug_symbol)
  echo "final_consec try=$i symbol=$S"
  if [ "$S" = "XAUUSD" ]; then CONSEC=$((CONSEC+1)); else CONSEC=0; fi
  sleep 5
done
echo "FINAL_XAU_CONSEC=$CONSEC"
chr_dump AFTER
head -3 "$FILES/dx10_debug.txt" 2>/dev/null || true
shot after
echo "VERDICT alive_final=${AGE2}s symbol_final=$SYM2 active_final=$TITLE2 consec=$CONSEC ea_check_after=$EA1 positions_after=$POS1 eur_usd_closed=1"
if [ "$AGE2" -lt 30 ] && [ "$SYM2" = "XAUUSD" ] && [ "$TITLE2" = "XAUUSD" ] && [ "$CONSEC" -eq 3 ] && [ "$EA1" = "0" ]; then
  finish 1
else
  finish 0
fi
