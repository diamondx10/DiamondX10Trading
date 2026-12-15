#!/data/data/com.termux/files/usr/bin/bash
# Task 003 helper: dismiss the MT5 first-run account wizard on
# display :55 (modal dialog blocks python IPC -> initialize
# -10005 IPC timeout), then retry test-mt5 warm.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-wizard-$STAMP.txt"
{
echo "===== DX10 WIZARD DISMISS $STAMP ====="
git log --oneline -2
proot-distro login ubuntu -- bash -lc '
  command -v xdotool >/dev/null || (apt-get update -qq && apt-get install -y -qq xdotool)
  export DISPLAY=:55
  echo "windows:"; xdotool search --name "MetaTrader" getwindowname %@ 2>/dev/null
  xdotool mousemove 1085 700 click 1
  sleep 3
  import -window root /tmp/mt5screen.png && echo shot-ok
'
ROOTFS=""
for d in "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs" \
         "$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu"; do
  [ -d "$d" ] && ROOTFS="$d" && break
done
cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP.png" 2>/dev/null
echo "--- test-mt5 ---"
timeout 700 python3 phone-ta/phone_ta.py --test-mt5
echo "test-mt5 EXIT:$?"
echo "--- bridge.log tail ---"
cat "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null | tail -15
} 2>&1 | tee "$LOG"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/mt5-wizard-$STAMP.txt" "wizard dismiss $STAMP" || true
python3 phone-ta/gh_upload.py "$HOME/mt5screen-$STAMP.png" "debug-logs/mt5screen-$STAMP.png" "mt5 screen $STAMP" || true
