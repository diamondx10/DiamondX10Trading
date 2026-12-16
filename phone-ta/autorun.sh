#!/data/data/com.termux/files/usr/bin/bash
# Task 084 (2026-12-16, v195): doc build fingerprint cho root.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
for i in $(seq 1 40); do
  ls "$HOME"/task083-*.log >/dev/null 2>&1 && grep -q "DONE=1" "$HOME"/task083-*.log 2>/dev/null && break
  sleep 30
done
bash phone-ta/task084_buildinfo.sh
