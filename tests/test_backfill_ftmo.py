"""Android backfill tests: phone-ta/backfill_ftmo.py.

A fake bridge adapter generates deterministic server-epoch bars;
backfill must store true-UTC epochs (history.py contract) with the
phone_ta EET/EEST conversion, chunk at 180 days, skip covered
chunks on re-run (resume), and read back identically through
HistoryStore.
"""
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from diamondx10.data.history import HistoryStore  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "backfill_ftmo", REPO_ROOT / "phone-ta" / "backfill_ftmo.py")
backfill = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backfill)

STEP = {15: 900, 16385: 3600, 16408: 86400}


def _ohlc(server_epoch):
    base = 2000.0 + (server_epoch % 100000) / 1000.0
    return base, base + 1.0, base - 1.0, base + 0.5


class FakeAdapter:
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_D1 = 16408

    def __init__(self):
        self.calls = []

    def last_error(self):
        return (0, "ok")

    def copy_rates_range(self, symbol, tf, date_from, date_to):
        self.calls.append((symbol, tf, int(date_from), int(date_to)))
        step = STEP[tf]
        out = []
        t = int(date_from) - (int(date_from) % step)
        while t < int(date_to):
            o, h, l, c = _ohlc(t)
            out.append(SimpleNamespace(
                time=t, open=o, high=h, low=l, close=c,
                tick_volume=7.0, spread=2, real_volume=0.0))
            t += step
        return out


def _epoch(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


def test_server_to_utc_conversion_dst_boundary():
    # Winter: server = UTC+2. Server epoch of 2024-01-15 12:00 wall.
    winter_server = _epoch(2024, 1, 15) + 12 * 3600
    assert backfill.server_epoch_to_utc_epoch(winter_server) == \
        winter_server - 2 * 3600
    # Summer: server = UTC+3.
    summer_server = _epoch(2024, 7, 15) + 12 * 3600
    assert backfill.server_epoch_to_utc_epoch(summer_server) == \
        summer_server - 3 * 3600
    # DST switch 2024-03-31 01:00 UTC: 00:30 UTC is still +2,
    # 01:30 UTC is +3 (server wall 03:30).
    before = _epoch(2024, 3, 31) + 2 * 3600 + 1800  # wall 02:30 -> UTC 00:30
    assert backfill.server_epoch_to_utc_epoch(before) == \
        _epoch(2024, 3, 31) + 1800
    after = _epoch(2024, 3, 31) + 4 * 3600 + 1800  # wall 04:30 -> UTC 01:30
    assert backfill.server_epoch_to_utc_epoch(after) == \
        _epoch(2024, 3, 31) + 3600 + 1800


def test_backfill_stores_utc_bars_readable_via_history_store(tmp_path):
    adapter = FakeAdapter()
    start, end = _epoch(2024, 3, 28), _epoch(2024, 4, 2)
    with HistoryStore(tmp_path / "history.db") as store:
        summary = backfill.run_backfill(
            adapter, store, timeframes=("M15",),
            start_epoch=start, end_epoch=end, log=lambda *a: None)
        bars = store.get_bars("XAUUSD", "M15")
    assert summary["M15"]["coverage"]["count"] == len(bars)
    times = [b["time"] for b in bars]
    assert times == sorted(times)
    assert all(start <= t < end for t in times)
    # 5 days of M15, continuous grid (fake has no weekend gaps).
    assert len(bars) == 5 * 96
    assert all(b2 - b1 == 900 for b1, b2 in zip(times, times[1:]))
    # OHLC identical to generator at the corresponding server epoch.
    for bar in bars[::37]:
        server_epoch = bar["time"] + \
            backfill.server_offset_hours(
                datetime.fromtimestamp(bar["time"],
                                       tz=timezone.utc)) * 3600
        o, h, l, c = _ohlc(server_epoch)
        assert (bar["open"], bar["high"], bar["low"], bar["close"]) == \
            (o, h, l, c)
        assert bar["volume"] == 7.0


def test_backfill_chunking_180_days(tmp_path):
    adapter = FakeAdapter()
    start, end = _epoch(2024, 1, 1), _epoch(2024, 12, 31)
    with HistoryStore(tmp_path / "history.db") as store:
        backfill.run_backfill(adapter, store, timeframes=("H1",),
                              start_epoch=start, end_epoch=end,
                              log=lambda *a: None)
    assert len(adapter.calls) == 3  # 365 days / 180-day chunks
    for _sym, _tf, frm, to in adapter.calls:
        assert to - frm <= 180 * 86400 + backfill.QUERY_PAD_SECONDS


def test_backfill_resume_skips_covered_chunks(tmp_path):
    adapter = FakeAdapter()
    start, end = _epoch(2024, 1, 1), _epoch(2024, 8, 1)
    with HistoryStore(tmp_path / "history.db") as store:
        first = backfill.run_backfill(
            adapter, store, timeframes=("M15",),
            start_epoch=start, end_epoch=end, log=lambda *a: None)
        calls_after_first = len(adapter.calls)
        second = backfill.run_backfill(
            adapter, store, timeframes=("M15",),
            start_epoch=start, end_epoch=end, log=lambda *a: None)
    assert calls_after_first == first["M15"]["chunks"]
    assert len(adapter.calls) == calls_after_first  # zero refetch
    assert second["M15"]["skipped_chunks"] == second["M15"]["chunks"]
    assert second["M15"]["fetched"] == 0


def test_backfill_partial_resume_fetches_only_missing(tmp_path):
    adapter = FakeAdapter()
    start, mid, end = _epoch(2024, 1, 1), _epoch(2024, 3, 1), \
        _epoch(2024, 8, 1)
    with HistoryStore(tmp_path / "history.db") as store:
        backfill.run_backfill(adapter, store, timeframes=("M15",),
                              start_epoch=start, end_epoch=mid,
                              log=lambda *a: None)
        calls_partial = len(adapter.calls)
        backfill.run_backfill(adapter, store, timeframes=("M15",),
                              start_epoch=start, end_epoch=end,
                              log=lambda *a: None)
        cov = store.coverage("XAUUSD", "M15")
    # Full run adds only the uncovered chunk(s), not a full refetch.
    assert 0 < len(adapter.calls) - calls_partial < 3
    assert cov["start"] == start
    assert cov["end"] >= end - 900


def test_backfill_all_timeframes(tmp_path):
    adapter = FakeAdapter()
    start, end = _epoch(2024, 6, 1), _epoch(2024, 6, 10)
    with HistoryStore(tmp_path / "history.db") as store:
        summary = backfill.run_backfill(
            adapter, store, timeframes=("M15", "H1", "D1"),
            start_epoch=start, end_epoch=end, log=lambda *a: None)
        assert store.count("XAUUSD", "M15") == 9 * 96
        assert store.count("XAUUSD", "H1") == 9 * 24
        assert store.count("XAUUSD", "D1") == 9
    assert set(summary) == {"M15", "H1", "D1"}
