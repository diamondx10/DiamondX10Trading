#!/data/data/com.termux/files/usr/bin/bash
# Task 127 (2026-12-19): sua vong lap Task 126 - ghi hash truoc, 1 agent_loop, xac nhan REST.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task127-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 127 $STAMP ==="
STATE="$HOME/dx10-agent-state"; mkdir -p "$STATE"
# Buoc 1: ghi hash cua autorun hien tai de pha vong lap chay lai
md5sum phone-ta/autorun.sh | cut -d' ' -f1 > "$STATE/autorun.hash"
echo "hash ghi: $(cat $STATE/autorun.hash)"
# Buoc 2: dung moi agent_loop, chi khoi dong lai 1 cai
pkill -f agent_loop.sh; sleep 3
setsid nohup bash phone-ta/agent_loop.sh > "$HOME/agent-loop-task127-$STAMP.log" 2>&1 &
sleep 15
echo "--- agent_loop ---"; pgrep -af agent_loop.sh || echo "agent_loop NOT RUNNING"
# Buoc 3: cho 1 vong loop de vao REST
sleep 330
echo "--- sau 1 vong ---"
[ -f "$STATE/resting" ] && echo "RESTING=1" || echo "RESTING=0"
ls -la "$STATE" | tail -6
echo "--- MT5 con chay? ---"
proot-distro login ubuntu -- bash -lc 'pgrep -af terminal6[4].exe || echo "terminal ABSENT"' 2>&1 | tail -3
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -8
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task127-$STAMP.txt" "task127 fix rest loop" || echo "upload failed"
true
