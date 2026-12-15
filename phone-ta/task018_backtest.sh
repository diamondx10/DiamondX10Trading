#!/data/data/com.termux/files/usr/bin/bash
# Task 018 (2026-12-15, v119): XA-AW1 FTMO-feed backtest,
# chunk 2 of 4. Task 017 (agent-20261215-1804, autorun
# EXIT:0, DONE=0 BRIDGE_OK=1 BACKFILL_OK=1 BACKTEST_OK=0
# TZ_OK=1 AUTH=1 t+697s) closed the data path: warm
# test-mt5 "MT5 bridge OK: 300 M15 bars, 1200 H1 bars;
# last closed M15 2026-12-15 09:45:00+00:00 UTC close
# 3703.79", backfill EXIT:0 t+41s (BACKFILL SUMMARY
# total_bars=88241 failed_chunks=0; M15 69972 bars
# 2024-01-01..2026-12-15, H1 17505, D1 764), port 18812
# OPEN at S0 and end, battery 100% PLUGGED_AC FULL, final
# screenshot MT5 logged in (Market Watch 12:16:10,
# Balance/Equity/Free Margin 10000.00 USD). The backtest
# itself timed out: Stage 4 started t+43s with a 650s
# timeout and hit EXIT:124 at t+693s after finishing
# 2024-01..2024-06 (2024-07 started, no result). That is
# ~106s/month on the phone, so 35 months need ~3700s --
# more than the 650s stage timeout AND more than the
# agent_loop 1800s autorun cap. The 6 finished months
# (backtest-aw1-20261215-1804.txt) total 24 trades,
# 13 wins / 11 losses, +360.66 USD at desk 2500
# (= +9.62R at 37.5 USD/trade); no month failed, no
# traceback -- the engine and tzdata path are healthy,
# only the budget was wrong.
# Task 018 runs the backtest in month chunks across
# autorun rounds, uploading the cumulative chunk log
# after EVERY month so a timeout can never lose finished
# months again. Chunk 2 = 2024-07..2025-06 (12 months).
# Remaining after this chunk: 2025-07..2026-06 (chunk 3)
# and 2026-07..2026-11 (chunk 4), pushed by the watch
# job as Tasks 019/020. The backtest reads only
# data/history.db, so it proceeds even if the warm
# bridge test is slow; the coverage gate (M15 >= 69000
# bars) is the hard precondition. DONE stays 0 until
# the watch job aggregates all 35 months.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/mt5-stack-$STAMP.log"
SUPLOG="$HOME/mt5-supervisor-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
START=$(date +%s)
DONE=0
AUTH=0
BRIDGE_OK=0
COVERAGE_OK=0
CHUNK_OK=0
CHUNK_MONTHS="2024-07 2024-08 2024-09 2024-10 2024-11 2024-12 2025-01 2025-02 2025-03 2025-04 2025-05 2025-06"
PARTLOG="backtest-aw1-part2-$STAMP.log"
PARTREMOTE="debug-logs/backtest-aw1-$STAMP-p2.txt"
MONTH_TMP="backtest-month-tmp.log"
MONTHS_OK=0
MONTHS_FAILED=0
FAILED_LIST=""
DEFERRED_LIST=""

elapsed() { echo $(( $(date +%s) - START )); }

upload() { # localfile remotepath msg
  [ -f "$1" ] && timeout -k 10 180 python3 phone-ta/gh_upload.py "$1" "$2" "$3" \
    && echo "uploaded $2" || echo "upload skipped/failed: $1"
}

shot() { # tag
  echo "--- screenshot $1 (t+$(elapsed)s) ---"
  rm -f "$ROOTFS/tmp/mt5screen.png"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc \
    'DISPLAY=:55 import -window root /tmp/mt5screen.png; echo import-exit:$?; ls -la /tmp/mt5screen.png'
  if [ -f "$ROOTFS/tmp/mt5screen.png" ]; then
    cp "$ROOTFS/tmp/mt5screen.png" "$HOME/mt5screen-$STAMP-$1.png" \
      && echo "screenshot $1 saved (fresh)" \
      && upload "$HOME/mt5screen-$STAMP-$1.png" "debug-logs/mt5screen-$STAMP-$1.png" "mt5 screen $1 $STAMP"
  else
    echo "screenshot $1 FAILED: no png produced (X display down?)"
  fi
}

bridgelog() {
  echo "--- bridge.log ($1) ---"
  tail -30 "$ROOTFS/root/.mt5/drive_c/bridge.log" 2>/dev/null
  echo "--- supervisor log tail ($1) ---"
  tail -20 "$SUPLOG" 2>/dev/null || echo "no supervisor log yet"
}

