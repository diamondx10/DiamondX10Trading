#!/data/data/com.termux/files/usr/bin/bash
# Task 085 (2026-12-16, v197): sao luu truoc root.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
for i in $(seq 1 40); do
  ls "$HOME"/task084-*.log >/dev/null 2>&1 && grep -q "DONE=1" "$HOME"/task084-*.log 2>/dev/null && break
  sleep 30
done
bash phone-ta/task085_backup.sh
