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
  # --- Che do nghi ngoai gio giao dich (chi dao ong chu 2026-12-19) ---
  # Active: Mon-Fri 11:50-24:00 + Tue-Sat 00:00-00:15 (gio may SGT).
  # Nghi: dung MT5/bridge de tiet kiem pin; thuc day bang boot_start + gan EA.
  DOW=$(date +%u); HM=$(date +%H%M)
  ACTIVE=0
  if [ "$DOW" -le 5 ] && [ "$HM" -ge 1150 ]; then ACTIVE=1; fi
  if [ "$DOW" -ge 2 ] && [ "$DOW" -le 6 ] && [ "$HM" -lt 0015 ]; then ACTIVE=1; fi
  if [ "$ACTIVE" = "1" ] && [ -f "$STATE/resting" ]; then
    echo "[$(date +%H:%M)] WAKE: het gio nghi, khoi dong lai he thong"
    rm -f "$STATE/resting"
    bash phone-ta/boot_start.sh >> "$STATE/wake-$(date +%Y%m%d-%H%M).log" 2>&1
    bash phone-ta/ea_attach_gui.sh >> "$STATE/wake-$(date +%Y%m%d-%H%M).log" 2>&1
    echo "[$(date +%H:%M)] WAKE done"
  elif [ "$ACTIVE" = "0" ] && [ ! -f "$STATE/resting" ]; then
    echo "[$(date +%H:%M)] REST: ngoai gio giao dich, dung MT5 tiet kiem pin"
    touch "$STATE/resting"
    pkill -f dx10_supervisor.sh; sleep 2
    proot-distro login ubuntu -- bash -lc 'pkill -f terminal6[4].exe; pkill -f bridge_server; sleep 2; echo stack stopped' >> "$STATE/rest-$(date +%Y%m%d-%H%M).log" 2>&1
    echo "[$(date +%H:%M)] REST done"
  fi
  sleep 300
done
