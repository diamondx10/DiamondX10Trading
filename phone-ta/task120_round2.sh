#!/data/data/com.termux/files/usr/bin/bash
# Task 120 vong 2 (2026-12-18): ea_attach_gui (no-op neu EA song)
# + ea_check dung chuan (order_check nhan dict request, khong phai
# kwargs nhu vong 1). CHI DOC: khong dat lenh.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task120r2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 120 round2 $STAMP $(date -u +%FT%TZ) ==="
termux-battery-status 2>/dev/null
echo "--- ea_attach_gui ---"
bash phone-ta/ea_attach_gui.sh
echo "ea_attach_gui exit: $?"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
echo "alive age: $(( $(date +%s) - $(stat -c %Y "$FILES/dx10_alive.txt") ))s"
head -2 "$FILES/dx10_debug.txt"
python3 - <<'PYEOF'
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("initialize:", mt5.initialize(), "last_error:", mt5.last_error(), flush=True)
print("positions:", mt5.positions_get(), flush=True)
tick = mt5.symbol_info_tick("XAUUSD")
print("XAUUSD tick:", tick, flush=True)
price = float(tick.ask) if tick is not None else 0.0
req = {"action": 1, "symbol": "XAUUSD", "volume": 0.01,
       "type": 0, "price": price, "sl": 0.0, "tp": 0.0,
       "deviation": 10, "magic": 20261216,
       "comment": "dx10 task120", "type_time": 0, "type_filling": 1}
res = mt5.order_check(req)
print("order_check XAUUSD:", res, flush=True)
print("last_error:", mt5.last_error(), flush=True)
if res is not None:
    print("retcode:", getattr(res, "retcode", None),
          "margin:", getattr(res, "margin", None),
          "comment:", getattr(res, "comment", None), flush=True)
ti = mt5.terminal_info()
print("trade_allowed (AutoTrading):",
      getattr(ti, "trade_allowed", None) if ti else None, flush=True)
acc = mt5.account_info()
print("account: balance", getattr(acc, "balance", None),
      "margin_free", getattr(acc, "margin_free", None),
      "trade_allowed", getattr(acc, "trade_allowed", None), flush=True)
PYEOF
echo "python exit: $?"
uptime
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task120r2-$STAMP.txt" "task120 round2 ea_check" || echo "upload failed"
true
