#!/data/data/com.termux/files/usr/bin/bash
# Task 110 (2026-12-17, v227): chan doan BLOCKED-MARGIN AUDUSD 18:47 (order_check None).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task110-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 110 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task110 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"
timeout 240 python3 phone-ta/ea_probe.py 2>&1 | tail -30
python3 - <<'PY'
import json
try:
    cfg = json.load(open("phone-ta/config.json"))
except Exception as e:
    print("config read failed", e); raise SystemExit
import rpyc
conn = rpyc.connect(cfg.get("mt5_bridge_host","127.0.0.1"), int(cfg.get("mt5_bridge_port",18812)), config={"allow_pickle": False, "sync_request_timeout": 180})
root = conn.root
print("auth:", root.authenticate(cfg.get("bridge_secret","")))
print("initialize:", root.initialize())
for sym in ("EURUSD", "AUDUSD", "XAUUSD"):
    print(sym, "ea_check:", root.diag_ea_check(sym))
print("positions:", root.positions_get())
conn.close()
PY
echo "DONE=1"
UP "$LOG" "task110-$STAMP.txt"
true
