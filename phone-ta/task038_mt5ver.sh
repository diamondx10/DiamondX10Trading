#!/data/data/com.termux/files/usr/bin/bash
# Task 038 (2026-12-16, v141): diag trong bridge cung -2 o
# ca order_check lan order_send -> loi phia package MT5 /
# gia lap, khong phai marshalling hay numpy. Quet phien ban
# MetaTrader5 pip: thu 5.0.5735 roi ban moi nhat, diag
# EURUSD + XAUUSD moi ban; ban nao thong thi giu lai.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5ver-sweep-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 038 MT5 version sweep $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task038 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
start_bridge() {
  nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
  for i in $(seq 1 60); do sleep 2; port_open && break; done
  port_open && echo "Bridge up." || echo "BRIDGE DOWN"
  sleep 10
}
diag() {
  PYTHONPATH=src timeout -k 10 300 python3 -u - <<'PY' 2>&1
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
for sym in ("EURUSD", "XAUUSD"):
    print(f"--- diag {sym} ---", flush=True)
    print(mt5._call("diag_order_check", sym), flush=True)
PY
}
for VER in 5.0.5735 latest; do
  echo "===== thu MetaTrader5 $VER ====="
  proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
  sleep 3
  if [ "$VER" = latest ]; then
    timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -m pip install -U MetaTrader5" 2>&1 | tail -3
  else
    timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -m pip install 'MetaTrader5==$VER'" 2>&1 | tail -3
  fi
  timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -c \"import MetaTrader5; print('MetaTrader5', MetaTrader5.__version__)\"" 2>&1 | tail -2
  start_bridge
  diag
done
echo "--- trang thai cuoi ---"
PYTHONPATH=src timeout -k 10 180 python3 -u - <<'PY' 2>&1
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("initialize:", mt5.initialize(), flush=True)
ti = mt5.terminal_info()
print("trade_allowed (AutoTrading):",
      getattr(ti, "trade_allowed", None), flush=True)
PY
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "mt5ver-sweep-$STAMP.txt"
true
