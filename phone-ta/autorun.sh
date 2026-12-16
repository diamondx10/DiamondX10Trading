#!/data/data/com.termux/files/usr/bin/bash
# Task 086 (2026-12-16, v198): kiem toan pin.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
for i in $(seq 1 40); do
  ls "$HOME"/task085-*.log >/dev/null 2>&1 && grep -q "DONE=1" "$HOME"/task085-*.log 2>/dev/null && break
  sleep 30
done
bash phone-ta/task086_battery_audit.sh
