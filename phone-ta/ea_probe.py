#!/usr/bin/env python3
"""EA fallback probe (Task 047+): order_check + zero-volume
order_send through the adapter. Both must route to the
DX10Exec EA (Python trade API returns None). order_send
with volume=0.0 is a guaranteed reject: retcode 10014
(invalid volume) proves algo permission is fine; 10027
means the EA's Allow Algo Trading is off.
"""
import json
import sys
import time

sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter


def main() -> int:
    cfg = json.load(open("phone-ta/config.json"))
    mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
    ok = False
    for attempt in range(1, 13):
        try:
            ok = bool(mt5.initialize())
        except Exception as exc:  # noqa: BLE001
            print(f"initialize attempt {attempt}: {exc}", flush=True)
        if ok:
            break
        time.sleep(10)
    print("initialize:", ok, flush=True)
    if not ok:
        return 1
    tick = mt5.symbol_info_tick("EURUSD")
    price = float(tick.bid)
    req = {"action": 1, "symbol": "EURUSD", "volume": 0.01,
           "type": 1, "price": price, "sl": 0.0, "tp": 0.0,
           "deviation": 10, "magic": 20261216,
           "comment": "dx10 ea probe", "type_time": 0,
           "type_filling": 1}
    check = mt5.order_check(req)
    print("order_check (EA):", check, flush=True)
    zero = dict(req, volume=0.0, price=0.0)
    sent = mt5.order_send(zero)
    print("order_send vol=0 (EA):", sent, flush=True)
    ti = mt5.terminal_info()
    print("trade_allowed (AutoTrading):",
          getattr(ti, "trade_allowed", None), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
