#!/data/data/com.termux/files/usr/bin/bash
# Task 119 v244 (2026-12-18): vong sua 2 - phong to chart XAUUSD
# va kiem chung lai sau v243.
# v243 da dat thuc chat (log task119v243-20261218-020853, anh
# after 020853): 1 chart XAUUSD,H1 + DX10Exec, alive 0-1s,
# debug symbol=XAUUSD, order_check retcode 0, positions trong.
# Script v243 tu cham DONE=0 chi vi cong tieu de: chart chua
# phong to nen tieu de cua so chinh khong chua ",H1" de parse
# active_symbol (WIN chinh chi co ten tai khoan/server).
# v244: cong vi the trong -> chup before -> double-click thanh
# tieu de chart (600,90) de phong to MDI child (du phong nut
# maximize (578,90)) -> tieu de phai parse duoc XAUUSD ->
# confirm EA XAUUSD 3 lan + alive<30s (EA khong alive thi
# ea_attach_gui.sh + kiem lai) -> ea_check retcode 0 +
# positions trong -> CPU (phuong phap buoc 2a) -> chup after.
# Khong restart terminal, khong sua profile.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="$HOME/task119v244-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 v244 $STAMP $(date -u +%FT%TZ) ==="
if command -v flock >/dev/null 2>&1; then
  exec 9>"$HOME/task119v244.lock"
  if ! flock -n 9; then
    echo "LOCK: mot lan chay v244 khac dang hoat dong - thoat ngay"
    echo "DONE=0"; exit 0
  fi
  echo "LOCK: flock OK"
else
  if ! mkdir "$HOME/task119v244.lockdir" 2>/dev/null; then
    echo "LOCK: lockdir ton tai - thoat ngay"; echo "DONE=0"; exit 0
  fi
  trap 'rmdir "$HOME/task119v244.lockdir" 2>/dev/null' EXIT
  echo "LOCK: mkdir lockdir OK"
fi
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119v244 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
FILES="$MT5/MQL5/Files"
finish() {
  echo "DONE=$1"
  UP "$LOG" "task119v244-$STAMP.txt"
  exit 0
}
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
import -window root /tmp/task119v244-shot.png 2>/dev/null || scrot /tmp/task119v244-shot.png 2>/dev/null
ls -la /tmp/task119v244-shot.png
' 2>&1 | grep -v "proot warning"
  cp "$ROOTFS/tmp/task119v244-shot.png" "$HOME/task119v244-$tag-$STAMP.png" 2>/dev/null
  python3 phone-ta/gh_upload.py "$HOME/task119v244-$tag-$STAMP.png" "debug-logs/task119v244-$tag-$STAMP.png" "task119 v244 $tag" || echo "shot upload failed: $tag"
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
gui() {
  timeout -k 10 300 proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
PID=$(pgrep -f "terminal6[4].exe" | head -1)
W=$(xdotool search --pid "$PID" | tail -1)
xdotool windowmap "$W" windowraise "$W" windowfocus --sync "$W"
sleep 1
'"$1" 2>&1 | grep -v "proot warning"
}
cpu_sample() {
  echo "--- CPU $1 ---"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'top -b -n 2 -d 4 -w 200 > /tmp/task119v244-top.txt 2>/dev/null; grep -E "terminal64.exe|wineserver|Xvfb" /tmp/task119v244-top.txt | tail -3; cat /proc/loadavg' 2>&1 | grep -v "proot warning"
  uptime
}
confirm_xau_ea() {
  local i sym age
  for i in 1 2 3; do
    sym=$(debug_symbol); age=$(alive_age)
    echo "confirm_xau_ea read=$i symbol=$sym alive=${age}s"
    if [ "$sym" != "XAUUSD" ] || [ "$age" -ge 30 ]; then return 1; fi
    sleep 5
  done
  return 0
}

cat > "$HOME/task119v244_bridge.py" <<'PY'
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

cat > "$HOME/task119v244_chr.py" <<'PY'
import os, re, sys
mt5root = sys.argv[1]
def decode(raw):
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16-le", errors="replace"), "utf-16-le"
    try:
        return raw.decode("utf-8"), "utf-8"
    except Exception:
        return raw.decode("latin-1"), "latin-1"
