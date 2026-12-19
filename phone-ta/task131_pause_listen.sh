#!/data/data/com.termux/files/usr/bin/bash
# Task 131 (2026-12-19): tam dung telegram-listen 4 phut de VM doc chat_id qua getUpdates.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task131-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 131 $STAMP ==="
echo "--- telegram listen processes ---"
pgrep -af "telegram" | head -5
# Tim tien trinh nghe telegram cua engine va tam dung bang SIGSTOP 4 phut
PIDS=$(pgrep -f "telegram_listen|telegram-listen" )
echo "listen pids: $PIDS"
if [ -n "$PIDS" ]; then kill -STOP $PIDS; echo "STOPPED at $(date +%T)"; fi
sleep 240
if [ -n "$PIDS" ]; then kill -CONT $PIDS; echo "RESUMED at $(date +%T)"; fi
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task131-$STAMP.txt" "task131 pause telegram listen" || echo "upload failed"
true
