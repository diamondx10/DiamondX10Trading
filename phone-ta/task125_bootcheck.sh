#!/data/data/com.termux/files/usr/bin/bash
# Task 125 (2026-12-19): kiem chung thu tat/mo lai dien thoai.
# Chi doc, khong khoi phuc/sua gi: marker boot, uptime, agent_loop,
# engine, EA alive, order_check XAUUSD, pin, stamp TA.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task125-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 125 boot check $STAMP ==="
echo "now_utc: $(date -u +%FT%TZ)"
echo "now_local: $(date +%FT%T%z)"

echo "--- uptime / thoi diem bat may ---"
uptime 2>&1
python3 - <<'PYEOF'
import datetime
try:
    up = float(open("/proc/uptime").read().split()[0])
    boot = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=up)
    print(f"uptime_seconds: {up:.0f}")
    print("boot_time_utc:", boot.strftime("%Y-%m-%dT%H:%M:%SZ"))
    cutoff = datetime.datetime(2026, 12, 18, 16, 14, tzinfo=datetime.timezone.utc)
    print("REBOOTED_SINCE_0014_SGT:", "YES" if boot > cutoff else "NO")
except Exception as exc:
    print("uptime read FAIL:", exc)
PYEOF

echo "--- marker Termux:Boot (~/dx10-boot-invoked.log) ---"
if [ -f "$HOME/dx10-boot-invoked.log" ]; then
  tail -n 5 "$HOME/dx10-boot-invoked.log"
else
  echo "MARKER_FILE: MISSING"
fi

echo "--- log boot_start moi nhat ---"
BL=$(ls -t "$HOME"/boot-start-*.log 2>/dev/null | head -n 1)
if [ -n "$BL" ]; then
  echo "file: $BL"
  tail -n 30 "$BL"
else
  echo "BOOT_START_LOG: NONE"
fi

echo "--- agent_loop / engine ---"
pgrep -af "agent_loop.sh" || echo "agent_loop: NOT RUNNING"
pgrep -af "live_android" || echo "engine(live_android): NOT RUNNING"
HB="$HOME/dx10-agent-state/agent-heartbeat"
if [ -f "$HB" ]; then
  echo "agent heartbeat age: $(( $(date +%s) - $(stat -c %Y "$HB") ))s"
else
  echo "agent heartbeat file: MISSING"
fi

echo "--- TA stamp hien tai ---"
python3 - <<'PYEOF'
import json
try:
    d = json.load(open("ta/XAUUSD-latest.json"))
    print("stamp:", d.get("stamp"), "updated_utc:", d.get("updated_utc"),
          "signal:", d.get("ta_signal"), "decision:", d.get("decision"))
except Exception as exc:
    print("TA read FAIL:", exc)
PYEOF

echo "--- EA alive ---"
FILES="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
if [ -f "$FILES/dx10_alive.txt" ]; then
  echo "dx10_alive age: $(( $(date +%s) - $(stat -c %Y "$FILES/dx10_alive.txt") ))s"
  cat "$FILES/dx10_alive.txt" 2>&1 | head -n 5
else
  echo "dx10_alive.txt: MISSING"
fi
if [ -f "$FILES/dx10_result.json" ]; then
  echo "dx10_result.json:"
  cat "$FILES/dx10_result.json" 2>&1; echo
fi

echo "--- order_check XAUUSD (chi kiem tra, khong dat lenh) ---"
python3 - <<'PYEOF'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
ready = False
for i in range(6):
    try:
        ready = bool(mt5.initialize())
    except Exception as exc:
        print(f"initialize try {i+1} error: {exc}", flush=True)
    if ready:
        break
    time.sleep(5)
print("bridge initialize:", ready, flush=True)
tick = None
try:
    tick = mt5.symbol_info_tick("XAUUSD")
    print("tick bid/ask:", getattr(tick, "bid", None), getattr(tick, "ask", None), flush=True)
except Exception as exc:
    print("tick FAIL:", exc, flush=True)
if tick is not None:
    req = {"action": 1, "symbol": "XAUUSD", "volume": 0.01, "type": 1,
           "price": float(tick.bid), "sl": 0.0, "tp": 0.0, "deviation": 10,
           "magic": 20261219, "comment": "dx10 task125 boot check",
           "type_time": 0, "type_filling": 1}
    try:
        chk = mt5.order_check(req)
        print("ORDER_CHECK_RETCODE:", getattr(chk, "retcode", None), flush=True)
        print("order_check detail:", chk, flush=True)
    except Exception as exc:
        print("order_check FAIL:", exc, flush=True)
PYEOF

echo "--- pin ---"
termux-battery-status 2>&1

echo "BOOTCHECK_DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task125-$STAMP.txt" "task125 boot retest check" || echo "upload failed"
true
