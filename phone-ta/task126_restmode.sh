#!/data/data/com.termux/files/usr/bin/bash
# Task 126 (2026-12-19): nap agent_loop moi co che do nghi + kiem chung.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task126-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 126 $STAMP ==="
git pull --ff-only 2>&1 | tail -2
grep -c "Che do nghi" phone-ta/agent_loop.sh
echo "--- khoi dong lai agent_loop ---"
pkill -f agent_loop.sh; sleep 3
setsid nohup bash phone-ta/agent_loop.sh > "$HOME/agent-loop-task126-$STAMP.log" 2>&1 &
sleep 20
pgrep -af agent_loop.sh || echo "agent_loop NOT RUNNING"
sleep 330
echo "--- sau 1 vong loop ---"
ls -la "$HOME/dx10-agent-state/" | tail -6
[ -f "$HOME/dx10-agent-state/resting" ] && echo "RESTING=1" || echo "RESTING=0"
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -10
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task126-$STAMP.txt" "task126 rest mode load" || echo "upload failed"
true
