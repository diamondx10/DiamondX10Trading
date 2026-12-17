#!/data/data/com.termux/files/usr/bin/bash
# Task 113 (2026-12-17, v230): EA check EURUSD retcode 0 nhung AUDUSD/XAUUSD None (Task 112).
# Thu thu tu XAUUSD -> AUDUSD -> EURUSD -> EURUSD lai, kem dx10 files + diag_order_check.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task113-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 113 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task113 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
echo "--- dx10 files truoc ---"
ls -la "$FILES"/dx10_* 2>/dev/null
cat "$FILES/dx10_debug.txt" 2>/dev/null; echo
cat "$FILES/dx10_result.json" 2>/dev/null; echo
python3 - <<'PY'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("initialize:", bool(mt5.initialize()), flush=True)

def check(sym):
    t0 = time.time()
    try:
        mt5.symbol_select(sym, True)
        tick = mt5.symbol_info_tick(sym)
        price = float(tick.bid)
        req = {"action": 1, "symbol": sym, "volume": 0.01, "type": 1,
               "price": price, "sl": 0.0, "tp": 0.0, "deviation": 10,
               "magic": 20261216, "comment": "dx10 task113 check",
               "type_time": 0, "type_filling": 1}
        res = mt5.order_check(req)
        print(f"{sym} order_check SELL 0.01 ({time.time()-t0:.1f}s):", res, flush=True)
    except Exception as exc:  # noqa: BLE001
        print(sym, "ERROR", exc, flush=True)

for sym in ("XAUUSD", "AUDUSD", "EURUSD", "XAUUSD", "AUDUSD"):
    check(sym)
    time.sleep(3)
for sym in ("XAUUSD", "AUDUSD"):
    try:
        print(f"diag_order_check {sym}:", mt5._call("diag_order_check", sym), flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"diag_order_check {sym} ERROR", exc, flush=True)
print("positions:", mt5.positions_get(), flush=True)
PY
echo "--- dx10 files sau ---"
ls -la "$FILES"/dx10_* 2>/dev/null
cat "$FILES/dx10_debug.txt" 2>/dev/null; echo
cat "$FILES/dx10_result.json" 2>/dev/null; echo
cat "$FILES/dx10_cmd.json" 2>/dev/null; echo
echo "DONE=1"
UP "$LOG" "task113-$STAMP.txt"
true
