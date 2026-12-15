#!/data/data/com.termux/files/usr/bin/bash
# Task 017 (2026-12-15, v118): finish what Task 016 proved
# possible. Bridge + login are SOLVED; the remaining work is
# data: backfill FTMO history, then the XA-AW1 backtest.
# Task 016 evidence (agent-20261215-1718, autorun EXIT:0,
# DONE=1 AUTH=1 SCAN_FTMO=1 t+617s): warm stack was already
# authorized (09:04:03Z/09:04:17Z, synchronized 167 symbols);
# cold /config restart re-authorized 09:27:45Z/09:27:58Z,
# synchronized 09:28:01Z; second test-mt5 printed "MT5 bridge
# OK: 300 M15 bars, 1200 H1 bars; last closed M15 2026-12-15
# 08:45:00+00:00 UTC close 3699.13" (t+378s). Port 18812 OPEN
# at S0 and end; battery 100% PLUGGED_AC FULL; final
# screenshot: MT5 logged in, Market Watch live 11:29:10,
# Balance 10000.00 USD. BUT success_path then failed twice:
# (1) backfill EXIT:1 (t+590s): copy_rates_range returned None
# for XAUUSD M15 [1704067200, 1719619200): (-1, 'Terminal:
# Call failed') on chunk 1 -- fresh terminal had not
# downloaded deep history, and the old code aborted the whole
# backfill on the first None. (2) backtest EXIT:0 was a false
# success: all 35 months crashed at import with
# ZoneInfoNotFoundError 'America/New_York' (ModuleNotFoundError:
# No module named 'tzdata') via long_break_flat, and the old
# script swallowed month failures with || true.
# Task 017 fixes (same push): backfill_ftmo.py per-timeframe
# chunks (M15 30d/H1 90d/D1 365d), range-None retry with
# history warming, copy_rates_from_pos paging fallback,
# per-chunk failure isolation, PROBE block, exit 1 when any
# chunk failed; backtest-aw1.sh tzdata preflight (pip install
# + recheck, abort exit 2), coverage preflight, per-month
# failure counting with BACKTEST SUMMARY and exit 1 on any
# failed month. This task keeps the WARM authorized stack (no
# cold restart unless warm test-mt5 fails twice), installs
# tzdata first, then backfill (dynamic timeout), then
# backtest if budget allows. DONE=1 only when bridge OK +
# backfill EXIT 0 + backtest EXIT 0 with months_failed=0.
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
BACKFILL_OK=0
BACKTEST_OK=0
TZ_OK=0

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

coverage() { # label
  echo "--- history.db coverage ($1) ---"
  python3 - <<'PY'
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
    con.close()
PY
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

tz_check() {
  python3 -c 'from zoneinfo import ZoneInfo; ZoneInfo("America/New_York"); ZoneInfo("Asia/Ho_Chi_Minh"); print("ZoneInfo OK")' 2>&1
}

journal_auth_now() {
  # AUTH=1 iff the CURRENT terminal segment (after the last
  # "MetaTrader 5 x64 build" line) contains an authorized line.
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
    *) echo "test-mt5 FAILED";;
  esac
}

wait_auth_fresh() { # seconds -- authorized in a NEW segment only
  # Task 016 lesson: wait_auth matched the OLD segment's
  # authorized line at t+76s (false positive). Record the
  # current segment identity first; require a different
  # segment (new terminal start) carrying authorized.
  MARKER=$(python3 - "$MT5DIR" <<'PY'
import glob, os, sys
files = sorted(glob.glob(sys.argv[1] + "/logs/*.log"),
               key=os.path.getmtime)
if not files:
    print("none"); sys.exit(0)
txt = open(files[-1], "rb").read().decode("utf-16-le", "replace")
seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
print(seg.splitlines()[0][:120] if seg else "none")
PY
)
  echo "wait_auth_fresh marker segment: $MARKER"
  python3 - "$MT5DIR" "$1" "$MARKER" <<'PY'
import glob, os, sys, time
mt5dir, budget, marker = sys.argv[1], int(sys.argv[2]), sys.argv[3]
t0 = time.time()
while time.time() - t0 < budget:
    files = sorted(glob.glob(mt5dir + "/logs/*.log"),
                   key=os.path.getmtime)
    txt = ""
    if files:
        try:
            txt = open(files[-1], "rb").read().decode(
                "utf-16-le", "replace")
        except Exception:
            txt = ""
    seg = txt[txt.rfind("MetaTrader 5 x64 build"):]
    first = seg.splitlines()[0][:120] if seg else ""
    fresh = bool(seg) and first != marker
    auth = "authorized" in seg.lower()
    net = [ln for ln in seg.splitlines() if "Network" in ln]
    print(f"fresh-auth wait t+{time.time()-t0:.0f}s fresh={fresh} "
          f"authorized={auth} network_lines={len(net)}", flush=True)
    if net:
        print("last Network line:", net[-1].strip()[:200], flush=True)
    if fresh and auth:
        print("AUTHORIZED in fresh journal segment"); sys.exit(0)
    time.sleep(15)
print("fresh-auth wait timed out after %ds" % budget)
sys.exit(1)
PY
  if [ $? -eq 0 ]; then AUTH=1; else AUTH=0; fi
  echo "wait_auth_fresh result AUTH=$AUTH (t+$(elapsed)s)"
}

