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

echo "DiamondX10 XA-AW1 backtest - 35 thang 01/2024-11/2026" > "$LOG"
echo "Nguon: FTMO MT5 qua bridge dien thoai - data/history.db" >> "$LOG"
echo "Rule: XA-AW1 - SMA 12/34, RSI mua 50-70 / ban 30-50, ADX>=35, ATR%>=0.0003, loc H1 BAT, 3 rule D1, cong khung gio thuc (2 rule hour_window neo mui gio), SL 3.0xATR, TP 2.5xSL, max hold 72, trailing TAT" >> "$LOG"
echo "Config: config.aw1.yaml qua --config - von desk mo phong 2500 - risk 1.5 phan tram = 37.5 USD/lenh - R = P&L / 37.5" >> "$LOG"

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
  "$PY" -m diamondx10 backtest --desk xauusd --source history \
    --from "$FROM" --to "$TO" --symbol XAUUSD \
    --config config.aw1.yaml >> "$LOG" 2>&1 || true
done

echo "XONG - 35 thang da chay xong. Xem ket qua trong $LOG" >> "$LOG"
echo "XONG. Gui file backtest-xauusd-aw1-ftmo.log cho Muse de so sanh."
