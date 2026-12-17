#!/data/data/com.termux/files/usr/bin/bash
# Task 111 (2026-12-17, v228): chot bring-up sau revive 20:18 SGT.
# ea_check (order_check qua EA) 3 symbol + positions + history ticket 317322691.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task111-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 111 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task111 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
timeout 240 python3 phone-ta/ea_probe.py 2>&1 | tail -30
python3 - <<'PY'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
ok = False
for attempt in range(1, 13):
    try:
        ok = bool(mt5.initialize())
    except Exception as exc:  # noqa: BLE001
        print(f"initialize attempt {attempt}: {exc}", flush=True)
    if ok:
        break
    time.sleep(10)
print("initialize:", ok, flush=True)
if not ok:
    raise SystemExit

def show(label, fn):
    try:
        print(label, fn(), flush=True)
    except Exception as exc:  # noqa: BLE001
        print(label, "ERROR", exc, flush=True)

show("account_info:", mt5.account_info)
show("terminal_info:", mt5.terminal_info)
for sym in ("EURUSD", "AUDUSD", "XAUUSD"):
    def check(sym=sym):
        tick = mt5.symbol_info_tick(sym)
        price = float(tick.bid)
        req = {"action": 1, "symbol": sym, "volume": 0.01, "type": 1,
               "price": price, "sl": 0.0, "tp": 0.0, "deviation": 10,
               "magic": 20261216, "comment": "dx10 task111 check",
               "type_time": 0, "type_filling": 1}
        return mt5.order_check(req)
    show(f"{sym} order_check SELL 0.01:", check)
show("positions:", mt5.positions_get)
show("history_deals position=317322691:",
     lambda: mt5.history_deals_get(position=317322691))
show("history_deals ticket=317322691:",
     lambda: mt5.history_deals_get(ticket=317322691))
now = int(time.time())
show("history_deals last 3d:",
     lambda: mt5.history_deals_get(now - 3 * 86400, now + 3600))
PY
echo "DONE=1"
UP "$LOG" "task111-$STAMP.txt"
true
