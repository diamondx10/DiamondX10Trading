#!/data/data/com.termux/files/usr/bin/bash
# Task 116 (2026-12-17, v232): doi chieu so du 9998.41 vs 9999.01 sau lenh 1.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task116-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 116 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task116 $2" || echo "upload failed: $2"; }
python3 - <<'PYEOF'
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
import datetime as dt
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg["bridge_secret"] if "bridge_secret" in cfg else "")
print("initialize:", mt5.initialize())
print("account:", mt5.account_info())
frm = dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc)
to = dt.datetime.now(dt.timezone.utc)
deals = mt5.history_deals_get(frm, to) or []
for d in deals:
    print(json.dumps(d, default=str))
print("positions:", mt5.positions_get())
PYEOF
echo "DONE=1"
UP "$LOG" "task116-$STAMP.txt"
true
