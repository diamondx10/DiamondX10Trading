#!/data/data/com.termux/files/usr/bin/bash
# DiamondX10 - Backtest XA-AW1 tren du lieu FTMO (Android/Termux),
# 35 thang 01/2024-11/2026. Ban Android cua backtest-xauusd-aw1-ftmo.bat.
# Muc dich: XAC NHAN XA-AW1 tren feed FTMO TRUOC KHI tin dung - so
# Dukascopy chua du. XA-AW1 = SMA 12/34 + RSI 50-70 / 30-50 + ADX>=35
# + ATR%>=0.0003 + loc H1 + 3 rule D1 + 2 cong khung gio thuc
# + SL 3.0xATR + TP 2.5xSL + max hold 72 + trailing TAT.
# Tham so nam trong config.aw1.yaml (doc bang --config), KHONG dung
# config.yaml live. Nguon du lieu: FTMO MT5 qua bridge dien thoai,
# da backfill vao data/history.db (chay phone-ta/backfill_ftmo.py
# truoc). Ket qua ghi vao backtest-xauusd-aw1-ftmo.log - gui file
# log nay cho Muse de so sanh. Thang truoc ngay bat dau du lieu
# FTMO se trong hoac loi - cu gui log, Muse so sanh theo thang co
# du lieu.
set -u
ROOT="${DX10_AW1_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$ROOT" || exit 1
PY="${DX10_PYTHON:-python3}"
export PYTHONPATH=src
LOG="${DX10_AW1_LOG:-backtest-xauusd-aw1-ftmo.log}"

if ! grep -q "XA-AW1" config.aw1.yaml 2>/dev/null; then
  echo "CHUA CO config.aw1.yaml cua v77. Hay chay git pull roi chay lai script nay."
  exit 1
fi
if ! grep -q "xauusd-awake-window-sgt" config.aw1.yaml; then
  echo "CHUA CO config.aw1.yaml cua v77. Hay chay git pull roi chay lai script nay."
  exit 1
fi
if ! grep -q -- "--config" src/diamondx10/__main__.py; then
  echo "CHUA CO code v77 - thieu tuy chon backtest --config. Hay chay git pull roi chay lai script nay."
  exit 1
fi
if [ ! -f data/history.db ]; then
  echo "CHUA CO data/history.db. Hay chay backfill truoc: python3 phone-ta/backfill_ftmo.py"
  exit 1
fi

echo "DiamondX10 XA-AW1 backtest - thang: ${DX10_BACKTEST_MONTHS:-35 thang 01/2024-11/2026}" > "$LOG"
echo "Nguon: FTMO MT5 qua bridge dien thoai - data/history.db" >> "$LOG"
echo "Rule: XA-AW1 - SMA 12/34, RSI mua 50-70 / ban 30-50, ADX>=35, ATR%>=0.0003, loc H1 BAT, 3 rule D1, cong khung gio thuc (2 rule hour_window neo mui gio), SL 3.0xATR, TP 2.5xSL, max hold 72, trailing TAT" >> "$LOG"
echo "Config: config.aw1.yaml qua --config - von desk mo phong 2500 - risk 1.5 phan tram = 37.5 USD/lenh - R = P&L / 37.5" >> "$LOG"

# Task 017 preflight 1: timezone data. The engine imports
# ZoneInfo("America/New_York") at module load (long_break_flat)
# and the awake-window hour_window rules resolve IANA zones;
# Termux python ships without tzdata, which crashed all 35
# months on 2026-12-15 while this script still exited 0.
tz_ok() {
  "$PY" -c 'from zoneinfo import ZoneInfo; ZoneInfo("America/New_York"); ZoneInfo("Asia/Ho_Chi_Minh")' 2>/dev/null
}
if tz_ok; then
  echo "PREFLIGHT tzdata: OK" >> "$LOG"
