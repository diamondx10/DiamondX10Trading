#!/data/data/com.termux/files/usr/bin/bash
# DX10 phone agent loop: the VM<->phone channel via GitHub.
# Every 5 minutes: git pull; if phone-ta/autorun.sh changed since
# the last run, execute it (30-min cap), tee output, upload the
# output to debug-logs/. The VM side authors autorun.sh content
# and reads results from GitHub — ông chủ does not relay commands.
# Start once in a Termux session and keep the session open:
#   bash phone-ta/agent_loop.sh
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STATE="$HOME/dx10-agent-state"
mkdir -p "$STATE"
echo "DX10 agent loop up $(date). Checking GitHub every 5 min."
while true; do
  date +%s > "$STATE/agent-heartbeat"
  git pull --ff-only >/dev/null 2>&1
  HASH=$(md5sum phone-ta/autorun.sh 2>/dev/null | cut -d' ' -f1)
  LAST=$(cat "$STATE/autorun.hash" 2>/dev/null || echo none)
  if [ -n "$HASH" ] && [ "$HASH" != "$LAST" ]; then
    STAMP=$(date +%Y%m%d-%H%M)
    echo "[$STAMP] autorun changed ($HASH) — running"
    OUT="$STATE/agent-$STAMP.txt"
    { echo "===== DX10 AGENT RUN $STAMP ====="
      git log --oneline -3
      timeout 1800 bash phone-ta/autorun.sh
      echo "autorun EXIT:$?"
    } 2>&1 | tee "$OUT"
    python3 phone-ta/gh_upload.py "$OUT" "debug-logs/agent-$STAMP.txt" \
      "agent run $STAMP" || true
    echo "$HASH" > "$STATE/autorun.hash"
    echo "[$STAMP] done, output uploaded"
  fi
  sleep 300
done