mt5log_full() {
  local L
  L=$(ls -t "$MT5DIR/logs" 2>/dev/null | head -1)
  echo "--- MT5 log $L (FULL, cap 12000 chars) ---"
  python3 - "$MT5DIR/logs/$L" <<'PY'
import sys
try:
    txt = open(sys.argv[1], "rb").read().decode("utf-16-le", "replace")
    print(txt[-12000:])
    print("--- Network/authorized/failed lines ---")
    hits = [ln for ln in txt.splitlines()
            if any(k in ln for k in ("Network", "authorized", "failed",
                                     "Authorization", "login"))]
    print("\n".join(hits[-30:]) if hits else "(none)")
except Exception as e:
    print("log read failed:", e)
PY
}

coverage() { # label -- sets COVERAGE_OK when M15 >= 69000
  echo "--- history.db coverage ($1) ---"
  COV_OUT=$(python3 - <<'PY'
import os, sqlite3
from datetime import datetime, timezone
db = "data/history.db"
if not os.path.exists(db):
    print("history.db: MISSING")
else:
    con = sqlite3.connect(db)
    for tf in ("M15", "H1", "D1"):
        cnt, lo, hi = con.execute(
            "SELECT COUNT(*), MIN(time), MAX(time) FROM bars "
            "WHERE symbol='XAUUSD' AND timeframe=?", (tf,)).fetchone()
        def iso(e):
            return datetime.fromtimestamp(
                e, tz=timezone.utc).strftime("%Y-%m-%d") if e else "-"
        print(f"XAUUSD {tf}: {cnt} bar ({iso(lo)}..{iso(hi)})")
        if tf == "M15":
            print(f"M15_COUNT={cnt}")
    con.close()
PY
)
  echo "$COV_OUT"
  M15N=$(echo "$COV_OUT" | sed -n 's/^M15_COUNT=//p')
  if [ -n "$M15N" ] && [ "$M15N" -ge 69000 ] 2>/dev/null; then
    COVERAGE_OK=1
  else
    COVERAGE_OK=0
  fi
  echo "COVERAGE_OK=$COVERAGE_OK (M15=${M15N:-none}, gate >=69000)"
}

port_open() {
  python3 - <<'PY'
import socket, sys
s = socket.socket(); s.settimeout(3)
try:
    s.connect(("127.0.0.1", 18812)); s.close(); sys.exit(0)
except Exception:
    sys.exit(1)
PY
}

journal_auth_now() {
  python3 - "$MT5DIR" <<'PY'
import glob, os, sys
files = sorted(glob.glob(sys.argv[1] + "/logs/*.log"),
               key=os.path.getmtime)
if not files:
    print("journal: no log files"); sys.exit(1)
txt = open(files[-1], "rb").read().decode("utf-16-le", "replace")
seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
net = [ln.strip() for ln in seg.splitlines() if "Network" in ln]
print(f"journal segment: {len(seg)} chars, network_lines={len(net)}")
for ln in net[-5:]:
    print("  ", ln[:200])
sys.exit(0 if "authorized" in seg.lower() else 1)
PY
  if [ $? -eq 0 ]; then AUTH=1; else AUTH=0; fi
  echo "journal_auth_now AUTH=$AUTH (t+$(elapsed)s)"
}

run_test() { # timeout seconds -- sets BRIDGE_OK
  echo "--- test-mt5 (timeout $1, t+$(elapsed)s) ---"
  TEST_OUT=$(timeout -k 10 "$1" python3 phone-ta/phone_ta.py --test-mt5 2>&1)
  echo "$TEST_OUT"
  case "$TEST_OUT" in
    *"MT5 bridge OK"*) BRIDGE_OK=1; AUTH=1; echo "test-mt5 OK";;
    *) echo "test-mt5 FAILED (backtest can still run from history.db)";;
  esac
}

{
echo "===== DX10 MT5 BACKTEST TASK 018 $STAMP ====="
git log --oneline -3 2>/dev/null
date
termux-battery-status 2>/dev/null | head -20
echo "--- processes (S0) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
if port_open; then echo "port 18812 OPEN at S0"; else echo "port 18812 CLOSED at S0"; fi
bridgelog S0
mt5log_full
journal_auth_now
coverage S0
shot s0
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (S0)"

echo "===== STAGE 1: warm test-mt5 (t+$(elapsed)s) ====="
if port_open; then
  run_test 420
else
  echo "port 18812 closed at stage 1: warm test skipped"
fi
bridgelog stage1
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1-test)"

