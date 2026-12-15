#!/data/data/com.termux/files/usr/bin/bash
# Live status uploader (muc 110): moi 15 phut tai len debug-logs
# phan cuoi decisions-log + android-live.log de VM theo doi
# khuyen nghi/khop lenh (change-only o phia VM). Chay nen.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
while true; do
  STAMP=$(date +%Y%m%d-%H%M)
  OUT="$HOME/live-status-$STAMP.txt"
  {
    echo "=== live status $STAMP $(date -u +%FT%TZ) ==="
    echo "--- processes ---"
    pgrep -af "live_android.py|telegram-listen|run-live" | head -10 || true
    echo "--- decisions log tail ---"
    tail -30 decisions/decisions-log.csv 2>/dev/null || echo "(no decisions log)"
    echo "--- android-live log tail ---"
    tail -30 logs/android-live.log 2>/dev/null || echo "(no android-live log)"
  } > "$OUT" 2>&1
  python3 phone-ta/gh_upload.py "$OUT" "debug-logs/live-status-$STAMP.txt" "live status $STAMP" >/dev/null 2>&1 || true
  rm -f "$OUT"
  sleep 900
done
