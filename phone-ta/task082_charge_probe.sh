#!/data/data/com.termux/files/usr/bin/bash
# Task 082 (2026-12-16, v193): do co che gioi han sac 85% —
# kiem sysfs charge_control, settings HyperOS, termux-api.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task082-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 082 charge limit probe $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task082 $2" || echo "upload failed: $2"; }
echo "--- pin ---"
termux-battery-status 2>/dev/null || echo "termux-api battery unavailable"
cat /sys/class/power_supply/battery/capacity 2>/dev/null || echo "capacity unreadable"
echo "--- sysfs charge control ---"
for f in charge_control_end_threshold charge_control_start_threshold charging_enabled input_suspend; do
  p="/sys/class/power_supply/battery/$f"
  if [ -e "$p" ]; then
    echo "$f exists value=$(cat "$p" 2>/dev/null) writable=$([ -w "$p" ] && echo yes || echo no)"
  else
    echo "$f MISSING"
  fi
done
ls /sys/class/power_supply/ 2>/dev/null
echo "--- settings charg ---"
settings list system 2>/dev/null | grep -i "charg\|battery" | head -10 || echo "settings cmd unavailable"
settings list global 2>/dev/null | grep -i "charg" | head -5 || true
echo "--- phien ban ---"
getprop ro.mi.os.version.name 2>/dev/null; getprop ro.build.version.release 2>/dev/null
echo "--- root ---"
which su 2>/dev/null || echo "no su"
id
echo "DONE=1"
UP "$LOG" "task082-$STAMP.txt"
true
