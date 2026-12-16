#!/data/data/com.termux/files/usr/bin/bash
# Task 079 (2026-12-16, v190): nap Rule 112 ban cuoi (A+B1+C sua)
# — restart engine, kiem chung Aura tong hop + TA symbol +
# cong FA + verdict trong tin khuyen nghi.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/rule112c-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 079 Rule112C $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task079 $2" || echo "upload failed: $2"; }
echo "--- restart engine ---"
pkill -f "live_android.py" 2>/dev/null; sleep 3
pkill -9 -f "live_android.py" 2>/dev/null; sleep 2
DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 30
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "--- ma verdict-trong-khuyen-nghi ---"
grep -n "verdict_direction" src/diamondx10/telegram.py src/diamondx10/live.py | head -4
echo "--- cho toi 25 phut cho tin tong hop ---"
for i in $(seq 1 50); do
  python3 -c "
import json,sys
try:
    d=json.load(open('decisions/ta-raw-post-state.json'))
    sys.exit(0 if d.get('last_stamp_by_symbol',{}).get('COMBINED') else 1)
except Exception:
    sys.exit(1)
" && { echo "combined posted"; break; }
  sleep 30
done
echo "--- state + mirror ---"
cat decisions/ta-raw-post-state.json 2>/dev/null || echo "state MISSING"
python3 - <<'PY' 2>&1
import json, os
for sym in ("XAUUSD", "EURUSD", "AUDUSD"):
    p = f"decisions/ta-sync/{sym}-latest.json"
    if os.path.exists(p):
        d = json.load(open(p))
        print(sym, d.get("stamp"), d.get("ta_signal"))
    else:
        print(sym, "MIRROR MISSING")
PY
echo "--- log engine ---"
grep -i "ta-combined\|ta-raw\|CANH BAO\|PROBE-FA" "$HOME/live-android-$STAMP.log" 2>/dev/null | tail -8
tail -5 "$HOME/live-android-$STAMP.log" 2>/dev/null
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "rule112c-$STAMP.txt"
UP "$LOG" "rule112b-$STAMP.txt"
UP "$LOG" "rule112a-$STAMP.txt"
true
