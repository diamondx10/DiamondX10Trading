#!/data/data/com.termux/files/usr/bin/bash
# Task 036 (2026-12-16, v139): sua marshalling order_check/
# order_send — adapter gui request dang JSON string, bridge
# json.loads thanh dict cuc bo (khong object rpyc nao cham
# MT5). Kem diag_order_check chay cac bien the ngay trong
# tien trinh bridge (cung phien wineserver dang chay tot).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/bridge-json-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 036 bridge JSON transport $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task036 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- dung bridge + dong bo bridge_server.py moi ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo "bridge_server synced" || echo "SYNC FAILED"
echo "--- mo lai bridge ---"
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 15
echo "--- diag trong bridge + order_check qua adapter (JSON) ---"
PYTHONPATH=src timeout -k 10 180 python3 - <<'PY' 2>&1 | tail -30
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("bridge initialize:", mt5.initialize())
print("--- diag_order_check (dict dung trong bridge) ---")
print(mt5._call("diag_order_check", "EURUSD"))
print("--- adapter order_check (JSON transport) ---")
tick = mt5.symbol_info_tick("EURUSD")
req = {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 1,
       "price": float(tick.bid), "sl": 0.0, "tp": 0.0,
       "deviation": 10, "magic": 20261216, "comment": "dx10 probe",
       "type_time": 0, "type_filling": 1}
res = mt5.order_check(req)
print("adapter order_check:", res)
print("adapter last_error:", mt5.last_error())
ti = mt5.terminal_info()
print("trade_allowed (AutoTrading):", getattr(ti, "trade_allowed", None))
PY
if pgrep -f "live_android.py" >/dev/null; then
  echo "engine alive"
else
  echo "engine chet — phong lai armed"
  setsid env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "logs/run-live-v139-$STAMP.log" 2>&1 < /dev/null &
  sleep 120
  pgrep -f "live_android.py" >/dev/null && echo "engine relaunched alive" || echo "ENGINE STILL DOWN"
  tail -15 "logs/run-live-v139-$STAMP.log" 2>/dev/null || true
fi
echo "DONE=1"
UP "$LOG" "bridge-json-$STAMP.txt"
true
