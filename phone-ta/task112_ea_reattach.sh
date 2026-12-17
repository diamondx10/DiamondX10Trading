#!/data/data/com.termux/files/usr/bin/bash
# Task 112 (2026-12-17, v229): EA chua alive sau revive 20:18 (order_check None o Task 111)
# - chup man hinh + journal + attach lai + probe 3 symbol.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task112-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 112 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task112 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- screenshot truoc ---"
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; import -window root /root/ea-before.png && echo shot-ok" 2>&1 | tail -1
cp "$ROOTFS/root/ea-before.png" "$HOME/ea-before-$STAMP.png" 2>/dev/null && UP "$HOME/ea-before-$STAMP.png" "ea-before-$STAMP.png"

echo "--- journal MT5 ---"
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; ls -t /root/.mt5/drive_c/Program\\ Files/MetaTrader\\ 5/logs/*.log 2>/dev/null | head -1 | xargs -r tail -c 4000 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | tail -30" 2>&1 | tail -32

echo "--- EA files ---"
ls -la "$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Experts/" 2>/dev/null | grep -i dx10
cat "$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/dx10_debug.txt" 2>/dev/null | tail -5

echo "--- thu attach lai ---"
timeout 300 bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5

echo "--- screenshot sau ---"
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; import -window root /root/ea-after.png && echo shot-ok" 2>&1 | tail -1
cp "$ROOTFS/root/ea-after.png" "$HOME/ea-after-$STAMP.png" 2>/dev/null && UP "$HOME/ea-after-$STAMP.png" "ea-after-$STAMP.png"

echo "--- EA probe ---"
timeout 180 python3 phone-ta/ea_probe.py 2>&1 | tail -12

echo "--- order_check 3 symbol ---"
python3 - <<'PY'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
print("initialize:", bool(mt5.initialize()), flush=True)
for sym in ("EURUSD", "AUDUSD", "XAUUSD"):
    try:
        mt5.symbol_select(sym, True)
        tick = mt5.symbol_info_tick(sym)
        price = float(tick.bid)
        req = {"action": 1, "symbol": sym, "volume": 0.01, "type": 1,
               "price": price, "sl": 0.0, "tp": 0.0, "deviation": 10,
               "magic": 20261216, "comment": "dx10 task112 check",
               "type_time": 0, "type_filling": 1}
        print(sym, "order_check SELL 0.01:", mt5.order_check(req), flush=True)
    except Exception as exc:  # noqa: BLE001
        print(sym, "ERROR", exc, flush=True)
print("positions:", mt5.positions_get(), flush=True)
PY
cat ta/node-heartbeat.json 2>/dev/null
python3 -c "
import json
for s in ['XAUUSD','EURUSD','AUDUSD']:
    d=json.load(open(f'ta/{s}-latest.json')); print(s, d['stamp'], d['ta_signal'], d['decision'])
" 2>/dev/null
echo "DONE=1"
UP "$LOG" "task112-$STAMP.txt"
true