cold_restart() {
  echo "--- cold restart (fallback): terminal /config login, bridge after MCP journal line ---"
  python3 - "$ROOTFS" <<'PY'
import json, sys
rootfs = sys.argv[1]
cfg = json.load(open("phone-ta/config.json"))
login = cfg.get("mt5_login"); server = cfg.get("mt5_server", "FTMO-Server")
pwd = str(cfg.get("mt5_password", ""))
ini = rootfs + "/root/.mt5/drive_c/dx10-start.ini"
with open(ini, "w") as f:
    f.write("[Common]\nLogin=%s\nPassword=%s\nServer=%s\n" % (login, pwd, server))
print("ini written: login", login, "server", server, "password_len", len(pwd))
PY
  timeout -k 5 30 proot-distro login ubuntu -- bash -lc 'export WINEPREFIX=/root/.mt5; wineserver -k' 2>&1
  pkill -9 -x wineserver; sleep 3
  pkill -9 -f 'terminal6[4].exe'; pkill -9 -f 'bridge_serve[r].py'; pkill -9 -f 'dx10-superviso[r]'; sleep 2
  rm -rf "$ROOTFS/root/.mt5/.wineserver" 2>/dev/null
  rm -rf "$ROOTFS/tmp/.wine-0" "$ROOTFS/tmp/.wine-1000" 2>/dev/null
  echo "wineserver sockets cleared"
  ps aux | grep -E 'wineserver|terminal64|bridge_server' | grep -v grep || echo "wine stack clear"
  cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo bridge-copied
  cat > "$ROOTFS/root/dx10-supervisor.sh" <<'SUP'
#!/bin/bash
export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55
export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so
MT5LOGS="/root/.mt5/drive_c/Program Files/MetaTrader 5/logs"
echo "supervisor start $(date -u +%FT%TZ)"
wine "/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe" /portable /config:C:\dx10-start.ini &
echo "terminal wine pid $!"
echo "--- waiting for terminal MCP journal line (<=240s) ---"
MCP_OK=0
for i in $(seq 1 48); do
  L=$(ls -t "$MT5LOGS" 2>/dev/null | head -1)
  if [ -n "$L" ] && python3 -c "
import sys
txt = open(sys.argv[1], 'rb').read().decode('utf-16-le', 'replace')
seg = txt[txt.rfind('MetaTrader 5 x64 build'):]
sys.exit(0 if 'MCP' in seg else 1)
" "$MT5LOGS/$L" 2>/dev/null; then
    echo "MCP journal line seen after $((i*5))s (log $L)"; MCP_OK=1; break
  fi
  sleep 5
done
[ "$MCP_OK" = "1" ] || echo "MCP journal line NOT seen in 240s; starting bridge anyway"
sleep 15
echo "--- same-session attach check ---"
WINEDEBUG=+server timeout 60 wine cmd /c echo SAME-SESSION-ATTACH-OK 2>&1 | tail -10
echo "same-session attach EXIT:${PIPESTATUS[0]}"
echo "--- bridge start (same session, terminal warm) ---"
wine python -u "C:\bridge_server.py" &
BPID=$!
echo "bridge wine pid $BPID"
wait $BPID
echo "bridge exited $? at $(date -u +%FT%TZ)"
SUP
  echo "supervisor written"
  nohup proot-distro login ubuntu -- bash -lc 'bash /root/dx10-supervisor.sh' >> "$SUPLOG" 2>&1 &
  echo "supervisor session pid: $!"
  python3 - "$SUPLOG" <<'PY'
import socket, sys, time
suplog = sys.argv[1]; t0 = time.time()
while time.time() - t0 < 420:
    s = socket.socket(); s.settimeout(3)
    try:
        s.connect(("127.0.0.1", 18812)); s.close()
        print(f"port 18812 OPEN after ~{time.time()-t0:.0f}s"); sys.exit(0)
    except Exception:
        pass
    try:
        tail = open(suplog, "rb").read()[-4000:].decode("utf-8", "replace")
    except Exception:
        tail = ""
    if "cannot connect to it" in tail:
        print(f"FAIL-FAST: wineserver-connect error at t+{time.time()-t0:.0f}s"); sys.exit(2)
    if "bridge exited" in tail:
        print(f"FAIL-FAST: bridge exited at t+{time.time()-t0:.0f}s"); sys.exit(3)
    print(f"wait port t+{time.time()-t0:.0f}s closed", flush=True)
    time.sleep(15)
print("port 18812 not open after 420s"); sys.exit(1)
PY
  echo "port wait EXIT:$? (t+$(elapsed)s)"
  tail -20 "$SUPLOG" 2>/dev/null
  rm -f "$ROOTFS/root/.mt5/drive_c/dx10-start.ini" && echo ini-deleted
}

