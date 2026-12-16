#!/data/data/com.termux/files/usr/bin/bash
# Task 082 (2026-12-16, v193): do co che gioi han sac 85%.
# Cho Task 081 xong truoc de khong chong cheo.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
for i in $(seq 1 40); do
  ls "$HOME"/task081-*.log >/dev/null 2>&1 && grep -q "DONE=1" "$HOME"/task081-*.log 2>/dev/null && break
  sleep 30
done
bash phone-ta/task082_charge_probe.sh
