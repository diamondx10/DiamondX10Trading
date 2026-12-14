#!/data/data/com.termux/files/usr/bin/bash
# Task 002 (2026-12-15): warm retry against the bridge/terminal
# left running by the 02:41 round. That round opened port 18812
# after ~455s but test-mt5 failed "result expired": the cold
# terminal launch + MQL compile outlived the 180s MT5 timeout
# and the 300s rpyc sync timeout (both raised in this push;
# phone_ta.py is read fresh, the running bridge keeps its old
# 180s until restarted — a warm terminal should initialize
# fast). Do NOT kill anything here: if the warm retry passes,
# backfill + backtest run in this same task; if it fails, the
# diagnostics below (bridge.log before/after, window tree,
# screenshot, late bridge.log re-dump) feed the next VM task.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-warm-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"

mt5log() {
  local L
  L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
  echo "--- MT5 log $L ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    print(open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")[-6000:])
except Exception as e:
    print("log read failed:", e)
PY
}

bridgelog() {
  echo "--- bridge.log ($1) ---"
  cat "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null | tail -60
}

screenshot() {
  proot-distro login ubuntu -- bash -lc 'DISPLAY=:55 import -window root /tmp/mt5screen.png 2>&1; ls -la /tmp/mt5screen.png; xwininfo -root -tree 2>/dev/null | head -30' | tail -35
  cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP.png" 2>/dev/null && echo screenshot-saved
}

{
echo "===== DX10 MT5 WARM RETRY $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'

echo "--- 1. warm state: processes + port 18812 ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
python3 - <<'PY'
import socket
s = socket.socket(); s.settimeout(5)
try:
    s.connect(("127.0.0.1", 18812)); print("port 18812 OPEN")
except Exception as e:
    print("port 18812 CLOSED:", e)
PY
bridgelog before
mt5log
echo "--- 2. screenshot (warm) ---"
screenshot

echo "--- 3. test-mt5 (warm) ---"
TEST_OUT=$(timeout 1600 python3 phone-ta/phone_ta.py --test-mt5)
TEST_EXIT=$?
echo "$TEST_OUT"
echo "test-mt5 EXIT:$TEST_EXIT"
case "$TEST_OUT" in *"MT5 bridge OK"*) TEST_EXIT=0;; *) TEST_EXIT=1;; esac
bridgelog after-test
mt5log
echo "--- 4. screenshot after test ---"
screenshot

if [ "$TEST_EXIT" = "0" ]; then
  echo "--- 5. backfill FTMO history ---"
  timeout 1200 python3 phone-ta/backfill_ftmo.py
  echo "backfill EXIT:$?"
  echo "--- 6. backtest XA-AW1 ---"
  timeout 1200 bash phone-ta/backtest-aw1.sh
  echo "backtest EXIT:$?"
else
  echo "--- warm test failed: waiting 180s, then re-dump ---"
  sleep 180
  bridgelog late
  mt5log
  echo "--- processes at end ---"
  ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
fi
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- uploading log to GitHub ---"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/mt5-warm-$STAMP.txt" "mt5 warm retry $STAMP"
python3 phone-ta/gh_upload.py "$HOME/mt5screen-$STAMP.png" "debug-logs/mt5screen-$STAMP.png" "mt5 screen warm $STAMP"