if [ "$COVERAGE_OK" = "1" ]; then
  echo "===== STAGE 2: backtest chunk 2 (2024-07..2025-06) (t+$(elapsed)s) ====="
  {
    echo "DiamondX10 XA-AW1 backtest - chunk 2 (2024-07..2025-06), Task 018 $STAMP"
    echo "Nguon: FTMO MT5 qua bridge dien thoai - data/history.db"
    echo "Rule: XA-AW1 - SMA 12/34, RSI mua 50-70 / ban 30-50, ADX>=35, ATR%>=0.0003, loc H1 BAT, 3 rule D1, cong khung gio thuc (2 rule hour_window neo mui gio), SL 3.0xATR, TP 2.5xSL, max hold 72, trailing TAT"
    echo "Config: config.aw1.yaml qua --config - von desk mo phong 2500 - risk 1.5 phan tram = 37.5 USD/lenh - R = P&L / 37.5"
    echo "Chunk 1 (2024-01..2024-06) is in debug-logs/backtest-aw1-20261215-1804.txt"
  } > "$PARTLOG"
  upload "$PARTLOG" "$PARTREMOTE" "backtest XA-AW1 chunk2 $STAMP (start)"
  for ym in $CHUNK_MONTHS; do
    if [ "$(elapsed)" -gt 1400 ]; then
      DEFERRED_LIST="$DEFERRED_LIST $ym"
      echo "month $ym DEFERRED: elapsed $(elapsed)s > 1400s budget guard"
      continue
    fi
    MSTART=$(elapsed)
    echo "--- month $ym start (t+${MSTART}s) ---"
    rm -f "$MONTH_TMP"
    DX10_BACKTEST_MONTHS="$ym" DX10_AW1_LOG="$MONTH_TMP" \
      timeout -k 10 300 bash phone-ta/backtest-aw1.sh 2>&1 | tail -5
    M_EXIT=${PIPESTATUS[0]}
    MDUR=$(( $(elapsed) - MSTART ))
    echo "month $ym EXIT:$M_EXIT dur=${MDUR}s (t+$(elapsed)s)"
    if [ -f "$MONTH_TMP" ]; then
      # Append only the month section (from its ==== header)
      # so the cumulative log stays one section per month.
      awk '/^==== [0-9][0-9][0-9][0-9]-[0-9][0-9] ====$/{p=1} p' \
        "$MONTH_TMP" >> "$PARTLOG"
      grep -E "PREFLIGHT" "$MONTH_TMP" | head -4
    else
      echo "MONTH FAILED: $ym (no month log produced, exit $M_EXIT)" >> "$PARTLOG"
    fi
    if [ "$M_EXIT" = "0" ]; then
      MONTHS_OK=$((MONTHS_OK + 1))
    else
      MONTHS_FAILED=$((MONTHS_FAILED + 1))
      FAILED_LIST="$FAILED_LIST $ym"
      echo "MONTH FAILED: $ym (exit $M_EXIT)" >> "$PARTLOG"
    fi
    echo "CHUNK PROGRESS: ok=$MONTHS_OK failed=$MONTHS_FAILED deferred=${DEFERRED_LIST:-none} (t+$(elapsed)s)" >> "$PARTLOG"
    upload "$PARTLOG" "$PARTREMOTE" "backtest XA-AW1 chunk2 $STAMP (after $ym)"
    upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (after $ym)"
  done
  echo "BACKTEST CHUNK SUMMARY: chunk=2 months_ok=$MONTHS_OK months_failed=$MONTHS_FAILED failed_months=${FAILED_LIST:-none} deferred_months=${DEFERRED_LIST:-none}" >> "$PARTLOG"
  upload "$PARTLOG" "$PARTREMOTE" "backtest XA-AW1 chunk2 $STAMP (final)"
  if [ "$MONTHS_FAILED" = "0" ] && [ -z "$DEFERRED_LIST" ]; then
    CHUNK_OK=1
  fi
  echo "--- chunk log tail ---"
  tail -40 "$PARTLOG" 2>/dev/null
else
  echo "backtest chunk SKIPPED: COVERAGE_OK=0 (history.db incomplete; needs backfill task)"
fi

echo "===== FINAL STATE ====="
echo "DONE=$DONE CHUNK_OK=$CHUNK_OK BRIDGE_OK=$BRIDGE_OK COVERAGE_OK=$COVERAGE_OK AUTH=$AUTH months_ok=$MONTHS_OK months_failed=$MONTHS_FAILED failed=${FAILED_LIST:-none} deferred=${DEFERRED_LIST:-none} (t+$(elapsed)s)"
if port_open; then echo "port 18812 OPEN at end"; else echo "port 18812 CLOSED at end"; fi
coverage final
mt5log_full
bridgelog final
shot final
echo "--- processes at end (supervisor left running) ---"
ps aux | grep -E 'terminal64|wineserver|bridge_server|Xvfb|phone_ta' | grep -v grep
echo "===== END ====="
} 2>&1 | tee "$LOG"

echo "--- final upload ---"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP"
upload "$PARTLOG" "$PARTREMOTE" "backtest XA-AW1 chunk2 $STAMP (final)"
