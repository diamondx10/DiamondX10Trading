#!/data/data/com.termux/files/usr/bin/bash
# Task 028 (2026-12-16, v129): chan doan duong lenh qua bridge.
# Tin hieu probe dau tien (EURUSD SELL 0.01 @1.07523, chu ky
# 00:15 SGT) bi BLOCKED-MARGIN: order_check tra None. Kem theo
# history_deals_get loi SystemError Errno 22 qua rpyc.
# Task nay CHI DOC: goi order_check + history_deals_get +
# terminal_info qua bridge, in ket qua tho + last_error.
# KHONG dat lenh, KHONG khoi dong lai engine.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/orderpath-diag-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 028 order-path diag $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task028 $2" || echo "upload failed: $2"; }
python3 - <<'PY'
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

cfg = json.load(open("phone-ta/config.json"))
ad = MT5BridgeAdapter(host=str(cfg.get("mt5_bridge_host") or "127.0.0.1"),
                      port=int(cfg.get("mt5_bridge_port") or 18812),
                      secret=str(cfg["bridge_secret"]).strip())
print("initialize:", ad.initialize(), "last_error:", ad.last_error())

ti = ad.terminal_info()
print("terminal_info:", ti)
print("trade_allowed (AutoTrading):",
      getattr(ti, "trade_allowed", None) if ti else None)

acc = ad.account_info()
print("account: login", getattr(acc, "login", None),
      "balance", getattr(acc, "balance", None),
      "margin_free", getattr(acc, "margin_free", None),
      "trade_allowed", getattr(acc, "trade_allowed", None))

for sym, otype in (("EURUSD", 1), ("AUDUSD", 0)):  # 1=SELL 0=BUY
    info = ad.symbol_info(sym)
    tick = ad.symbol_info_tick(sym)
    print(f"--- {sym} info trade_mode:",
          getattr(info, "trade_mode", None),
          "tick:", tick)
    if info is None or tick is None:
        print("  skip order_check: no info/tick"); continue
    price = tick.bid if otype == 1 else tick.ask
    req = {"action": 1, "symbol": sym, "volume": 0.01,
           "type": otype, "price": price, "deviation": 10,
           "magic": 20261216, "comment": "dx10-diag",
           "type_time": 0, "type_filling": 1}
    res = ad.order_check(req)
    print(f"  order_check {sym} type={otype} price={price}:", res)
    print("  last_error:", ad.last_error())
    if res is not None:
        print("  retcode:", getattr(res, "retcode", None),
              "margin:", getattr(res, "margin", None),
              "comment:", getattr(res, "comment", None))

now = int(time.time())
print("--- history_deals_get epoch args ---")
try:
    deals = ad.history_deals_get(now - 86400, now)
    print("deals:", None if deals is None else len(deals))
except Exception as e:
    print("history_deals_get raised:", repr(e))
print("last_error:", ad.last_error())
print("DONE=1")
PY
echo "diag exit: $?"
UP "$LOG" "orderpath-diag-$STAMP.txt"
true
