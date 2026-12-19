#!/data/data/com.termux/files/usr/bin/bash
# Task 130 (2026-12-19): khoi dong lai sshd.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task130-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 130 $STAMP ==="
pgrep -af sshd || echo "sshd was DOWN"
pkill -x sshd; sleep 2
sshd
sleep 3
pgrep -af sshd || echo "sshd NOT RUNNING"
python3 -c "import socket; s=socket.create_connection(('127.0.0.1',8022),5); print(s.recv(100)); s.close()" 2>&1
termux-battery-status 2>/dev/null | grep -E "percentage|plugged"
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task130-$STAMP.txt" "task130 sshd restart" || echo "upload failed"
true
