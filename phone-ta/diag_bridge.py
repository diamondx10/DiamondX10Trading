#!/usr/bin/env python3
"""Bridge diagnostic runner (Task 039+).

Standalone file (no heredoc): initializes the bridge adapter,
runs diag_order_check for EURUSD and XAUUSD, prints results
with flush. Used after MetaTrader5 pip version changes and
for EA-fallback verification.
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
    for sym in ("EURUSD", "XAUUSD"):
        print(f"--- diag {sym} ---", flush=True)
        print(mt5._call("diag_order_check", sym), flush=True)
    ti = mt5.terminal_info()
    print("trade_allowed (AutoTrading):",
          getattr(ti, "trade_allowed", None), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
