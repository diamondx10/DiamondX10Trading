#!/data/data/com.termux/files/usr/bin/bash
# Task 017 (2026-12-15, v118): bridge + login are solved;
# finish the data path on the WARM authorized stack.
# Task 016 (agent-20261215-1718, autorun EXIT:0, DONE=1
# AUTH=1 SCAN_FTMO=1 t+617s): second test-mt5 printed
# "MT5 bridge OK: 300 M15 bars, 1200 H1 bars; last closed
# M15 2026-12-15 08:45:00+00:00 UTC close 3699.13"; journal
# authorized 09:27:45Z/09:27:58Z, synchronized 09:28:01Z
# (167 symbols, trading enabled); port 18812 OPEN; final
# screenshot MT5 logged in, Balance 10000.00 USD. But
# backfill EXIT:1 (copy_rates_range None (-1, 'Terminal:
# Call failed') on chunk 1, deep history not downloaded
# yet) and the backtest was a false EXIT:0 (all 35 months
# crashed on ZoneInfoNotFoundError 'America/New_York' --
# no tzdata on Termux -- swallowed by || true).
# Task 017: install tzdata + import smoke, warm test-mt5
# (cold restart only as fallback, fresh-segment auth
# detection), backfill with the hardened backfill_ftmo.py
# (30/90/365d chunks, range-None retry + warming,
# copy_rates_from_pos paging fallback, per-chunk failure
# isolation, PROBE block), then XA-AW1 backtest with the
# fixed backtest-aw1.sh (tzdata + coverage preflights,
# per-month failure counting) if elapsed <1050s.
# DONE=1 only when bridge OK + backfill EXIT 0 + backtest
# EXIT 0 with months_failed=0.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task017_backfill.sh
