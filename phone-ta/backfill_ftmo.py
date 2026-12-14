#!/usr/bin/env python3
"""DX10 Android backfill — FTMO bars into data/history.db via bridge.

Termux counterpart of backfill-ftmo-xauusd.bat (Windows): pulls
XAUUSD M15+H1+D1 from the on-phone MT5 (FTMO feed) through the
hardened rpyc bridge adapter and stores them in the same SQLite
schema the Windows path uses (src/diamondx10/data/history.py:
table bars(symbol, timeframe, time, open, high, low, close,
volume), PK (symbol, timeframe, time)).

Time convention: history.py stores epoch UTC. MT5 rate times are
server-wall-clock epochs (FTMO EET/EEST), so every bar is converted
server->UTC here with the same two-pass DST logic as phone_ta.py
(_mt5_server_to_utc). Stored bars therefore line up with the
Dukascopy-validated backtest semantics (awake-window gate on true
UTC instants). NOTE: the old Windows backfill stored raw server
epochs; do not mix a Windows-built history.db with this one.

Idempotent/resumable: work is split into 180-day chunks (MT5
rejects longer copy_rates_range pulls); a chunk whose stored bars
already span the chunk is skipped, and upserts replace by PK, so
re-running after an interruption only fetches what is missing.

Usage (Termux, repo root):
    python3 phone-ta/backfill_ftmo.py            # 2024-01-01 -> now
    python3 phone-ta/backfill_ftmo.py --from 2024-01-01 --timeframes M15,H1,D1
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from diamondx10.data.history import HistoryStore  # noqa: E402
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter  # noqa: E402

TIMEFRAME_SECONDS = {"M15": 15 * 60, "H1": 3600, "D1": 86400}
TIMEFRAME_FALLBACK = {"M15": 15, "H1": 16385, "D1": 16408}
CHUNK_DAYS = 180
# Server epoch runs 2-3h ahead of UTC; widen range queries so the
# converted bars cover the full UTC chunk.
QUERY_PAD_SECONDS = 4 * 3600


# --- FTMO server-time conversion (mirrors phone_ta.py) -------------
def server_offset_hours(utc_dt):
    """FTMO server time: EET (UTC+2), EEST (UTC+3) from last Sun of
    March 01:00 UTC to last Sun of October 01:00 UTC (EU DST)."""
    y = utc_dt.year

    def last_sunday(year, month):
        d = datetime(year, month, 28, tzinfo=timezone.utc)
        while d.month == month:
            d += timedelta(days=1)
        d -= timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)

    start = last_sunday(y, 3).replace(hour=1)
    end = last_sunday(y, 10).replace(hour=1)
    return 3 if start <= utc_dt < end else 2


def server_epoch_to_utc_epoch(epoch_seconds):
    """MT5 server-wall epoch -> true UTC epoch (two-pass DST)."""
    server_dt = datetime.fromtimestamp(int(epoch_seconds),
                                       tz=timezone.utc)
    utc = server_dt - timedelta(hours=server_offset_hours(server_dt))
    utc = server_dt - timedelta(hours=server_offset_hours(utc))
    return int(utc.timestamp())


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


def fetch_chunk_bars(adapter, symbol, timeframe, chunk_start, chunk_end):
    """One chunk: bridge copy_rates_range -> UTC-converted bar dicts."""
    tf_const = getattr(adapter, f"TIMEFRAME_{timeframe}",
                       TIMEFRAME_FALLBACK[timeframe])
    rates = adapter.copy_rates_range(
        symbol, tf_const, chunk_start, chunk_end + QUERY_PAD_SECONDS)
    if rates is None:
        raise ConnectionError(
            f"MT5 bridge copy_rates_range returned None for {symbol} "
            f"{timeframe} [{chunk_start}, {chunk_end}): "
            f"{adapter.last_error()}")
    bars = {}
    for rate in rates:
        utc_time = server_epoch_to_utc_epoch(int(rate.time))
        if not (chunk_start <= utc_time < chunk_end):
            continue
        bars[utc_time] = {
            "time": utc_time,
            "open": float(rate.open), "high": float(rate.high),
            "low": float(rate.low), "close": float(rate.close),
            "volume": float(getattr(rate, "tick_volume", 0.0) or 0.0),
        }
    return [bars[t] for t in sorted(bars)]


def run_backfill(adapter, store, symbol="XAUUSD",
                 timeframes=("M15", "H1", "D1"),
                 start_epoch=None, end_epoch=None, log=print):
    """Backfill all timeframes; returns per-timeframe summary dict.

    adapter: connected MT5BridgeAdapter (or test fake with
    copy_rates_range/last_error). store: HistoryStore.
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
        chunks = plan_chunks(start_epoch, end_epoch)
        fetched = saved = skipped = 0
        for idx, (c_start, c_end) in enumerate(chunks, 1):
            label = (f"{symbol} {timeframe} chunk {idx}/{len(chunks)} "
                     f"{_iso(c_start)}..{_iso(c_end)}")
            if _chunk_covered(store, symbol, timeframe, c_start, c_end):
                skipped += 1
                log(f"{label}: da co du lieu, bo qua")
                continue
            bars = fetch_chunk_bars(adapter, symbol, timeframe,
                                    c_start, c_end)
            fetched += len(bars)
            saved += store.upsert_bars(symbol, timeframe, bars)
            log(f"{label}: {len(bars)} bar")
        cov = store.coverage(symbol, timeframe)
        summary[timeframe] = {"fetched": fetched, "saved": saved,
                              "skipped_chunks": skipped,
                              "chunks": len(chunks), "coverage": cov}
        log(f"{symbol} {timeframe}: tong {cov['count']} bar "
            f"({_iso(cov['start'])}..{_iso(cov['end'])})")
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
        description="Backfill FTMO XAUUSD bars into data/history.db "
                    "via the on-phone MT5 bridge")
    parser.add_argument("--symbol", default="XAUUSD")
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
    symbol = str(cfg.get("mt5_symbol") or args.symbol)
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
    with HistoryStore(db_path) as store:
        summary = run_backfill(adapter, store, symbol=symbol,
                               timeframes=timeframes,
                               start_epoch=start_epoch,
                               end_epoch=end_epoch)
    adapter.shutdown()
    total = sum(s["coverage"]["count"] for s in summary.values())
    print(f"XONG. Tong {total} bar trong {db_path}. "
          "Buoc tiep theo: bash phone-ta/backtest-aw1.sh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
