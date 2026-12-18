#!/data/data/com.termux/files/usr/bin/bash
# Task 122fix2 (2026-12-18): vong khoi phuc 2 cua dx10-task122-watch.
# Vong 1: MaxBars=5000 xong, EA alive, nhung bridge khong co
# symbols_get nen chua an symbol + chua kiem order_check retcode.
# Vong nay: restart stack de nap bridge moi (co symbols_get),
# an symbol thua, kiem tick/M15/positions/order_check tung muc
# doc lap (mot muc loi khong keo sap cac muc khac).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
LOCK="$HOME/task122fix2.lock.d"
if ! mkdir "$LOCK" 2>/dev/null; then
  AGE=$(( $(date +%s) - $(stat -c %Y "$LOCK" 2>/dev/null || echo 0) ))
  if [ "$AGE" -gt 1500 ]; then rm -rf "$LOCK"; mkdir "$LOCK" 2>/dev/null || { echo "lock held (stale-clear failed)"; exit 0; }
  else echo "lock held age ${AGE}s - instance khac dang chay, thoat"; exit 0; fi
fi
trap 'rm -rf "$LOCK"' EXIT
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task122fix2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 122fix2 $STAMP ==="
echo "--- pin + CPU TRUOC ---"
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -14
uptime

echo "--- dung stack de nap bridge moi ---"
pkill -f dx10_supervisor.sh; sleep 2
proot-distro login ubuntu -- bash -lc 'pkill -f terminal6[4].exe; pkill -f bridge_server; sleep 3; echo stopped'
sleep 5
echo "--- khoi dong lai stack + gan EA ---"
bash phone-ta/task096_stack2.sh
bash phone-ta/ea_attach_gui.sh
echo "ea_attach_gui exit: $?"

ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
INI="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/Config/terminal.ini"
echo "--- MaxBars sau restart ---"
grep -a -in "MaxBars" "$INI" | head -3

echo "--- kiem chung tung muc ---"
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

tick = None
try:
    tick = mt5.symbol_info_tick("XAUUSD")
    print("XAUUSD tick:", tick, flush=True)
except Exception as exc:
    print("tick FAIL:", exc, flush=True)

try:
    rates = mt5.copy_rates_from_pos("XAUUSD", 15, 0, 5)
    print("XAUUSD M15 rates:", len(rates) if rates is not None else None, flush=True)
    if rates:
        print("last M15 bar:", getattr(rates[-1], "time", None),
              getattr(rates[-1], "close", None), flush=True)
except Exception as exc:
    print("rates FAIL:", exc, flush=True)

try:
    print("positions:", mt5.positions_get(), flush=True)
except Exception as exc:
    print("positions FAIL:", exc, flush=True)

try:
    syms = mt5.symbols_get()
    print("symbols total:", len(syms) if syms else 0, flush=True)
    visible_before = [s.name for s in (syms or []) if s.visible]
    print("visible before:", len(visible_before), visible_before[:25], flush=True)
    print("XAUUSD select:", mt5.symbol_select("XAUUSD", True), flush=True)
    hidden = 0
    for n in visible_before:
        if n != "XAUUSD":
            try:
                if mt5.symbol_select(n, False):
                    hidden += 1
            except Exception as exc:
                print("hide fail", n, exc, flush=True)
    print("hidden:", hidden, flush=True)
    syms2 = mt5.symbols_get()
    visible_after = [s.name for s in (syms2 or []) if s.visible]
    print("visible after:", len(visible_after), visible_after[:25], flush=True)
except Exception as exc:
    print("symbols/hide FAIL:", exc, flush=True)

try:
    price = float(tick.bid) if tick is not None else 0.0
    req = {"action": 1, "symbol": "XAUUSD", "volume": 0.01,
           "type": 1, "price": price, "sl": 0.0, "tp": 0.0,
           "deviation": 10, "magic": 20261216,
           "comment": "dx10 task122fix2 ea check", "type_time": 0,
           "type_filling": 1}
    check = mt5.order_check(req)
    print("order_check XAUUSD:", check, flush=True)
    print("order_check retcode:", getattr(check, "retcode", None), flush=True)
except Exception as exc:
    print("order_check FAIL:", exc, flush=True)
PYEOF

echo "--- cho 180s do SAU ---"
sleep 180
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -14
uptime
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task122fix2-$STAMP.txt" "task122fix2 recovery round2" || echo "upload failed"
true
