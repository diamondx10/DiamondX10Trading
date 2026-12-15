"""Android backfill tests: phone-ta/backfill_ftmo.py.

Phase D contract: the bridge adapter converts MT5 server-wall
epochs to true UTC at the boundary (data/server_time.py), so the
fake adapter here speaks UTC (range args and bar times) and
backfill must store bars as-is, chunk at 180 days, skip covered
chunks on re-run (resume), and read back identically through
HistoryStore. The EET/EEST conversion itself is covered by the
server_time tests below + tests/test_phase_d_time.py.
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


def _ohlc(utc_epoch):
    base = 2000.0 + (utc_epoch % 100000) / 1000.0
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
    # Phase D: conversion lives in data/server_time.py (adapter
    # boundary); backfill no longer converts. Same DST cases.
    from diamondx10.data.server_time import server_epoch_to_utc_epoch

    # Winter: server = UTC+2. Server epoch of 2024-01-15 12:00 wall.
    winter_server = _epoch(2024, 1, 15) + 12 * 3600
    assert server_epoch_to_utc_epoch(winter_server) == \
        winter_server - 2 * 3600
    # Summer: server = UTC+3.
    summer_server = _epoch(2024, 7, 15) + 12 * 3600
    assert server_epoch_to_utc_epoch(summer_server) == \
        summer_server - 3 * 3600
    # DST switch 2024-03-31 01:00 UTC: 00:30 UTC is still +2,
    # 01:30 UTC is +3 (server wall 03:30).
    before = _epoch(2024, 3, 31) + 2 * 3600 + 1800  # wall 02:30 -> UTC 00:30
    assert server_epoch_to_utc_epoch(before) == \
        _epoch(2024, 3, 31) + 1800
    after = _epoch(2024, 3, 31) + 4 * 3600 + 1800  # wall 04:30 -> UTC 01:30
    assert server_epoch_to_utc_epoch(after) == \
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
    # OHLC identical to generator at the bar's UTC epoch (stored
    # as-is — adapter already converted; a double conversion
    # would shift times by 2-3h and break this).
    for bar in bars[::37]:
        o, h, l, c = _ohlc(bar["time"])
        assert (bar["open"], bar["high"], bar["low"], bar["close"]) == \
            (o, h, l, c)
        assert bar["volume"] == 7.0


def test_backfill_chunking_per_timeframe(tmp_path):
    # Task 017: chunk days are per-timeframe (H1 = 90d).
    adapter = FakeAdapter()
    start, end = _epoch(2024, 1, 1), _epoch(2024, 12, 31)
    with HistoryStore(tmp_path / "history.db") as store:
        backfill.run_backfill(adapter, store, timeframes=("H1",),
                              start_epoch=start, end_epoch=end,
                              log=lambda *a: None)
    assert len(adapter.calls) == 5  # 365 days / 90-day chunks
    for _sym, _tf, frm, to in adapter.calls:
        # Phase D: exact UTC chunks, no server-offset pad.
        assert to - frm <= 90 * 86400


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
    # Task 017 M15 chunks are 30d: partial run covers 2 chunks
    # (Jan1..Mar1), full run has 8, so exactly 6 new fetches.
    assert len(adapter.calls) - calls_partial == 6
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


# --- Task 017: range-None retry, pos fallback, failure isolation ---

class FlakyRangeAdapter(FakeAdapter):
    """Range pull returns None `fail_times` times, then works."""

    def __init__(self, fail_times=2):
        super().__init__()
        self.fail_times = fail_times
        self.range_attempts = 0
        self.pos_calls = 0

    def copy_rates_range(self, symbol, tf, date_from, date_to):
        self.range_attempts += 1
        if self.range_attempts <= self.fail_times:
            self.calls.append((symbol, tf, int(date_from), int(date_to)))
            return None
        return super().copy_rates_range(symbol, tf, date_from, date_to)

    def copy_rates_from_pos(self, symbol, tf, start_pos, count):
        self.pos_calls += 1
        return []


def test_range_none_retries_then_succeeds(tmp_path):
    adapter = FlakyRangeAdapter(fail_times=2)
    start, end = _epoch(2024, 6, 1), _epoch(2024, 6, 3)
    with HistoryStore(tmp_path / "history.db") as store:
        summary = backfill.run_backfill(
            adapter, store, timeframes=("M15",),
            start_epoch=start, end_epoch=end,
            log=lambda *a: None, sleep_fn=lambda s: None)
    assert summary["M15"]["coverage"]["count"] == 2 * 96
    assert summary["M15"]["failed_chunks"] == []
    assert adapter.range_attempts == 3  # 2 None + 1 success
    assert adapter.pos_calls >= 1  # history warmed between attempts


class PosOnlyAdapter(FakeAdapter):
    """Range always None; pos paging serves a fixed history window."""

    def __init__(self, hist_start, hist_end):
        super().__init__()
        self.hist_start = hist_start
        self.hist_end = hist_end  # exclusive; bars on the tf grid

    def copy_rates_range(self, symbol, tf, date_from, date_to):
        self.calls.append((symbol, tf, int(date_from), int(date_to)))
        return None

    def copy_rates_from_pos(self, symbol, tf, start_pos, count):
        step = STEP[tf]
        total = (self.hist_end - self.hist_start) // step
        out = []
        # pos 0 = newest bar (hist_end - step), paging backward.
        for i in range(start_pos, min(start_pos + count, total)):
            t = self.hist_end - step * (i + 1)
            o, h, l, c = _ohlc(t)
            out.append(SimpleNamespace(
                time=t, open=o, high=h, low=l, close=c,
                tick_volume=7.0, spread=2, real_volume=0.0))
        return out


def test_range_none_falls_back_to_pos_paging(tmp_path):
    hist_start, hist_end = _epoch(2024, 6, 1), _epoch(2024, 6, 5)
    adapter = PosOnlyAdapter(hist_start, hist_end)
    with HistoryStore(tmp_path / "history.db") as store:
        summary = backfill.run_backfill(
            adapter, store, timeframes=("M15",),
            start_epoch=_epoch(2024, 6, 2), end_epoch=_epoch(2024, 6, 4),
            log=lambda *a: None, sleep_fn=lambda s: None)
        bars = store.get_bars("XAUUSD", "M15")
    assert summary["M15"]["failed_chunks"] == []
    assert len(bars) == 2 * 96
    assert bars[0]["time"] == _epoch(2024, 6, 2)
    assert bars[-1]["time"] == _epoch(2024, 6, 4) - 900


def test_chunk_before_history_start_is_empty_not_failed(tmp_path):
    # History starts 2024-06-01; the Apr15..May15 chunk predates it.
    adapter = PosOnlyAdapter(_epoch(2024, 6, 1), _epoch(2024, 6, 3))
    with HistoryStore(tmp_path / "history.db") as store:
        summary = backfill.run_backfill(
            adapter, store, timeframes=("M15",),
            start_epoch=_epoch(2024, 4, 15), end_epoch=_epoch(2024, 6, 3),
            log=lambda *a: None, sleep_fn=lambda s: None)
    assert summary["M15"]["failed_chunks"] == []
    assert summary["M15"]["empty_chunks"] >= 1
    assert summary["M15"]["coverage"]["count"] == 2 * 96


class DeadAdapter(FakeAdapter):
    """Both range and pos return None (terminal call failing)."""

    def copy_rates_range(self, symbol, tf, date_from, date_to):
        self.calls.append((symbol, tf, int(date_from), int(date_to)))
        return None

    def copy_rates_from_pos(self, symbol, tf, start_pos, count):
        return None

    def last_error(self):
        return (-1, "Terminal: Call failed")


def test_dead_chunk_is_isolated_and_counted(tmp_path):
    adapter = DeadAdapter()
    with HistoryStore(tmp_path / "history.db") as store:
        summary = backfill.run_backfill(
            adapter, store, timeframes=("M15", "H1"),
            start_epoch=_epoch(2024, 6, 1), end_epoch=_epoch(2024, 6, 3),
            log=lambda *a: None, sleep_fn=lambda s: None)
    # Run completes for both timeframes; failures are counted,
    # not raised (Task 016 died on chunk 1 with a traceback).
    assert len(summary["M15"]["failed_chunks"]) == 1
    assert len(summary["H1"]["failed_chunks"]) == 1
    assert summary["M15"]["coverage"]["count"] == 0
