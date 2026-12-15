#!/usr/bin/env python3
"""DX10 Android backfill — FTMO bars into data/history.db via bridge.

Termux counterpart of backfill-ftmo-xauusd.bat (Windows): pulls
XAUUSD M15+H1+D1 from the on-phone MT5 (FTMO feed) through the
hardened rpyc bridge adapter and stores them in the same SQLite
schema the Windows path uses (src/diamondx10/data/history.py:
table bars(symbol, timeframe, time, open, high, low, close,
volume), PK (symbol, timeframe, time)).

Time convention: history.py stores epoch UTC. Since Phase D the
bridge adapter converts MT5 server-wall epochs to true UTC at
the boundary (data/server_time.py), so bars arriving here are
already UTC and stored as-is — lining up with the
Dukascopy-validated backtest semantics (awake-window gate on
true UTC instants) and with the live feed. NOTE: the old
Windows backfill stored raw server epochs; do not mix a
Windows-built history.db with this one.

Idempotent/resumable: work is split into per-timeframe chunks
(M15 30d, H1 90d, D1 365d); a chunk whose stored bars already
span the chunk is skipped, and upserts replace by PK, so
re-running after an interruption only fetches what is missing.

Task 017 hardening (2026-12-15): the first phone run failed on
chunk 1 with copy_rates_range -> None (-1, 'Terminal: Call
failed') while copy_rates_from_pos worked. A fresh terminal has
not downloaded deep history yet, so a range pull can return
None until the history sync catches up. fetch_chunk_bars now
retries with a history-warming copy_rates_from_pos between
attempts and falls back to paging copy_rates_from_pos backward
from the present; one bad chunk no longer kills the whole
backfill (it is logged, counted, and reported at the end).

Usage (Termux, repo root):
    python3 phone-ta/backfill_ftmo.py            # 2024-01-01 -> now
    python3 phone-ta/backfill_ftmo.py --from 2024-01-01 --timeframes M15,H1,D1
    python3 phone-ta/backfill_ftmo.py --symbol EURUSD

Symbol precedence (Task 023 fix, 2026-12-15): an explicit
--symbol wins over config.json mt5_symbol. Before this fix the
config value silently overrode --symbol EURUSD, so Task 022
backfilled XAUUSD again and the EU9 hunt never ran.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from diamondx10.data.history import HistoryStore  # noqa: E402
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter  # noqa: E402

TIMEFRAME_SECONDS = {"M15": 15 * 60, "H1": 3600, "D1": 86400}
TIMEFRAME_FALLBACK = {"M15": 15, "H1": 16385, "D1": 16408}
CHUNK_DAYS = 180  # default for plan_chunks callers without a timeframe
CHUNK_DAYS_BY_TF = {"M15": 30, "H1": 90, "D1": 365}
# Range-pull retry policy (Task 017): a None from copy_rates_range
# on a fresh terminal usually means "history not downloaded yet",
# so warm with copy_rates_from_pos and retry before falling back
# to pos paging.
RANGE_ATTEMPTS = 4
RANGE_RETRY_DELAY = 10.0
POS_PAGE_SIZE = 5000
POS_MAX_START = 400000  # M15: ~6 years of bars; hard stop for paging
# Phase D: the adapter converts UTC<->server at the boundary, so
# range queries are exact UTC chunks — no pad, no local conversion.


# --- chunk planning --------------------------------------------------
def plan_chunks(start_epoch, end_epoch, chunk_days=CHUNK_DAYS):
    """[start, end) UTC epoch range -> list of (chunk_start, chunk_end)."""
    step = int(chunk_days) * 86400
    chunks = []
    cur = int(start_epoch)
    end_epoch = int(end_epoch)
    while cur < end_epoch:
        chunks.append((cur, min(cur + step, end_epoch)))
        cur += step
    return chunks


def _chunk_covered(store, symbol, timeframe, chunk_start, chunk_end):
    """True when stored bars already span this chunk (resume skip)."""
    step = TIMEFRAME_SECONDS[timeframe]
    times = [t for t in store.times(symbol, timeframe)
             if chunk_start <= t < chunk_end]
    if not times:
        return False
    return times[0] <= chunk_start + step and times[-1] >= chunk_end - step


def _rates_to_bars(rates, chunk_start, chunk_end):
    """Rate objects -> sorted bar dicts inside [chunk_start, chunk_end)."""
    bars = {}
    for rate in rates or []:
        utc_time = int(rate.time)
        if not (chunk_start <= utc_time < chunk_end):
            continue
        bars[utc_time] = {
            "time": utc_time,
            "open": float(rate.open), "high": float(rate.high),
            "low": float(rate.low), "close": float(rate.close),
            "volume": float(getattr(rate, "tick_volume", 0.0) or 0.0),
        }
    return [bars[t] for t in sorted(bars)]


def _warm_history(adapter, symbol, tf_const, count=POS_PAGE_SIZE):
    """Force the terminal to download history via a pos pull.

    Best-effort: any failure here is ignored (the range retry
    that follows is the real test).
    """
    pos = getattr(adapter, "copy_rates_from_pos", None)
    if pos is None:
        return
    try:
        pos(symbol, tf_const, 0, int(count))
    except Exception:
        pass


def fetch_chunk_bars_via_pos(adapter, symbol, timeframe,
                             chunk_start, chunk_end):
    """Fallback: page copy_rates_from_pos backward into the chunk.

    Returns (bars, history_exhausted). history_exhausted is True
    when paging reached the start of the terminal's history
    (short/empty page) before covering chunk_start — the chunk
    then simply predates available history and is not a failure.
    Raises ConnectionError when pos paging itself returns None.
    """
    tf_const = getattr(adapter, f"TIMEFRAME_{timeframe}",
                       TIMEFRAME_FALLBACK[timeframe])
    pos = getattr(adapter, "copy_rates_from_pos", None)
    if pos is None:
        raise ConnectionError(
            f"adapter has no copy_rates_from_pos for {symbol} {timeframe}")
    collected = {}
    start_pos = 0
    exhausted = False
    while start_pos <= POS_MAX_START:
        rates = pos(symbol, tf_const, start_pos, POS_PAGE_SIZE)
        if rates is None:
            raise ConnectionError(
                f"MT5 bridge copy_rates_from_pos returned None for "
                f"{symbol} {timeframe} pos={start_pos}: "
                f"{adapter.last_error()}")
        rates = list(rates)
        if not rates:
            exhausted = True
            break
        for bar in _rates_to_bars(rates, chunk_start, chunk_end):
            collected[bar["time"]] = bar
        oldest = min(int(r.time) for r in rates)
        if oldest < chunk_start:
            break
        if len(rates) < POS_PAGE_SIZE:
            exhausted = True
            break
        start_pos += POS_PAGE_SIZE
    return [collected[t] for t in sorted(collected)], exhausted


def fetch_chunk_bars(adapter, symbol, timeframe, chunk_start, chunk_end,
                     attempts=RANGE_ATTEMPTS, retry_delay=RANGE_RETRY_DELAY,
                     sleep_fn=time.sleep, log=None):
    """One chunk: bridge copy_rates_range -> bar dicts (UTC epochs).

    Phase D contract: adapter.copy_rates_range takes UTC epochs
    and returns UTC bar times; store as-is.

    Task 017: a None range result is retried (history warming
    between attempts) and then falls back to pos paging. An
    empty list is a legitimate "no bars in this window" answer
    and returns []. Raises ConnectionError only when both the
    range pull and the pos fallback fail.
    """
    tf_const = getattr(adapter, f"TIMEFRAME_{timeframe}",
                       TIMEFRAME_FALLBACK[timeframe])
    last_err = None
    for attempt in range(1, int(attempts) + 1):
        rates = adapter.copy_rates_range(
            symbol, tf_const, chunk_start, chunk_end)
        if rates is not None:
            return _rates_to_bars(rates, chunk_start, chunk_end)
        last_err = adapter.last_error()
        if log is not None:
            log(f"copy_rates_range None attempt {attempt}/{attempts} "
                f"{symbol} {timeframe} [{_iso(chunk_start)}, "
                f"{_iso(chunk_end)}): {last_err}")
        if attempt < int(attempts):
            _warm_history(adapter, symbol, tf_const)
            sleep_fn(retry_delay)
    if log is not None:
        log(f"range pull exhausted for {symbol} {timeframe} "
            f"[{_iso(chunk_start)}, {_iso(chunk_end)}); "
            f"falling back to copy_rates_from_pos paging")
    bars, exhausted = fetch_chunk_bars_via_pos(
        adapter, symbol, timeframe, chunk_start, chunk_end)
    if log is not None:
        log(f"pos fallback {symbol} {timeframe}: {len(bars)} bar "
            f"(history_exhausted={exhausted}, range error was {last_err})")
    return bars


def probe_history(adapter, symbol="XAUUSD",
                  timeframes=("M15", "H1", "D1"), log=print):
    """Log what history the terminal actually serves (Task 017).

    For each timeframe: a recent pos pull, a recent 30-day range
    pull, and a 2024-01 range pull. Distinguishes "range API
    broken" from "deep history not downloaded yet" in one log
    block. Never raises.
    """
    now = int(datetime.now(timezone.utc).timestamp())
    jan2024 = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp())
    for timeframe in timeframes:
        tf_const = getattr(adapter, f"TIMEFRAME_{timeframe}",
                           TIMEFRAME_FALLBACK[timeframe])
        try:
            rates = adapter.copy_rates_from_pos(symbol, tf_const, 0, 300)
            if rates is None:
                log(f"PROBE {symbol} {timeframe} pos300: None "
                    f"{adapter.last_error()}")
            else:
                rates = list(rates)
                span = (f"{_iso(min(int(r.time) for r in rates))}.."
                        f"{_iso(max(int(r.time) for r in rates))}"
                        if rates else "-")
                log(f"PROBE {symbol} {timeframe} pos300: "
                    f"{len(rates)} bar ({span})")
        except Exception as exc:  # probe must not kill the backfill
            log(f"PROBE {symbol} {timeframe} pos300: raised {exc!r}")
        for label, c_start, c_end in (
                ("range30d", now - 30 * 86400, now),
                ("range2024-01", jan2024, jan2024 + 31 * 86400)):
            try:
                rates = adapter.copy_rates_range(
                    symbol, tf_const, c_start, c_end)
                if rates is None:
                    log(f"PROBE {symbol} {timeframe} {label}: None "
                        f"{adapter.last_error()}")
                else:
                    log(f"PROBE {symbol} {timeframe} {label}: "
                        f"{len(list(rates))} bar")
            except Exception as exc:
                log(f"PROBE {symbol} {timeframe} {label}: raised {exc!r}")


def run_backfill(adapter, store, symbol="XAUUSD",
                 timeframes=("M15", "H1", "D1"),
                 start_epoch=None, end_epoch=None, log=print,
                 sleep_fn=time.sleep):
    """Backfill all timeframes; returns per-timeframe summary dict.

    adapter: connected MT5BridgeAdapter (or test fake with
    copy_rates_range/last_error). store: HistoryStore.

    Task 017: chunk size is per-timeframe (CHUNK_DAYS_BY_TF) and
    a chunk that fails after retries + pos fallback is logged
    and counted in failed_chunks instead of aborting the whole
    run; empty chunks (window before history start / no bars)
    are counted in empty_chunks.
    """
    if start_epoch is None:
        start_epoch = int(datetime(2024, 1, 1,
                                   tzinfo=timezone.utc).timestamp())
    if end_epoch is None:
        end_epoch = int(datetime.now(timezone.utc).timestamp())
    summary = {}
    for timeframe in timeframes:
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"unsupported timeframe: {timeframe!r}")
        chunks = plan_chunks(
            start_epoch, end_epoch,
            chunk_days=CHUNK_DAYS_BY_TF.get(timeframe, CHUNK_DAYS))
        fetched = saved = skipped = empty = 0
        failed = []
        for idx, (c_start, c_end) in enumerate(chunks, 1):
            label = (f"{symbol} {timeframe} chunk {idx}/{len(chunks)} "
                     f"{_iso(c_start)}..{_iso(c_end)}")
            if _chunk_covered(store, symbol, timeframe, c_start, c_end):
                skipped += 1
                log(f"{label}: da co du lieu, bo qua")
                continue
            try:
                bars = fetch_chunk_bars(adapter, symbol, timeframe,
                                        c_start, c_end,
                                        sleep_fn=sleep_fn, log=log)
            except ConnectionError as exc:
                failed.append(label)
                log(f"{label}: FAILED {exc}")
                continue
            fetched += len(bars)
            saved += store.upsert_bars(symbol, timeframe, bars)
            if not bars:
                empty += 1
                log(f"{label}: 0 bar (empty window / before history start)")
            else:
                log(f"{label}: {len(bars)} bar")
        cov = store.coverage(symbol, timeframe)
        summary[timeframe] = {"fetched": fetched, "saved": saved,
                              "skipped_chunks": skipped,
                              "empty_chunks": empty,
                              "failed_chunks": failed,
                              "chunks": len(chunks), "coverage": cov}
        log(f"{symbol} {timeframe}: tong {cov['count']} bar "
            f"({_iso(cov['start'])}..{_iso(cov['end'])}), "
            f"empty={empty}, failed={len(failed)}")
        for label in failed:
            log(f"  FAILED-CHUNK {label}")
    return summary


def _iso(epoch):
    if epoch is None:
        return "-"
    return datetime.fromtimestamp(int(epoch),
                                  tz=timezone.utc).strftime("%Y-%m-%d")


def _load_phone_config():
    path = HERE / "config.json"
    if not path.exists():
        sys.exit("Thieu phone-ta/config.json — chay bash run.sh truoc "
                 "(xem SETUP.md)")
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Backfill FTMO bars (default XAUUSD) into "
                    "data/history.db via the on-phone MT5 bridge")
    parser.add_argument("--symbol", default=None,
                        help="symbol to backfill; explicit value wins "
                             "over config mt5_symbol (default: config "
                             "mt5_symbol, else XAUUSD)")
    parser.add_argument("--timeframes", default="M15,H1,D1")
    parser.add_argument("--from", dest="date_from", default="2024-01-01")
    parser.add_argument("--to", dest="date_to", default=None,
                        help="YYYY-MM-DD (default: now)")
    parser.add_argument("--db", default=None,
                        help="history.db path (default data/history.db)")
    args = parser.parse_args(argv)

    cfg = _load_phone_config()
    secret = str(cfg.get("bridge_secret") or "")
    if not secret:
        sys.exit("config.json thieu bridge_secret — chay lai run.sh "
                 "de tao khoa cau noi")
    adapter = MT5BridgeAdapter(
        host=cfg.get("mt5_bridge_host", "127.0.0.1"),
        port=int(cfg.get("mt5_bridge_port", 18812)), secret=secret)
    if not adapter.initialize():
        sys.exit(f"MT5 bridge initialize failed: {adapter.last_error()}")
    login = cfg.get("mt5_login")
    if login:
        acct = adapter.account_info()
        if acct is None or int(getattr(acct, "login", 0)) != int(login):
            ok = adapter.login(int(login),
                               str(cfg.get("mt5_password", "")),
                               str(cfg.get("mt5_server", "FTMO-Server")))
            if not ok:
                sys.exit(f"MT5 login failed: {adapter.last_error()}")
    # Task 023: explicit --symbol must win over config mt5_symbol;
    # the old order silently backfilled XAUUSD for --symbol EURUSD.
    symbol = str(args.symbol or cfg.get("mt5_symbol") or "XAUUSD")
    print(f"Symbol resolved: {symbol} "
          f"(cli={args.symbol!r}, config={cfg.get('mt5_symbol')!r})")
    if adapter.symbol_info(symbol) is None:
        sys.exit(f"Symbol {symbol} khong co tren MT5: "
                 f"{adapter.last_error()}")
    adapter.symbol_select(symbol, True)

    start_epoch = int(datetime.strptime(args.date_from, "%Y-%m-%d")
                      .replace(tzinfo=timezone.utc).timestamp())
    if args.date_to:
        end_epoch = int(datetime.strptime(args.date_to, "%Y-%m-%d")
                        .replace(tzinfo=timezone.utc).timestamp())
    else:
        end_epoch = int(datetime.now(timezone.utc).timestamp())
    timeframes = [t.strip().upper() for t in args.timeframes.split(",")
                  if t.strip()]
    db_path = args.db or str(REPO_ROOT / "data" / "history.db")
    print(f"Backfill {symbol} {','.join(timeframes)} "
          f"{args.date_from} -> {_iso(end_epoch)} vao {db_path}")
    probe_history(adapter, symbol=symbol, timeframes=timeframes)
    with HistoryStore(db_path) as store:
        summary = run_backfill(adapter, store, symbol=symbol,
                               timeframes=timeframes,
                               start_epoch=start_epoch,
                               end_epoch=end_epoch)
    adapter.shutdown()
    total = sum(s["coverage"]["count"] for s in summary.values())
    failed_total = sum(len(s["failed_chunks"]) for s in summary.values())
    print(f"BACKFILL SUMMARY: total_bars={total} "
          f"failed_chunks={failed_total}")
    if failed_total:
        print("BACKFILL INCOMPLETE: con chunk loi (xem FAILED-CHUNK "
              "o tren); chay lai de tiep tuc (resume).")
        return 1
    print(f"XONG. Tong {total} bar trong {db_path}. "
          "Buoc tiep theo: bash phone-ta/backtest-aw1.sh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
