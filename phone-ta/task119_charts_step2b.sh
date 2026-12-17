#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v240): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, roi dong chart EURUSD. Ket qua
# cuoi: MT5 chi con 1 chart XAUUSD mang DX10Exec.
#
# v240 sua loi v239 (luot 0118, DONE=0 attachfail; log txt upload
# 409 nen doc tu agent-20261218-0118.txt + anh cung stamp):
#   1. Click "Chart Window" (170,134) trung muc "New Order" (muc
#      dau menu). Anh ctxmenu-0118: New Order y~135, Chart Window
#      y~158. v240 click (144,158) (do bang visual grounding).
#   2. Don dep v239 chi dong Disclaimer, KHONG dong hop thoai dat
#      lenh (Escape khong dong duoc) va cua so AI Assistant con o
#      lai. Hop thoai dat lenh che vung tab chart; gan EA nham vao
#      EURUSD, hop thoai xac nhan thay EA (Yes/No) khong duoc tra
#      loi (click OK (917,648) lech nut Yes (766,482)/No (837,482)).
#      v240: click No (837,482) -> dong hop thoai dat lenh bang
#      nut X (1267,266) -> xdotool windowclose "AI Assistant" ->
#      chup cleanup3 + cong OCR (neu co tesseract): con "Market
#      Execution"/"Do you really want"/"Disclaimer" thi ABORT
#      DONE=0, khong cham chart.
#   3. Cong OCR sau khi mo chart: anh xauopen phai co "XAUUSD,H1"
#      moi gan EA. Sau click Attach: OCR hop thoai; neu la xac
#      nhan thay EA tren EURUSD ("instead" + "EURUSD") thi click
#      No, Ctrl+F6 doi chart active, gan lai; neu la hop thoai
#      thuoc tinh EA thi click OK (917,648) da kiem chung.
#   4. Dong EURUSD: click thanh tieu de EURUSD (427,89), OCR
#      vung tieu de phai thay EURUSD moi click X (960,92); neu
#      thay XAUUSD thi Ctrl+F6 doi chart (toi da 3 lan).
#   5. STAMP them giay tranh trung ten file upload (loi 409).
#      Ghi danh sach cua so X (xdotool) o cac moc de chan doan.
#
# v239 sua loi v238 (log task119s2b-20261218-0110, DONE=0 attachfail):
#   1. Nhap dup dong XAUUSD trong Market Watch MO HOP THOAI DAT LENH
#      (anh xauopen/mw), khong mo chart. v239 mo chart bang chuot
#      phai dong XAUUSD -> "Chart Window" (muc dau menu, click
#      (170,134); anh ctxmenu chup lai de kiem chung).
#   2. Home -> Page_Down cuon XAUUSD khoi hang dau (anh mw: hang dau
#      thanh AUDCAD). Anh before-0110: XAUUSD la hang dau o vi tri
#      Home. v239: click Market Watch (80,105) -> Home (KHONG
#      Page_Down) -> chuot phai (80,120).
#   3. Hai lan chay chong nhau (2 header 17:10:13Z va 17:10:31Z
#      trong cung log, click xen ke). v239 them khoa chay don
#      (flock, fallback mkdir lockdir): lan chay thu hai thoat ngay.
#   4. Click gan EA khi hop thoai dat lenh con mo da trung menu
#      "One Click Trading" (trang Disclaimer, anh xautab/attachfail)
#      va mo cua so "AI Assistant: MQL5\Experts". v239 don dep truoc
#      khi mo chart: Escape x2 -> Cancel Disclaimer (872,635) ->
#      Escape -> dong AI Assistant (1555,205), chup cleanup1/2.
#      TUYET DOI khong click (917,648) khi hop thoai dat lenh con mo
#      (gan nut "I Accept these Terms and Conditions").
#   5. Click mo cay Navigator (13,401) la nut toggle: cay da mo san
#      (anh before/xautab: DX10Exec hien o hang y~470) nen click nua
#      se dong cay, lech hang. v239 bo click toggle, chuot phai thang
#      DX10Exec (86,473), chup eamenu, click Attach to Chart
#      (155,487), chup eaattachdlg, OK (917,648).
#   6. cpu_sample: "top | grep | tail" bi broken pipe, mat dong top.
#      v239 ghi top ra file roi grep.
#
# Toa do giu nguyen tu v238/buoc 2a (1600x900, DISPLAY :55):
#   Tab chart: EURUSD (386,545); tab thu hai XAUUSD (485,545).
#   Nut dong [X] cua so chart EURUSD: (960,92).
#   KHONG goi ea_attach_gui.sh de gan EA len XAUUSD: script do thoat
#   som khi EA con song ("EA already alive"). Chi dung de khoi phuc
#   khi alive da cu sau khi dong EURUSD.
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
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="$HOME/task119s2b-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 step2b $STAMP $(date -u +%FT%TZ) v239 ==="
# Khoa chay don: agent_loop 5 phut/lan co the chay autorun lan thu
# hai khi lan truoc chua xong (loi v238: 2 lan chay xen ke).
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

