#!/data/data/com.termux/files/usr/bin/bash
# Task 034 (2026-12-16, v137): probe order_check truc tiep
# lan 2. Task 033 loi 2 cho: duong dan rootfs sai
# (installed-rootfs thay vi containers/.../rootfs) va wine
# client moi khong noi duoc wineserver khi bridge dang chay.
# Trinh tu moi: dung bridge truoc, copy probe dung duong dan,
# chay probe truc tiep, mo lai bridge, xac nhan AutoTrading
# van ON + engine con song.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ordercheck-probe2-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 034 direct probe lan 2 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task034 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- dung bridge ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
echo "--- copy probe ---"
cp phone-ta/probe_ordercheck.py "$ROOTFS/root/.mt5/drive_c/probe_ordercheck.py" && echo "probe copied" || echo "COPY FAILED"
echo "--- direct probe (bypass bridge) ---"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\probe_ordercheck.py\"" 2>&1 | tail -40
echo "--- mo lai bridge ---"
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 15
echo "--- qua bridge + AutoTrading + engine ---"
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
if pgrep -f "live_android.py" >/dev/null; then
  echo "engine alive"
else
  echo "engine chet — phong lai armed"
  setsid env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "logs/run-live-v137-$STAMP.log" 2>&1 < /dev/null &
  sleep 120
  pgrep -f "live_android.py" >/dev/null && echo "engine relaunched alive" || echo "ENGINE STILL DOWN"
  tail -15 "logs/run-live-v137-$STAMP.log" 2>/dev/null || true
fi
echo "DONE=1"
UP "$LOG" "ordercheck-probe2-$STAMP.txt"
true
