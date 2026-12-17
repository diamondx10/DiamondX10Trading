#!/data/data/com.termux/files/usr/bin/bash
# Task 119 v243 (2026-12-18): sua loi v242 - duong profile 1 chart
# XAUUSD,H1 + DX10Exec.
# Loi v242 (log task119v242-20261218-0154, anh after 0154):
#  1. profile dir = ls | head -1 = "British Pound", terminal dung
#     "Default" -> Default khong doi, mo lai EURUSD+AUDCAD.
#  2. sed ^symbol= khong khop (.chr UTF-16LE, grep/strings trong
#     cac log truoc deu rong) -> symbol khong he duoc doi.
#  3. chay doi (autorun EXIT:0 x2, log trung lap, upload 409/422)
#     -> lan gan EA thu 2 de lai hop thoai Yes/No treo.
#  4. order_check goi sai chu ky (symbol= kwarg) -> TypeError,
#     khong co retcode.
# v243: flock chong chay doi; cong vi the trong truoc khi dung
# terminal; sua CA HAI thu muc Default bang Python (giai ma
# UTF-16, doi symbol=XAUUSD period=16385, bo khoi <expert> cu,
# chi giu chart01.chr, kiem doc lai); restart stack task096;
# gan EA theo cong tieu de XAUUSD (attach_ea cua v241, phan biet
# hop thoai theo hinh hoc); kiem cuoi: tieu de XAUUSD,H1 +
# debug symbol=XAUUSD 3 lan lien tiep + alive<30s + ea_check
# retcode 0 + positions trong + chr Default dung 1 file XAUUSD.
# CPU do bang phuong phap buoc 2a (top terminal64/wineserver/Xvfb
# + /proc/loadavg trong proot) de so sanh duoc.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="$HOME/task119v243-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 v243 $STAMP $(date -u +%FT%TZ) ==="
if command -v flock >/dev/null 2>&1; then
  exec 9>"$HOME/task119v243.lock"
  if ! flock -n 9; then
    echo "LOCK: mot lan chay v243 khac dang hoat dong - thoat ngay"
    echo "DONE=0"; exit 0
  fi
  echo "LOCK: flock OK"
else
  if ! mkdir "$HOME/task119v243.lockdir" 2>/dev/null; then
    echo "LOCK: lockdir ton tai - thoat ngay"; echo "DONE=0"; exit 0
  fi
  trap 'rmdir "$HOME/task119v243.lockdir" 2>/dev/null' EXIT
  echo "LOCK: mkdir lockdir OK"
