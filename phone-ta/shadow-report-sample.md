<!-- Sample generated on the VM from synthetic observe artifacts (Phase D). Real reports are generated on the phone per PHASE-D-DEVICE.md. -->

# DX10 shadow report — 2026-12-15 to 2026-12-17 (exclusive)

Generated 2026-12-16T13:05:00+00:00 from observe-node artifacts. Arming requires this report reviewed plus the PHASE-D-DEVICE.md criteria.

## Cycles
- TA records (cycles): 6
- Signals: BUY 2, SELL 0, HOLD 4
- Decisions-log rows in range: 6

## Would-be recommendations
| date | direction | symbol | volume | entry | SL | TP |
|---|---|---|---|---|---|---|
| 2026-12-15 | BUY | XAUUSD | 0.02 | 3801.25 | 3792.40 | 3823.38 |

## Would-be closes
- 2026-12-15 OBSERVE-WOULD-CLOSE XAUUSD: [OBSERVE] would close ticket 555 (time_exit)
- 2026-12-15 OBSERVE-WOULD-CLOSE-EARLY XAUUSD: [OBSERVE] review would close ticket 556 early (SELL contradiction x2)
- 2026-12-15 LONG-BREAK-FLAT-OBSERVE XAUUSD: would close before long break

## Guard events
- 2026-12-16 ADOPT-POSITION XAUUSD: adopted ticket 777

## Bridge / node health (log scan)
- observe_banner: 1 (e.g. OBSERVE MODE: order paths GATED OFF)

## TA freshness
- Records: 6; gaps > 30 min: 1
  - gap 1380 min: 2026-12-15 14:00:00+00:00 -> 2026-12-16 13:00:00+00:00
- Last record age at generation: 5 min

## Divergence vs Aura posts
- Compared stamps: 1; divergences: 0

## Decisions by action
- ADOPT-POSITION: 1
- HOLD: 1
- LONG-BREAK-FLAT-OBSERVE: 1
- OBSERVE-WOULD-CLOSE: 1
- OBSERVE-WOULD-CLOSE-EARLY: 1
- OBSERVE-WOULD-RECOMMEND: 1
