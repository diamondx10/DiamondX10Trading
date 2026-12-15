#!/data/data/com.termux/files/usr/bin/bash
# Task 025 (2026-12-15, v126): sample live FTMO spreads
# for probe symbols (ong chu asked 22:02 SGT). Samples
# symbol_info spread every 30s x21 (~10 min, US morning
# liquidity) for EURUSD/AUDUSD/USDJPY/EURGBP/XAUUSD,
# uploads spread-sample json. DONE=1 on upload.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/spread-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 025 spread sample $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task025 $2" || echo "upload failed: $2"; }
timeout -k 10 900 python3 phone-ta/spread_sample.py
if [ -f spread-sample.json ]; then
  UP spread-sample.json "spread-sample-$STAMP.json"
  echo "DONE=1"
else
  echo "DONE=0"
fi
UP "$LOG" "spread-$STAMP.txt"