else
  echo "PREFLIGHT tzdata: MISSING - installing tzdata via pip" >> "$LOG"
  timeout -k 10 240 "$PY" -m pip install --quiet tzdata >> "$LOG" 2>&1
  if tz_ok; then
    echo "PREFLIGHT tzdata: OK after pip install" >> "$LOG"
  else
    echo "PREFLIGHT tzdata: FAILED - ZoneInfo still unavailable; aborting" >> "$LOG"
    echo "LOI: thieu tzdata va khong cai duoc. Xem $LOG"
    exit 2
  fi
fi

# Task 017 preflight 2: history coverage actually present.
"$PY" - >> "$LOG" 2>&1 <<'PYEOF'
import sqlite3
from datetime import datetime, timezone
con = sqlite3.connect("data/history.db")
for tf in ("M15", "H1", "D1"):
    row = con.execute(
        "SELECT COUNT(*), MIN(time), MAX(time) FROM bars "
        "WHERE symbol='XAUUSD' AND timeframe=?", (tf,)).fetchone()
    cnt, lo, hi = row
    def iso(e):
        return datetime.fromtimestamp(e, tz=timezone.utc).strftime(
            "%Y-%m-%d") if e else "-"
    print(f"PREFLIGHT coverage XAUUSD {tf}: {cnt} bar ({iso(lo)}..{iso(hi)})")
con.close()
PYEOF
M15_COUNT=$("$PY" -c 'import sqlite3; print(sqlite3.connect("data/history.db").execute("SELECT COUNT(*) FROM bars WHERE symbol='\''XAUUSD'\'' AND timeframe='\''M15'\''").fetchone()[0])' 2>/dev/null)
if [ -z "$M15_COUNT" ] || [ "$M15_COUNT" = "0" ]; then
  echo "PREFLIGHT coverage: M15 EMPTY - backfill chua co du lieu; aborting" >> "$LOG"
  echo "LOI: data/history.db khong co bar M15. Chay backfill truoc."
  exit 2
fi

MONTHS="${DX10_BACKTEST_MONTHS:-$("$PY" -c '
months = []
y, m = 2024, 1
while (y, m) <= (2026, 11):
    months.append(f"{y:04d}-{m:02d}")
    m += 1
    if m > 12:
        y, m = y + 1, 1
print(" ".join(months))
')}"

MONTHS_OK=0
MONTHS_FAILED=0
FAILED_LIST=""
for ym in $MONTHS; do
  bounds="$("$PY" -c '
import calendar, sys
y, m = map(int, sys.argv[1].split("-"))
print(f"{y:04d}-{m:02d}-01 {y:04d}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}")
' "$ym")"
  set -- $bounds
  FROM="$1"
  TO="$2"
  echo "==== $ym ====" >> "$LOG"
  echo "Dang chay thang ${ym#*-}/${ym%%-*}..."
  if "$PY" -m diamondx10 backtest --desk xauusd --source history \
      --from "$FROM" --to "$TO" --symbol XAUUSD \
      --config config.aw1.yaml >> "$LOG" 2>&1; then
    MONTHS_OK=$((MONTHS_OK + 1))
  else
    MONTHS_FAILED=$((MONTHS_FAILED + 1))
    FAILED_LIST="$FAILED_LIST $ym"
    echo "MONTH FAILED: $ym (exit non-zero, xem traceback o tren)" >> "$LOG"
  fi
done

echo "BACKTEST SUMMARY: months_ok=$MONTHS_OK months_failed=$MONTHS_FAILED failed_months=${FAILED_LIST:-none}" >> "$LOG"
echo "XONG - cac thang da chay xong. Xem ket qua trong $LOG" >> "$LOG"
echo "BACKTEST SUMMARY: months_ok=$MONTHS_OK months_failed=$MONTHS_FAILED"
echo "XONG. Gui file backtest-xauusd-aw1-ftmo.log cho Muse de so sanh."
if [ "$MONTHS_FAILED" -gt 0 ]; then
  exit 1
fi
exit 0
