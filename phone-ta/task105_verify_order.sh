#!/data/data/com.termux/files/usr/bin/bash
# Task 105 (2026-12-17, v221): xac nhan lenh probe dau tien EURUSD SELL 0.01 (pending 2565917a).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task105-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 105 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task105 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- engine log tail ---"
ls -t "$HOME"/live-android-*.log 2>/dev/null | head -1 | xargs -r tail -40

echo "--- vi the MT5 qua bridge ---"
timeout 180 python3 phone-ta/diag_bridge.py 2>&1 | tail -20
python3 - <<'PY'
import json
try:
    cfg = json.load(open("phone-ta/config.json"))
except Exception as e:
    print("config read failed", e); raise SystemExit
import rpyc
conn = rpyc.connect(cfg.get("mt5_bridge_host","127.0.0.1"), int(cfg.get("mt5_bridge_port",18812)), config={"allow_pickle": False, "sync_request_timeout": 120})
root = conn.root
print("auth:", root.authenticate(cfg.get("bridge_secret","")))
print("initialize:", root.initialize())
pos = root.positions_get()
print("positions:", pos)
acc = root.account_info()
print("account:", acc)
conn.close()
PY
cat ta/node-heartbeat.json 2>/dev/null
echo "DONE=1"
UP "$LOG" "task105-$STAMP.txt"
true
