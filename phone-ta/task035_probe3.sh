#!/data/data/com.termux/files/usr/bin/bash
# Task 035 (2026-12-16, v138): probe truc tiep lan 3 —
# initialize(path=terminal64.exe) nhu bridge lam (Task 034
# initialize() tran bi IPC timeout vi khac phien wineserver).
# Kem so sanh qua bridge trong cung mot vong.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ordercheck-probe3-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 035 direct probe lan 3 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task035 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
cp phone-ta/probe_ordercheck.py "$ROOTFS/root/.mt5/drive_c/probe_ordercheck.py" && echo "probe copied" || echo "COPY FAILED"
echo "--- direct probe initialize(path=...) ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\probe_ordercheck.py\"" 2>&1 | grep -v "proot warning\|FEX\|BOX64\|shm-helper" | tail -40
echo "--- qua bridge de so sanh ---"
PYTHONPATH=src timeout -k 10 120 python3 - <<'PY' 2>&1 | tail -14
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("bridge initialize:", mt5.initialize())
ti = mt5.terminal_info()
print("trade_allowed (AutoTrading):", getattr(ti, "trade_allowed", None))
tick = mt5.symbol_info_tick("EURUSD")
req = {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 1,
       "price": float(tick.bid), "sl": 0.0, "tp": 0.0,
       "deviation": 10, "magic": 20261216, "comment": "dx10 probe",
       "type_time": 0, "type_filling": 1}
print("bridge order_check:", mt5.order_check(req))
print("bridge last_error:", mt5.last_error())
PY
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ordercheck-probe3-$STAMP.txt"
true
