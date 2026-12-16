#!/data/data/com.termux/files/usr/bin/bash
# Task 086 (2026-12-16, v198): kiem toan pin — muc tieu hao,
# wakelock, cai dat bao ve pin HyperOS, tai CPU cua ngan xep DX10.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task086-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 086 battery audit $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task086 $2" || echo "upload failed: $2"; }
echo "--- termux-battery-status ---"
termux-battery-status 2>/dev/null || echo "termux-api battery unavailable"
echo "--- top CPU processes ---"
ps -A -o pid,pcpu,comm 2>/dev/null | sort -k2 -nr | head -15 || top -b -n 1 2>/dev/null | head -20
echo "--- DX10 stack processes ---"
ps -A -o pid,pcpu,comm 2>/dev/null | grep -iE "termux|python|wine|terminal|proot|mt5" | head -20 || true
echo "--- screen + radios settings ---"
for k in screen_off_timeout screen_brightness wifi_on bluetooth_on mobile_data; do
  echo "$k=$(settings get system $k 2>/dev/null || settings get global $k 2>/dev/null)"
done
echo "--- battery protection / charging settings keys ---"
for ns in system global secure; do
  settings list $ns 2>/dev/null | grep -iE "batt|charg|protect|optim" | head -20
done
echo "--- MIUI/HyperOS props ---"
getprop | grep -iE "batt|charg|miui|hyperos" | head -15
echo "--- thermal zones ---"
for z in /sys/class/thermal/thermal_zone*/temp; do
  [ -r "$z" ] && echo "$z=$(cat $z 2>/dev/null)"
done | head -8
echo "--- uptime + load ---"
uptime
echo "DONE=1"
UP "$LOG" "task086-$STAMP.txt"
true
