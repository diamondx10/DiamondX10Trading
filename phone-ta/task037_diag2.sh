#!/data/data/com.termux/files/usr/bin/bash
# Task 037 (2026-12-16, v140): chay lai diag + adapter
# order_check cua Task 036 voi python3 -u (Task 036 mat
# output do buffer khi timeout giet tien trinh luc bridge
# chua am). Cho bridge initialize thanh cong roi moi do.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/bridge-json2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 037 diag lai $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task037 $2" || echo "upload failed: $2"; }
echo "--- diag + adapter order_check (python -u, cho bridge am) ---"
PYTHONPATH=src timeout -k 10 600 python3 -u - <<'PY' 2>&1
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
    print(f"initialize attempt {attempt}: {ok}", flush=True)
    if ok:
        break
    time.sleep(10)
if not ok:
    print("BRIDGE INITIALIZE FAILED", flush=True)
    raise SystemExit
print("--- diag_order_check (dict dung trong bridge) ---", flush=True)
print(mt5._call("diag_order_check", "EURUSD"), flush=True)
print("--- adapter order_check (JSON transport) ---", flush=True)
tick = mt5.symbol_info_tick("EURUSD")
req = {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 1,
       "price": float(tick.bid), "sl": 0.0, "tp": 0.0,
       "deviation": 10, "magic": 20261216, "comment": "dx10 probe",
       "type_time": 0, "type_filling": 1}
res = mt5.order_check(req)
print("adapter order_check:", res, flush=True)
print("adapter last_error:", mt5.last_error(), flush=True)
ti = mt5.terminal_info()
print("trade_allowed (AutoTrading):",
      getattr(ti, "trade_allowed", None), flush=True)
PY
echo "python exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "bridge-json2-$STAMP.txt"
true
