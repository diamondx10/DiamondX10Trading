#!/data/data/com.termux/files/usr/bin/bash
# Task 029 (2026-12-16, v130): khoi dong lai engine voi cong
# moi cua muc 110(e): tran lo ngay probe 10 USD + cong trong-
# ngay 05:45 SGT (Phu chot 2026-12-16, lot giu 0.01).
# Cach phong lai nhu Task 027 (python3 -u truc tiep, detached).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/live-restart-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 029 restart live $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task029 $2" || echo "upload failed: $2"; }
echo "--- dung engine cu ---"
pkill -f "live_android.py" 2>/dev/null || true
pkill -f "telegram-listen" 2>/dev/null || true
sleep 5
pgrep -af "live_android.py" || echo "engine cu da dung"
echo "--- phong lai armed ---"
setsid env DX10_ARM_ORDERS=1 python3 -u phone-ta/live_android.py > "logs/run-live-v130-$STAMP.log" 2>&1 < /dev/null &
echo "engine pid $!"
pkill -f "live_status_upload.sh" 2>/dev/null || true
setsid bash phone-ta/live_status_upload.sh > logs/live-status-upload.log 2>&1 < /dev/null &
echo "uploader relaunched"
sleep 180
echo "--- verify ---"
ALIVE=0; pgrep -f "live_android.py" >/dev/null && ALIVE=1
echo "live_android alive: $ALIVE"
grep -n "daily_loss_cap\|intraday_flat" config.yaml 2>/dev/null || echo "(config chua co khoa moi?)"
tail -30 "logs/run-live-v130-$STAMP.log" 2>/dev/null || true
tail -20 logs/android-live.log 2>/dev/null || true
ARMED=0; grep -q "ARMED MODE" "logs/run-live-v130-$STAMP.log" 2>/dev/null && ARMED=1
echo "armed marker: $ARMED"
if [ "$ALIVE" = "1" ] && [ "$ARMED" = "1" ]; then echo "DONE=1"; else echo "DONE=0"; fi
UP "$LOG" "live-restart-$STAMP.txt"
true
