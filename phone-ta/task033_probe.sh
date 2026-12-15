#!/data/data/com.termux/files/usr/bin/bash
# Task 033 (2026-12-16, v136): numpy da <2 (1.26.4) nhung
# order_check van -2. Probe truc tiep trong Wine Python,
# bo qua bridge, de tach loi MT5 hay loi marshalling rpyc.
# order_send chi goi voi volume=0/price=0 (bi tu choi chac
# chan, khong bao gio khop lenh).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ordercheck-probe-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 033 direct order_check probe $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task033 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu"
cp phone-ta/probe_ordercheck.py "$ROOTFS/root/.mt5/drive_c/probe_ordercheck.py" && echo "probe copied"
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
echo "--- direct probe (bypass bridge) ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\probe_ordercheck.py\"" 2>&1 | tail -40
echo "--- via bridge (adapter) de so sanh ---"
PYTHONPATH=src timeout -k 10 120 python3 - <<'PY' 2>&1 | tail -12
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("bridge initialize:", mt5.initialize())
tick = mt5.symbol_info_tick("EURUSD")
req = {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 1,
       "price": float(tick.bid), "sl": 0.0, "tp": 0.0,
       "deviation": 10, "magic": 20261216, "comment": "dx10 probe",
       "type_time": 0, "type_filling": 1}
print("bridge order_check:", mt5.order_check(req))
print("bridge last_error:", mt5.last_error())
PY
echo "DONE=1"
UP "$LOG" "ordercheck-probe-$STAMP.txt"
true
