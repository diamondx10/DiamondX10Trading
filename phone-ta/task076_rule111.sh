#!/data/data/com.termux/files/usr/bin/bash
# Task 076 (2026-12-16, v182): nap Rule 111 — khoi dong lai
# engine voi code moi, kiem chung config + chu ky TA.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/rule111-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 076 Rule111 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task076 $2" || echo "upload failed: $2"; }
echo "--- dung engine cu ---"
pkill -f "live_android.py" 2>/dev/null; sleep 3
pkill -9 -f "live_android.py" 2>/dev/null; sleep 2
pgrep -f "live_android.py" >/dev/null && echo "engine STILL UP" || echo "engine stopped"
echo "--- khoi dong engine moi ---"
DX10_ARM_ORDERS=1 nohup python3 -u phone-ta/live_android.py > "$HOME/live-android-$STAMP.log" 2>&1 &
sleep 45
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "--- config zenith_signal_only ---"
grep -rn "zenith_signal_only" config.yaml phone-ta/config.yaml 2>/dev/null || echo "khong thay trong config.yaml (mac dinh code: true)"
echo "--- log engine dau ---"
tail -20 "$HOME/live-android-$STAMP.log" 2>/dev/null
sleep 60
echo "--- chu ky TA sau restart ---"
ls -t decisions/ 2>/dev/null | head -3
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "rule111-$STAMP.txt"
true