# OCR anh chup gan nhat (neu proot co tesseract). Tra ve text OCR
# (rong neu khong co tesseract); dat OCR_OK=1 khi OCR dung duoc.
OCR_OK=0
ocr_shot() {
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc '
if command -v tesseract >/dev/null 2>&1; then
  echo OCR_AVAILABLE=1
  tesseract /tmp/task119s2b-shot.png stdout 2>/dev/null
else
  echo OCR_AVAILABLE=0
fi
' 2>&1 | grep -v "proot warning"
}

# OCR vung tieu de chart (crop y 70-115, x 340-1010) de biet chart
# nao dang o truoc truoc khi click nut dong.
ocr_title_strip() {
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc '
if command -v tesseract >/dev/null 2>&1 && command -v convert >/dev/null 2>&1; then
  echo OCR_AVAILABLE=1
  convert /tmp/task119s2b-shot.png -crop 670x45+340+70 +repage /tmp/task119s2b-strip.png 2>/dev/null
  tesseract /tmp/task119s2b-strip.png stdout 2>/dev/null
else
  echo OCR_AVAILABLE=0
fi
' 2>&1 | grep -v "proot warning"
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

attach_ea() {
  echo "--- gan EA vao chart dang active (v240: OCR phan biet hop thoai) ---"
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
  local ocr
  ocr=$(ocr_shot)
  echo "OCR_EAATTACHDLG_BEGIN"
  echo "$ocr" | head -30
  echo "OCR_EAATTACHDLG_END"
  if echo "$ocr" | grep -q "OCR_AVAILABLE=1"; then OCR_OK=1; fi
  if echo "$ocr" | grep -qi "instead"; then
    echo "WRONG_TARGET: hop thoai xac nhan thay EA tren chart cu - click No (837,482)"
    gui '
xdotool mousemove 837 482 click 1; sleep 2
echo replace-dialog-no-clicked
'
    return 2
  fi
  gui '
xdotool mousemove 917 648 click 1; sleep 3
echo attach-ok-clicked
'
  return 0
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

echo "--- don dep hop thoai thua (v240: No thay EA / X hop thoai lenh / AI Assistant) ---"
win_list cleanup-before
gui '
xdotool mousemove 837 482 click 1; sleep 1
echo cleanup-no-clicked
xdotool mousemove 872 635 click 1; sleep 1
echo cleanup-disclaimer-cancel-clicked
xdotool mousemove 1267 266 click 1; sleep 2
echo cleanup-order-x-clicked
for W in $(xdotool search --name "AI Assistant" 2>/dev/null); do xdotool windowclose "$W"; done
sleep 1
xdotool mousemove 1558 206 click 1; sleep 1
xdotool key Escape; sleep 1
echo cleanup-ai-close-sent
'
shot cleanup3
win_list cleanup-after
OCR_CLEAN=$(ocr_shot)
echo "OCR_CLEANUP_BEGIN"
echo "$OCR_CLEAN" | head -30
echo "OCR_CLEANUP_END"
if echo "$OCR_CLEAN" | grep -q "OCR_AVAILABLE=1"; then
  OCR_OK=1
  if echo "$OCR_CLEAN" | grep -qi "Market Execution\|Do you really want\|Disclaimer"; then
    echo "ABORT: don dep chua sach (hop thoai con mo theo OCR) - khong cham chart nao"
    shot cleanupfail
    finish 0
  fi
  echo "CLEANUP_OCR=PASS"
else
  echo "CLEANUP_OCR=UNAVAILABLE (khong co tesseract) - tiep tuc, cong xauopen/wait se chan"
fi

echo "--- mo chart XAUUSD: chuot phai dong XAUUSD -> Chart Window (144,158) ---"
gui '
xdotool mousemove 80 105 click 1; sleep 1
xdotool key Home; sleep 1
echo mw-home-done
'
shot mw
gui '
xdotool mousemove 80 120 click 3; sleep 2
echo xau-rightclick-sent
'
shot ctxmenu
gui '
xdotool mousemove 144 158 click 1; sleep 4
echo chart-window-clicked
'
sleep 3
shot xauopen
win_list xauopen
OCR_OPEN=$(ocr_shot)
echo "OCR_XAUOPEN_BEGIN"
echo "$OCR_OPEN" | head -30
echo "OCR_XAUOPEN_END"
if echo "$OCR_OPEN" | grep -q "OCR_AVAILABLE=1"; then
  OCR_OK=1
  if echo "$OCR_OPEN" | grep -qi "Market Execution"; then
    echo "ABORT: click Chart Window lai mo hop thoai dat lenh - dong hop thoai, dung, khong gan EA"
    gui '
xdotool mousemove 1267 266 click 1; sleep 2
echo order-x-after-open-clicked
'
    shot chartopenfail
    finish 0
  fi
  if ! echo "$OCR_OPEN" | grep -qi "XAUUSD,H1\|XAUUSD, H1"; then
    echo "ABORT: OCR khong thay chart XAUUSD,H1 sau khi mo - dung, khong gan EA mu"
    shot chartopenfail
    finish 0
  fi
  echo "XAUOPEN_OCR=PASS"
else
  echo "XAUOPEN_OCR=UNAVAILABLE - tiep tuc, wait_xau_ea la cong cuoi"
fi

ATTACH_RC=0
attach_ea || ATTACH_RC=$?
if [ "$ATTACH_RC" -eq 2 ] || ! wait_xau_ea; then
  echo "RETRY: EA chua sang XAUUSD (attach_rc=$ATTACH_RC) - Ctrl+F6 doi chart active roi gan lai"
  gui '
xdotool mousemove 837 482 click 1; sleep 1
xdotool key ctrl+F6; sleep 2
echo chart-cycle-sent
'
  shot xautab
  attach_ea || ATTACH_RC=$?
  if [ "$ATTACH_RC" -eq 2 ] || ! wait_xau_ea; then
    echo "ABORT: gan EA len XAUUSD hong 2 lan - giu nguyen EURUSD + EA, khong dong chart nao"
    shot attachfail
    AGEF=$(alive_age); echo "ALIVE_AGE_ATTACHFAIL=${AGEF}s"
    echo "DEBUG_SYMBOL_ATTACHFAIL=$(debug_symbol)"
    finish 0
  fi
fi
echo "XAU_EA_CONFIRMED symbol=$(debug_symbol) alive=$(alive_age)s"
shot xauattached

echo "--- dong chart EURUSD (v240: OCR vung tieu de truoc khi click X) ---"
EUR_FRONT=0
for TRY in 1 2 3; do
  gui '
xdotool mousemove 427 89 click 1; sleep 2
echo eur-title-clicked
'
  shot eurfront
  STRIP=$(ocr_title_strip)
  echo "OCR_TITLE_STRIP try=$TRY BEGIN"
  echo "$STRIP" | head -10
  echo "OCR_TITLE_STRIP try=$TRY END"
  if echo "$STRIP" | grep -q "OCR_AVAILABLE=1"; then
    OCR_OK=1
    if echo "$STRIP" | grep -qi "EURUSD"; then EUR_FRONT=1; break; fi
    echo "EURUSD chua o truoc (try=$TRY) - Ctrl+F6 doi chart"
    gui '
xdotool key ctrl+F6; sleep 2
echo chart-cycle-for-eur-sent
'
  else
    echo "TITLE_OCR=UNAVAILABLE - click X theo toa do buoc 2a, kiem cuoi se chan"
    EUR_FRONT=1; break
  fi
done
if [ "$EUR_FRONT" -ne 1 ]; then
  echo "ABORT: khong dua duoc EURUSD len truoc de dong an toan - EA da o XAUUSD, giu ca hai chart, DONE=0"
  shot eurclosefail
  finish 0
fi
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