fi
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119v243 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
FILES="$MT5/MQL5/Files"
DONE=0
finish() {
  echo "DONE=$1"
  UP "$LOG" "task119v243-$STAMP.txt"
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
import -window root /tmp/task119v243-shot.png 2>/dev/null || scrot /tmp/task119v243-shot.png 2>/dev/null
ls -la /tmp/task119v243-shot.png
' 2>&1 | grep -v "proot warning"
  cp "$ROOTFS/tmp/task119v243-shot.png" "$HOME/task119v243-$tag-$STAMP.png" 2>/dev/null
  python3 phone-ta/gh_upload.py "$HOME/task119v243-$tag-$STAMP.png" "debug-logs/task119v243-$tag-$STAMP.png" "task119 v243 $tag" || echo "shot upload failed: $tag"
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
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc 'top -b -n 2 -d 4 -w 200 > /tmp/task119v243-top.txt 2>/dev/null; grep -E "terminal64.exe|wineserver|Xvfb" /tmp/task119v243-top.txt | tail -3; cat /proc/loadavg' 2>&1 | grep -v "proot warning"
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
    echo "DLG: xac nhan thay EA - click Yes (766,482) roi OK (917,648)"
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

# --- Bridge helper (giong v241b): pre | post ---
cat > "$HOME/task119v243_bridge.py" <<'PY'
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

# --- chr editor Python: giai ma, doi symbol/period, bo expert cu ---
cat > "$HOME/task119v243_chr.py" <<'PY'
import os, re, sys
mode = sys.argv[1]  # dump | edit
mt5root = sys.argv[2]

def decode(raw):
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16-le", errors="replace"), "utf-16-le"
    try:
        return raw.decode("utf-8"), "utf-8"
    except Exception:
        return raw.decode("latin-1"), "latin-1"

def encode(text, codec):
    if codec == "utf-16":
        return text.encode("utf-16")
    return text.encode(codec, errors="replace")

def find_default_dirs(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath.replace(os.sep, "/").endswith("Profiles/Charts/Default"):
            out.append(dirpath)
    return sorted(out)

def chr_info(path):
    raw = open(path, "rb").read()
    text, codec = decode(raw)
    sym = re.findall(r"symbol\s*=\s*([^\r\n<]+)", text)
    per = re.findall(r"period\s*=\s*(\d+)", text)
    exp = "DX10Exec" in text
    return raw, text, codec, sym, per, exp

dirs = find_default_dirs(mt5root)
print(f"DEFAULT_DIRS={len(dirs)}")
for d in dirs:
    print(f"DIR {d}")
    files = sorted(f for f in os.listdir(d) if f.lower().endswith(".chr"))
    print(f"CHR_FILES={files}")
    for f in files:
        p = os.path.join(d, f)
        raw, text, codec, sym, per, exp = chr_info(p)
        print(f"CHR {f} bytes={len(raw)} codec={codec} symbol={sym} period={per} expertDX10={exp} head32={raw[:32].hex()}")

if mode == "dump":
    sys.exit(0)

ok_all = True
for d in dirs:
    files = sorted(f for f in os.listdir(d) if f.lower().endswith(".chr"))
    if not files:
        print(f"EDIT_FAIL {d}: no chr")
        ok_all = False
        continue
    # mau: uu tien chart symbol=EURUSD (H1, chart EA cu), khong thi file dau
    src = None
    for f in files:
        _, _, _, sym, _, _ = chr_info(os.path.join(d, f))
        if sym and sym[0].strip().upper() == "EURUSD":
            src = f
            break
    if src is None:
        src = files[0]
    raw, text, codec, sym, per, exp = chr_info(os.path.join(d, src))
    print(f"EDIT {d}: src={src} codec={codec} symbol_before={sym} period_before={per} expertDX10={exp}")
    print("HEAD600=" + text[:600].replace("\r", " ").replace("\n", " | "))
    new, n1 = re.subn(r"(symbol\s*=\s*)[^\r\n<]+", r"\g<1>XAUUSD", text, count=1)
    new, n2 = re.subn(r"(period\s*=\s*)\d+", r"\g<1>16385", new, count=1)
    new, n3 = re.subn(r"<expert>.*?</expert>", "", new, flags=re.S)
    print(f"REPLACED symbol={n1} period={n2} expert_removed={n3}")
    if n1 == 0:
        print(f"EDIT_FAIL {d}: khong tim thay symbol= trong chr")
        ok_all = False
        continue
    dst = os.path.join(d, "chart01.chr")
    tmp = dst + ".v243tmp"
    with open(tmp, "wb") as fh:
        fh.write(encode(new, codec))
    _, _, _, sym2, per2, exp2 = chr_info(tmp)
    print(f"VERIFY_TMP symbol={sym2} period={per2} expertDX10={exp2}")
    if not (sym2 and sym2[0].strip().upper() == "XAUUSD"):
        print(f"EDIT_FAIL {d}: doc lai tmp khong phai XAUUSD")
        os.remove(tmp)
        ok_all = False
        continue
    os.replace(tmp, dst)
    for f in files:
        if f != "chart01.chr":
            os.remove(os.path.join(d, f))
            print(f"REMOVED {f}")
    files_after = sorted(f for f in os.listdir(d) if f.lower().endswith(".chr"))
    _, _, _, sym3, per3, _ = chr_info(dst)
    print(f"AFTER {d}: files={files_after} symbol={sym3} period={per3}")
    if files_after != ["chart01.chr"] or not (sym3 and sym3[0].strip().upper() == "XAUUSD"):
        ok_all = False
print("CHR_EDIT_OK=1" if ok_all else "CHR_EDIT_OK=0")
sys.exit(0 if ok_all else 1)
PY

echo "alive truoc: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
echo "TITLE truoc: $(main_title)"
cpu_sample BEFORE
echo "--- chr Default BEFORE ---"
python3 "$HOME/task119v243_chr.py" dump "$MT5"
shot before

echo "--- GATE0: bridge pre-check ---"
PRE=$(python3 "$HOME/task119v243_bridge.py" pre 2>&1)
echo "$PRE"
POSN=$(echo "$PRE" | sed -n 's/^POSITIONS_COUNT=//p' | tail -1)
PEND=$(echo "$PRE" | sed -n 's/^PENDING= //p' | tail -1)
echo "GATE_INPUT positions=$POSN pending=[$PEND]"
if [ "$POSN" != "0" ] || { [ -n "$PEND" ] && [ "$PEND" != "None" ]; }; then
  echo "GATE0=FAIL: co vi the mo hoac khuyen nghi dang cho - ABORT, khong cham chart"
  finish 0
fi
echo "GATE0=PASS"

echo "--- dung supervisor + terminal + bridge (hop thoai treo chet theo terminal) ---"
pkill -f dx10_supervisor.sh; sleep 2
proot-distro login ubuntu -- bash -lc 'pkill -f terminal6[4].exe; pkill -f bridge_server; sleep 3; pgrep -af "terminal6[4]|bridge_server" || echo "stack stopped"' 2>&1 | grep -v "proot warning"
sleep 5

echo "--- sua profile Default: 1 chart XAUUSD,H1 ---"
ls "$MT5/Profiles/Charts" 2>/dev/null
for d in "$MT5/Profiles/Charts/Default" "$MT5/MQL5/Profiles/Charts/Default"; do
  if [ -d "$d" ]; then cp -r "$d" "$HOME/profile-default-backup-$STAMP-$(basename "$(dirname "$(dirname "$d")")")" 2>/dev/null && echo "backup ok: $d"; fi
done
python3 "$HOME/task119v243_chr.py" edit "$MT5"
CHR_RC=$?
echo "CHR_EDIT_RC=$CHR_RC"
echo "--- chr Default AFTER EDIT ---"
python3 "$HOME/task119v243_chr.py" dump "$MT5"
if [ "$CHR_RC" != "0" ]; then
  echo "CHR_EDIT=FAIL: khoi dong lai stack de khoi phuc EA, DONE=0"
  bash phone-ta/task096_stack2.sh
  echo "alive sau khoi phuc: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
  shot after
  finish 0
fi

echo "--- khoi dong lai stack (task096) ---"
bash phone-ta/task096_stack2.sh
sleep 5
win_list after-restart
echo "TITLE sau restart: $(main_title)"
CUR=$(active_symbol)
echo "active sau restart: $CUR"
if [ "$CUR" != "XAUUSD" ]; then
  echo "WARN: active khong phai XAUUSD sau restart - thu Ctrl+F6 xoay chart"
  for i in 1 2 3 4; do
    gui '
xdotool key ctrl+F6; sleep 2
echo ctrl-f6-sent
'
    CUR=$(active_symbol)
    echo "cycle try=$i active=$CUR"
    [ "$CUR" = "XAUUSD" ] && break
  done
fi
shot afterrestart

EA_OK=0
if confirm_xau_ea; then
  echo "EA da o XAUUSD sau restart (khong can gan lai)"
  EA_OK=1
else
  echo "--- gan EA GUI len XAUUSD (attach_ea cong tieu de) ---"
  attach_ea; ARC=$?
  echo "attach_rc=$ARC"
  if confirm_xau_ea; then
    EA_OK=1
  else
    echo "RETRY gan EA lan 2: symbol=$(debug_symbol) alive=$(alive_age)s active=$(active_symbol)"
    attach_ea; ARC=$?
    echo "attach_rc2=$ARC"
    if confirm_xau_ea; then EA_OK=1; fi
  fi
fi
if [ "$EA_OK" != "1" ]; then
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
POST=$(python3 "$HOME/task119v243_bridge.py" post 2>&1)
echo "$POST"
RC=$(echo "$POST" | sed -n 's/^EA_CHECK_RETCODE=//p' | tail -1)
POSN2=$(echo "$POST" | sed -n 's/^POSITIONS_COUNT=//p' | tail -1)
echo "POST_INPUT ea_check=$RC positions=$POSN2 ea_ok=$EA_OK"

echo "--- cho 60s do CPU sau ---"
sleep 60
cpu_sample AFTER
echo "alive cuoi: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
echo "TITLE cuoi: $(main_title)"
win_list final
echo "--- chr Default FINAL ---"
python3 "$HOME/task119v243_chr.py" dump "$MT5"
shot after

FINAL_OK=1
[ "$EA_OK" = "1" ] || FINAL_OK=0
[ "$RC" = "0" ] || FINAL_OK=0
[ "$POSN2" = "0" ] || FINAL_OK=0
[ "$(active_symbol)" = "XAUUSD" ] || FINAL_OK=0
if [ "$FINAL_OK" = "1" ]; then
  echo "VERDICT v243 PASS: 1 chart XAUUSD,H1 + DX10Exec, alive<30s, debug XAUUSD, ea_check 0, positions trong"
  finish 1
else
  echo "VERDICT v243 FAIL: ea_ok=$EA_OK ea_check=$RC positions=$POSN2 active=$(active_symbol) symbol=$(debug_symbol) alive=$(alive_age)s"
  finish 0
fi
