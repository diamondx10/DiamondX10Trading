#!/data/data/com.termux/files/usr/bin/bash
# Task 128 (2026-12-19): cai SSH server Termux cho Tailscale noi bo.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task128-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 128 $STAMP ==="
pkg install -y openssh 2>&1 | tail -3
mkdir -p "$HOME/.ssh"; chmod 700 "$HOME/.ssh"
KEY="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOHy2Vc1ne4ADbEz81+hl1syjP5pNZgu16BFEi0fXbqn hatch"
grep -qF "$KEY" "$HOME/.ssh/authorized_keys" 2>/dev/null || echo "$KEY" >> "$HOME/.ssh/authorized_keys"
chmod 600 "$HOME/.ssh/authorized_keys"
echo "authorized_keys OK"
pkill -x sshd; sleep 2
sshd
sleep 3
echo "--- sshd ---"; pgrep -af sshd || echo "sshd NOT RUNNING"
ss -tlnp 2>/dev/null | grep -E "8022|sshd" || netstat -tlnp 2>/dev/null | grep 8022 || echo "port check unavailable"
echo "whoami: $(whoami)"
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task128-$STAMP.txt" "task128 sshd setup" || echo "upload failed"
true