{
echo "===== DX10 MT5 BACKFILL TASK 017 $STAMP ====="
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
echo "--- tz check (S0) ---"
tz_check
shot s0
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (S0)"

echo "===== STAGE 1: tzdata (t+$(elapsed)s) ====="
if tz_check > /dev/null 2>&1; then
  TZ_OK=1; echo "tzdata already OK"
else
  echo "tzdata missing: pip install tzdata (timeout 240)"
  timeout -k 10 240 python3 -m pip install --quiet tzdata 2>&1 | tail -5
  echo "pip install EXIT:${PIPESTATUS[0]}"
  if tz_check > /dev/null 2>&1; then TZ_OK=1; fi
fi
echo "TZ_OK=$TZ_OK"
PYTHONPATH=src python3 -c 'import diamondx10.long_break_flat; from zoneinfo import ZoneInfo; ZoneInfo("Asia/Ho_Chi_Minh"); print("IMPORT OK: long_break_flat + ZoneInfo")' 2>&1 | tail -5
echo "import smoke EXIT:${PIPESTATUS[0]}"
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage1-tz)"

echo "===== STAGE 2: warm test-mt5 (t+$(elapsed)s) ====="
if port_open; then
  run_test 420
  if [ "$BRIDGE_OK" = "0" ]; then
    echo "warm test failed once; retry after 20s (bridge initialize cycles can take minutes)"
    sleep 20
    run_test 420
  fi
else
  echo "port 18812 closed at stage 2: warm test skipped"
fi
bridgelog stage2
if [ "$BRIDGE_OK" = "0" ] && [ "$(elapsed)" -lt 900 ]; then
  echo "warm path failed: cold restart fallback with fresh-segment auth detection"
  cold_restart
  wait_auth_fresh 600
  if [ "$AUTH" = "1" ]; then
    run_test 420
  else
    echo "cold restart did not authorize in a fresh segment; test skipped"
  fi
  bridgelog stage2-cold
fi
upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (stage2-test)"

if [ "$BRIDGE_OK" = "1" ]; then
  echo "===== STAGE 3: backfill FTMO history (t+$(elapsed)s) ====="
  REMAIN=$((1750 - $(elapsed)))
  BF_TIMEOUT=$((REMAIN - 650))
  if [ "$BF_TIMEOUT" -gt 1200 ]; then BF_TIMEOUT=1200; fi
  if [ "$BF_TIMEOUT" -lt 300 ]; then BF_TIMEOUT=300; fi
  echo "backfill timeout ${BF_TIMEOUT}s (remain ${REMAIN}s)"
  timeout -k 10 "$BF_TIMEOUT" python3 phone-ta/backfill_ftmo.py 2>&1 | tail -60
  BF_EXIT=${PIPESTATUS[0]}
  echo "backfill EXIT:$BF_EXIT (t+$(elapsed)s)"
  if [ "$BF_EXIT" = "0" ]; then BACKFILL_OK=1; fi
  coverage post-backfill
  upload "$LOG" "debug-logs/mt5-stack-$STAMP.txt" "mt5 stack $STAMP (post-backfill)"
else
  echo "backfill SKIPPED: BRIDGE_OK=0"
fi

if [ "$BACKFILL_OK" = "1" ]; then
  if [ "$(elapsed)" -lt 1050 ]; then
    echo "===== STAGE 4: backtest XA-AW1 (t+$(elapsed)s) ====="
    timeout -k 10 650 bash phone-ta/backtest-aw1.sh 2>&1 | tail -25
    BT_EXIT=${PIPESTATUS[0]}
    echo "backtest EXIT:$BT_EXIT (t+$(elapsed)s)"
    echo "--- backtest log tail ---"
    tail -80 backtest-xauusd-aw1-ftmo.log 2>/dev/null
    grep -E "BACKTEST SUMMARY|PREFLIGHT" backtest-xauusd-aw1-ftmo.log 2>/dev/null
    upload "backtest-xauusd-aw1-ftmo.log" "debug-logs/backtest-aw1-$STAMP.txt" "backtest XA-AW1 $STAMP"
    if [ "$BT_EXIT" = "0" ]; then BACKTEST_OK=1; fi
  else
    echo "backtest DEFERRED to next task: elapsed $(elapsed)s >= 1050s budget gate (backfill done, bridge OK)"
  fi
else
  echo "backtest SKIPPED: BACKFILL_OK=0"
fi

if [ "$BRIDGE_OK" = "1" ] && [ "$BACKFILL_OK" = "1" ] && [ "$BACKTEST_OK" = "1" ]; then
  DONE=1
fi
echo "===== FINAL STATE ====="
echo "DONE=$DONE BRIDGE_OK=$BRIDGE_OK BACKFILL_OK=$BACKFILL_OK BACKTEST_OK=$BACKTEST_OK TZ_OK=$TZ_OK AUTH=$AUTH (t+$(elapsed)s)"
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
