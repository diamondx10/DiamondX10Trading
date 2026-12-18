#!/data/data/com.termux/files/usr/bin/bash
# Task 122fix (2026-12-18): vong khoi phuc 1 cua dx10-task122-watch.
# Task122 goc: an symbol khong chay (bridge chet luc chay + adapter
# khong co symbols_get), MaxBars sai duong dan (config thuong),
# order_check sai chu ky (kwargs). Ban nay sua ca ba + kiem EA.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
# Khoa chong chay trung (11:45 co 3 instance cung luc).
LOCK="$HOME/task122fix.lock.d"
if ! mkdir "$LOCK" 2>/dev/null; then
  AGE=$(( $(date +%s) - $(stat -c %Y "$LOCK" 2>/dev/null || echo 0) ))
  if [ "$AGE" -gt 1500 ]; then rm -rf "$LOCK"; mkdir "$LOCK" 2>/dev/null || { echo "lock held (stale-clear failed)"; exit 0; }
  else echo "lock held age ${AGE}s - instance khac dang chay, thoat"; exit 0; fi
fi
trap 'rm -rf "$LOCK"' EXIT
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task122fix-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 122fix $STAMP ==="
echo "--- pin + CPU TRUOC ---"
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -14
uptime

verify_block() {
python3 - <<'PYEOF'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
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
    sys.exit(1)

def sname(s):
    n = getattr(s, "name", None)
    if n is None and isinstance(s, dict):
        n = s.get("name")
    return str(n) if n else None

def is_visible(n):
    try:
        info = mt5.symbol_info(n)
    except Exception as exc:
        print("symbol_info fail", n, exc)
        return False
    return bool(info is not None and getattr(info, "visible", False))

raw = mt5._call("symbols_get")
names = [n for n in (sname(s) for s in (raw or [])) if n]
print("symbols total:", len(names), flush=True)
visible_before = [n for n in names if is_visible(n)]
print("visible before:", len(visible_before), visible_before[:25], flush=True)
try:
    print("XAUUSD select:", mt5.symbol_select("XAUUSD", True))
except Exception as exc:
    print("XAUUSD select fail", exc)
hidden = 0
for n in visible_before:
    if n != "XAUUSD":
        try:
            if mt5.symbol_select(n, False):
                hidden += 1
        except Exception as exc:
            print("hide fail", n, exc)
print("hidden:", hidden, flush=True)
visible_after = [n for n in names if is_visible(n)]
print("visible after:", len(visible_after), visible_after[:25], flush=True)

tick = mt5.symbol_info_tick("XAUUSD")
print("XAUUSD tick:", tick, flush=True)
rates = mt5.copy_rates_from_pos("XAUUSD", 15, 0, 5)
print("XAUUSD M15 rates:", len(rates) if rates is not None else None, flush=True)
if rates:
    last = rates[-1]
    print("last M15 bar:", getattr(last, "time", None), getattr(last, "close", None), flush=True)
print("positions:", mt5.positions_get(), flush=True)
price = float(tick.bid) if tick is not None else 0.0
req = {"action": 1, "symbol": "XAUUSD", "volume": 0.01,
       "type": 1, "price": price, "sl": 0.0, "tp": 0.0,
       "deviation": 10, "magic": 20261216,
       "comment": "dx10 task122fix ea check", "type_time": 0,
       "type_filling": 1}
check = mt5.order_check(req)
print("order_check XAUUSD:", check, flush=True)
print("order_check retcode:", getattr(check, "retcode", None), flush=True)
PYEOF
}

echo "--- kiem chung + an symbol (stack dang chay) ---"
verify_block
echo "--- gan EA + kiem ea alive ---"
bash phone-ta/ea_attach_gui.sh
echo "ea_attach_gui exit: $?"

ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
INI="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/Config/terminal.ini"
echo "--- MaxBars hien tai ---"
ls -l "$INI"
grep -a -in "MaxBars" "$INI" | head -3
if grep -a -iq "MaxBars=5000" "$INI"; then
  echo "MaxBars da la 5000 - khong can restart"
else
  echo "--- dung stack, sua MaxBars=5000 ---"
  pkill -f dx10_supervisor.sh; sleep 2
  proot-distro login ubuntu -- bash -lc 'pkill -f terminal6[4].exe; pkill -f bridge_server; sleep 3; echo stopped'
  sleep 5
  cp "$INI" "$HOME/terminal.ini.bak-$STAMP"
  python3 - "$INI" <<'PYEOF'
import sys
p = sys.argv[1]
raw = open(p, "rb").read()
enc = "utf-16-le" if raw[:2] in (b"\xff\xfe",) or b"\x00" in raw[:100] else "utf-8"
text = raw.decode(enc, errors="replace")
print("encoding:", enc)
lines = text.splitlines()
out, done, in_charts = [], False, False
for ln in lines:
    s = ln.strip()
    if s.startswith("[") and s.endswith("]"):
        if in_charts and not done:
            out.append("MaxBars=5000"); done = True
        in_charts = s.lower() == "[charts]"
    if in_charts and s.lower().startswith("maxbars="):
        out.append("MaxBars=5000"); done = True; continue
    out.append(ln)
if not done:
    out.append("[Charts]"); out.append("MaxBars=5000")
open(p, "wb").write(("\r\n".join(out) + "\r\n").encode(enc))
print("MaxBars set")
PYEOF
  grep -a -in "MaxBars" "$INI" | head -3
  echo "--- khoi dong lai stack + gan EA ---"
  bash phone-ta/task096_stack2.sh
  bash phone-ta/ea_attach_gui.sh
  echo "ea_attach_gui exit: $?"
  echo "--- kiem chung lai sau restart ---"
  verify_block
fi

echo "--- cho 180s do SAU ---"
sleep 180
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -14
uptime
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task122fix-$STAMP.txt" "task122fix recovery round1" || echo "upload failed"
true
