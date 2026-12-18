#!/data/data/com.termux/files/usr/bin/bash
# Task 124 (2026-12-18): vong khoi phuc cua dx10-task122-watch.
# Task122fix2: hidden=10, tick/M15/positions/EA alive deu dat,
# rieng order_check=None (EA khong tra loi trong 25s hoac chua
# alive luc goi). Task123 goi order_check bang kwargs -> TypeError
# (adapter chi nhan dict request). Ban nay: chay ea_attach_gui
# (noop neu EA da alive), roi order_check dung chu ky dict voi gia
# tick song (SELL@bid, BUY@ask, lap lai SELL sau 15s), in retcode
# + last_error, doc file EA (alive/result/cmd/debug) de khoanh
# diem vuong neu van None, xac minh MaxBars=5000 bang cach decode
# terminal.ini UTF-16, va do pin/load SAU.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task124-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 124 $STAMP ==="

echo "--- ea_attach_gui (khoi phuc EA neu can) ---"
bash phone-ta/ea_attach_gui.sh
echo "ea_attach_gui exit: $?"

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
    visible = [s.name for s in (syms or []) if s.visible]
    print("symbols total:", len(syms) if syms else 0, flush=True)
    print("visible now:", len(visible), visible[:25], flush=True)
except Exception as exc:
    print("symbols FAIL:", exc, flush=True)

def do_check(label, otype, price):
    try:
        req = {"action": 1, "symbol": "XAUUSD", "volume": 0.01,
               "type": otype, "price": float(price), "sl": 0.0, "tp": 0.0,
               "deviation": 10, "magic": 20261216,
               "comment": "dx10 task124 ea check", "type_time": 0,
               "type_filling": 1}
        check = mt5.order_check(req)
        print(f"order_check {label}:", check, flush=True)
        print(f"RETCODE_{label}=", getattr(check, "retcode", None), flush=True)
        try:
            print(f"last_error {label}:", mt5.last_error(), flush=True)
        except Exception as exc:
            print(f"last_error {label} FAIL:", exc, flush=True)
    except Exception as exc:
        print(f"order_check {label} FAIL:", exc, flush=True)

bid = float(tick.bid) if tick is not None else 0.0
ask = float(tick.ask) if tick is not None else 0.0
do_check("SELL", 1, bid)
do_check("BUY", 0, ask)
time.sleep(15)
do_check("SELL2", 1, bid)
PYEOF

ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
echo "--- file EA ---"
ls -l "$FILES"/dx10_* 2>&1
echo "alive age: $(( $(date +%s) - $(stat -c %Y "$FILES/dx10_alive.txt" 2>/dev/null || echo 0) ))s"
echo "--- dx10_result.json ---"
cat "$FILES/dx10_result.json" 2>&1; echo
echo "--- dx10_cmd.json (400 ky tu dau) ---"
head -c 400 "$FILES/dx10_cmd.json" 2>&1; echo
echo "--- dx10_debug.txt ---"
cat "$FILES/dx10_debug.txt" 2>&1; echo

echo "--- MaxBars (decode UTF-16) ---"
python3 - "$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/Config/terminal.ini" <<'PYEOF'
import sys
p = sys.argv[1]
raw = open(p, "rb").read()
enc = "utf-16-le" if raw[:2] in (b"\xff\xfe",) or b"\x00" in raw[:100] else "utf-8"
text = raw.decode(enc, errors="replace")
print("encoding:", enc)
section = ""
found = False
for ln in text.splitlines():
    s = ln.strip()
    if s.startswith("[") and s.endswith("]"):
        section = s
    if "maxbars" in s.lower():
        print(f"MaxBars line: {section} {s}")
        found = True
if not found:
    print("MaxBars line: NOT FOUND")
PYEOF

echo "--- pin + load SAU ---"
termux-battery-status 2>&1
uptime 2>&1
top -b -n 1 2>&1 | head -14

echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task124-$STAMP.txt" "task124 ea check recovery" || echo "upload failed"
true
