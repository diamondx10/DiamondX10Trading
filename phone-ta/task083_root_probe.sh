#!/data/data/com.termux/files/usr/bin/bash
# Task 083 (2026-12-16, v194): thu root that + khoa bao ve pin
# HyperOS — quyet duong gioi han sac 85%.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task083-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 083 root + battery protection $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task083 $2" || echo "upload failed: $2"; }
echo "--- su test ---"
timeout 15 su -c id 2>&1 || echo "su failed/timeout"
timeout 15 su -c "ls /sys/class/power_supply/" 2>&1 | head -5 || true
timeout 15 su -c "ls /sys/class/power_supply/battery/ | head -30" 2>&1 | head -32 || true
echo "--- settings keys ---"
settings list system 2>/dev/null | grep -i "protect\|optim\|charg\|battery" | head -15
settings list global 2>/dev/null | grep -i "protect\|optim\|charg" | head -10
settings list secure 2>/dev/null | grep -i "protect\|optim\|charg" | head -10
echo "--- miui props ---"
getprop | grep -i "miui\|hyperos\|battery" | head -10
echo "DONE=1"
UP "$LOG" "task083-$STAMP.txt"
true
