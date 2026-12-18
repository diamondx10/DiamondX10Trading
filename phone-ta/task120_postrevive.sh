#!/data/data/com.termux/files/usr/bin/bash
# Task 120 (2026-12-18): kiem tra sau hoi sinh 08:30 - pin, EA, ea_check.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task120-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 120 $STAMP ==="
termux-battery-status 2>/dev/null
sleep 60
echo "--- sau 60s ---"
termux-battery-status 2>/dev/null
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
echo "alive age: $(( $(date +%s) - $(stat -c %Y "$FILES/dx10_alive.txt") ))s"
head -2 "$FILES/dx10_debug.txt"
python3 - <<'PYEOF'
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret",""))
print("initialize:", mt5.initialize())
print("positions:", mt5.positions_get())
print("order_check XAUUSD:", mt5.order_check(symbol="XAUUSD", volume=0.01, type=0, price=3700.0))
PYEOF
uptime
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task120-$STAMP.txt" "task120 post-revival check" || echo "upload failed"
true
