#!/data/data/com.termux/files/usr/bin/bash
# Task 129 (2026-12-19): chan doan SSH auth denied.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task129-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 129 $STAMP ==="
ls -la "$HOME/.ssh" 2>&1
cat "$HOME/.ssh/authorized_keys" 2>&1
echo "--- sshd config ---"
sshd -T 2>&1 | grep -iE "authorizedkeysfile|pubkeyauth|strictmodes|port |passwordauth" | head -10
echo "--- sua quyen + khoi dong lai sshd ---"
chmod 700 "$HOME/.ssh"; chmod 600 "$HOME/.ssh/authorized_keys"
KEY="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOHy2Vc1ne4ADbEz81+hl1syjP5pNZgu16BFEi0fXbqn hatch"
grep -qF "$KEY" "$HOME/.ssh/authorized_keys" || echo "$KEY" >> "$HOME/.ssh/authorized_keys"
pkill -x sshd; sleep 2
sshd -E "$HOME/sshd-task129.log"
sleep 3
pgrep -af sshd || echo "sshd NOT RUNNING"
echo "--- thu ket noi cuc bo ---"
python3 -c "import socket; s=socket.create_connection(('127.0.0.1',8022),5); print(s.recv(100)); s.close()" 2>&1
echo "--- log sshd ---"
tail -20 "$HOME/sshd-task129.log" 2>/dev/null
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task129-$STAMP.txt" "task129 ssh auth fix" || echo "upload failed"
true
