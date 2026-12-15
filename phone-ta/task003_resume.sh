#!/data/data/com.termux/files/usr/bin/bash
# Task 003 (2026-12-15): resume after a long silence.
# Task 002 (warm retry) was pushed at ~02:56 SGT but no agent
# log appeared by 07:46 SGT, so the agent loop was likely
# stopped (Termux session killed / phone slept) or its pull /
# upload path failed. By the time the loop runs again, the
# terminal+bridge left warm by the 02:41 round may be dead,
# which would make a pure warm retry meaningless. This task
# self-selects: if port 18812 is OPEN and terminal64 is alive,
# run the warm retry (task002_warm.sh); otherwise run the full
# cold path (debug_mt5.sh, v102 readiness wait + 600s initialize
# timeout), which kills leftovers and restarts cleanly. Both
# sub-scripts upload their own logs; this wrapper also uploads
# its log, and the agent loop uploads the agent log regardless.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-resume-$STAMP.log"

{
echo "===== DX10 MT5 RESUME $STAMP ====="
git log --oneline -2
date
termux-battery-status 2>/dev/null | grep -E 'percentage|plugged|status'

echo "--- warm state: processes + port 18812 ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb' | grep -v grep
PORT_OK=0
python3 - <<'PY'
import socket, sys
s = socket.socket(); s.settimeout(5)
try:
    s.connect(("127.0.0.1", 18812)); print("port 18812 OPEN"); sys.exit(0)
except Exception as e:
    print("port 18812 CLOSED:", e); sys.exit(1)
PY
[ $? -eq 0 ] && PORT_OK=1
TERM_OK=0
ps aux | grep -E 'terminal6[4]' | grep -v grep >/dev/null && TERM_OK=1
echo "PORT_OK=$PORT_OK TERM_OK=$TERM_OK"

if [ "$PORT_OK" = "1" ] && [ "$TERM_OK" = "1" ]; then
  echo "--- branch: WARM (bridge+terminal alive) -> task002_warm.sh ---"
  bash phone-ta/task002_warm.sh
  echo "task002 EXIT:$?"
else
  echo "--- branch: COLD (bridge/terminal not warm) -> debug_mt5.sh ---"
  bash phone-ta/debug_mt5.sh
  echo "debug_mt5 EXIT:$?"
fi
echo "===== END RESUME ====="
} 2>&1 | tee "$LOG"

echo "--- uploading resume log to GitHub ---"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/mt5-resume-$STAMP.txt" "mt5 resume $STAMP"
