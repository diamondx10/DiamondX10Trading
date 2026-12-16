#!/data/data/com.termux/files/usr/bin/bash
# Task 081 (2026-12-16, v192): tat phone_ta TA-only (dang gui TA
# len Zenith) — kill phone_ta + run.sh, xac minh engine song va
# chu ky ke tiep khong con tin TA rieng.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task081-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 081 tat phone_ta $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task081 $2" || echo "upload failed: $2"; }
echo "--- truoc ---"
ps -A 2>/dev/null | grep -E "phone_ta|run.sh|live_android|telegram-listen" | grep -v grep || true
for p in $(pgrep -f "phone_ta.py" 2>/dev/null); do echo "kill phone_ta $p"; kill "$p" 2>/dev/null || true; done
sleep 3
for p in $(pgrep -f "phone_ta.py" 2>/dev/null); do echo "kill -9 phone_ta $p"; kill -9 "$p" 2>/dev/null || true; done
for p in $(pgrep -f "bash run.sh" 2>/dev/null); do echo "kill run.sh $p"; kill "$p" 2>/dev/null || true; done
sleep 5
echo "--- sau ---"
ps -A 2>/dev/null | grep -E "phone_ta|run.sh|live_android|telegram-listen" | grep -v grep || true
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
pgrep -f "telegram-listen" >/dev/null && echo "listener alive" || echo "LISTENER DOWN"
pgrep -f "phone_ta.py" >/dev/null && echo "PHONE_TA STILL RUNNING" || echo "phone_ta stopped"
echo "--- khoa live ---"
cat decisions/android-node-mode.json 2>/dev/null || echo "mode file MISSING"
echo "--- cho 17 phut kiem chu ky ke tiep ---"
sleep 1020
pgrep -f "phone_ta.py" >/dev/null && echo "PHONE_TA RESPAWNED" || echo "phone_ta still stopped"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
python3 -c "
import json
d=json.load(open('decisions/ta-raw-post-state.json'))
print('COMBINED', d.get('last_stamp_by_symbol',{}).get('COMBINED'))
" 2>/dev/null || echo "combined state unreadable"
echo "DONE=1"
UP "$LOG" "task081-$STAMP.txt"
true