def find_default_dirs(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath.replace(os.sep, "/").endswith("Profiles/Charts/Default"):
            out.append(dirpath)
    return sorted(out)
dirs = find_default_dirs(mt5root)
print(f"DEFAULT_DIRS={len(dirs)}")
ok = True
for d in dirs:
    files = sorted(f for f in os.listdir(d) if f.lower().endswith(".chr"))
    print(f"DIR {d} CHR_FILES={files}")
    for f in files:
        raw = open(os.path.join(d, f), "rb").read()
        text, codec = decode(raw)
        sym = re.findall(r"symbol\s*=\s*([^\r\n<]+)", text)
        pt = re.findall(r"period_type\s*=\s*(\d+)", text)
        ps = re.findall(r"period_size\s*=\s*(\d+)", text)
        print(f"CHR {f} codec={codec} symbol={sym} period_type={pt} period_size={ps}")
        if not (sym and sym[0].strip().upper() == "XAUUSD"):
            ok = False
    if files != ["chart01.chr"]:
        ok = False
print("CHR_OK=1" if ok else "CHR_OK=0")
sys.exit(0 if ok else 1)
PY

echo "alive truoc: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
win_list before
echo "TITLE truoc: $(main_title)"
cpu_sample BEFORE
shot before

echo "--- GATE0: bridge pre-check ---"
PRE=$(python3 "$HOME/task119v244_bridge.py" pre 2>&1)
echo "$PRE"
POSN=$(echo "$PRE" | sed -n 's/^POSITIONS_COUNT=//p' | tail -1)
PEND=$(echo "$PRE" | sed -n 's/^PENDING= //p' | tail -1)
echo "GATE_INPUT positions=$POSN pending=[$PEND]"
if [ "$POSN" != "0" ] || { [ -n "$PEND" ] && [ "$PEND" != "None" ]; }; then
  echo "GATE0=FAIL: co vi the mo hoac khuyen nghi dang cho - ABORT"
  finish 0
fi
echo "GATE0=PASS"

echo "--- phong to chart XAUUSD (double-click thanh tieu de chart 600,90) ---"
gui '
xdotool mousemove 600 90 click 1; sleep 1
xdotool mousemove 600 90 click 1; sleep 3
echo chart-title-doubleclick-sent
'
win_list after-max1
echo "TITLE sau maximize1: $(main_title)"
CUR=$(active_symbol)
echo "active sau maximize1: $CUR"
if [ "$CUR" != "XAUUSD" ]; then
  echo "--- du phong: click nut maximize cua chart (578,90) ---"
  gui '
xdotool mousemove 578 90 click 1; sleep 3
echo chart-maximize-button-clicked
'
  win_list after-max2
  echo "TITLE sau maximize2: $(main_title)"
  CUR=$(active_symbol)
  echo "active sau maximize2: $CUR"
fi
shot aftermax

EA_OK=0
if confirm_xau_ea; then
  EA_OK=1
else
  AGE=$(alive_age)
  echo "EA chua xac nhan XAUUSD: symbol=$(debug_symbol) alive=${AGE}s active=$(active_symbol)"
  if [ "$AGE" -ge 30 ]; then
    echo "--- EA khong alive: khoi phuc bang ea_attach_gui.sh ---"
    bash phone-ta/ea_attach_gui.sh
    echo "alive sau khoi phuc: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
    if confirm_xau_ea; then EA_OK=1; fi
  fi
fi

echo "--- ea_check XAUUSD (post) ---"
POST=$(python3 "$HOME/task119v244_bridge.py" post 2>&1)
echo "$POST"
RC=$(echo "$POST" | sed -n 's/^EA_CHECK_RETCODE=//p' | tail -1)
POSN2=$(echo "$POST" | sed -n 's/^POSITIONS_COUNT=//p' | tail -1)
echo "POST_INPUT ea_check=$RC positions=$POSN2 ea_ok=$EA_OK"

echo "--- cho 30s do CPU sau ---"
sleep 30
cpu_sample AFTER
echo "alive cuoi: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
echo "TITLE cuoi: $(main_title)"
win_list final
echo "--- chr Default FINAL ---"
python3 "$HOME/task119v244_chr.py" "$MT5"
CHR_RC=$?
echo "CHR_RC=$CHR_RC"
shot after

FINAL_OK=1
[ "$EA_OK" = "1" ] || FINAL_OK=0
[ "$RC" = "0" ] || FINAL_OK=0
[ "$POSN2" = "0" ] || FINAL_OK=0
[ "$(active_symbol)" = "XAUUSD" ] || FINAL_OK=0
[ "$CHR_RC" = "0" ] || FINAL_OK=0
if [ "$FINAL_OK" = "1" ]; then
  echo "VERDICT v244 PASS: 1 chart XAUUSD,H1 phong to + DX10Exec, alive<30s, debug XAUUSD, ea_check 0, positions trong, tieu de XAUUSD"
  finish 1
else
  echo "VERDICT v244 FAIL: ea_ok=$EA_OK ea_check=$RC positions=$POSN2 active=$(active_symbol) symbol=$(debug_symbol) alive=$(alive_age)s chr_rc=$CHR_RC"
  finish 0
fi
