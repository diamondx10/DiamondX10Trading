#!/usr/bin/env python3
"""Sample live FTMO spreads for probe symbols via bridge."""
import json, sys, time
sys.path.insert(0, "phone-ta")
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
import os
cfg = json.load(open("phone-ta/config.json"))
ad = MT5BridgeAdapter(host="127.0.0.1", port=18812, secret=cfg.get("bridge_secret", ""))
SYMS = ["EURUSD", "AUDUSD", "USDJPY", "EURGBP", "XAUUSD"]
samples = {s: [] for s in SYMS}
for k in range(21):
    for s in SYMS:
        try:
            info = ad.symbol_info(s)
            sp = info.get("spread") if isinstance(info, dict) else getattr(info, "spread", None)
            pt = info.get("point") if isinstance(info, dict) else getattr(info, "point", None)
            if sp is not None:
                samples[s].append(sp * (pt or 0))
        except Exception as e:
            samples[s].append(f"ERR {e}")
    if k < 20:
        time.sleep(30)
out = {}
for s, v in samples.items():
    nums = [x for x in v if isinstance(x, (int, float))]
    if nums:
        pip = 0.01 if s == "USDJPY" else (0.01 if s == "XAUUSD" else 0.0001)
        pips = [x / pip for x in nums]
        out[s] = {"n": len(pips), "min_pips": round(min(pips), 2),
                  "avg_pips": round(sum(pips) / len(pips), 2),
                  "max_pips": round(max(pips), 2)}
    else:
        out[s] = {"error": str(v[:2])}
print(json.dumps(out, indent=1))
open("spread-sample.json", "w").write(json.dumps(out, indent=1))
