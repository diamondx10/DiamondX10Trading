"""Test kiem dinh du lieu lich su — log file sau backfill (quy tac 72).

Viet theo hop dong cua history_validation.py (chi stdlib):
  build_history_validation_report(store, symbols, timeframes, *,
      days=None, now=None) -> dict
  format_history_validation_report(rep) -> Markdown
  write_history_validation_report(rep, path=None) -> Path
  + HistoryStore.times / closes / bar_stats (SQL nhe)
  + lenh CLI `validate-history` va log sau `backfill`.
"""
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import history_validation as hv
from diamondx10.__main__ import DEFAULT_HISTORY, main
from diamondx10.data.history import HistoryStore

BASE_EPOCH = 1_700_000_000
NOW = datetime(2026, 11, 30, 0, 0, 0, tzinfo=timezone.utc)

CFG_SYMBOLS = {
    "forex": ["EURUSD"], "xauusd": ["XAUUSD"],
    "crypto": ["BTCUSD", "ETHUSD", "BNBUSD"],
    "us_securities": ["AMD", "INTC", "NVDA"],
}


def _cfg(tmp_path):
    return {
        "fund": {"total_capital_usd": 10000},
        "data": {"symbols": CFG_SYMBOLS},
        "history": {"db_path": str(tmp_path / "history.db")},
        "risk": {},
    }


def _seed_bars(store, symbol, closes, timeframe="M15",
               start=BASE_EPOCH, step=900):
    bars = [{"time": start + i * step, "open": c, "high": c,
             "low": c, "close": c, "volume": 0.0}
            for i, c in enumerate(closes)]
    store.upsert_bars(symbol, timeframe, bars)
    return bars


def _seed_alternating(store, symbol, base_price, n_bars=121, amp=0.02):
    """n bar -> n-1 log return luan phien +amp / -amp."""
    closes = [base_price * math.exp(amp if i % 2 else 0.0)
              for i in range(n_bars)]
    return _seed_bars(store, symbol, closes)


# --- 1. Store: thong ke SQL nhe -----------------------------------------

def test_bar_stats_known(tmp_path):
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_bars(store, "EURUSD",
                   [100.0, 101.0, 102.0, 101.0, 100.0])
        stats = store.bar_stats("EURUSD", "M15")
        assert stats["count"] == 5
        assert stats["distinct_times"] == 5
        assert stats["bad_count"] == 0
        assert stats["first"] == BASE_EPOCH
        assert stats["last"] == BASE_EPOCH + 4 * 900
        # (high-low)/close = 0 vi open=high=low=close.
        assert stats["mean_range_pct"] == pytest.approx(0.0)
        assert store.times("EURUSD", "M15") == [
            BASE_EPOCH + i * 900 for i in range(5)]
        closes = store.closes("EURUSD", "M15")
        assert [c for _, c in closes] == [100.0, 101.0, 102.0,
                                          101.0, 100.0]
    finally:
        store.close()


def test_bar_stats_bad_bar(tmp_path):
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        bars = [{"time": BASE_EPOCH, "open": 100.0, "high": 101.0,
                 "low": 99.0, "close": 100.0, "volume": 0.0},
                {"time": BASE_EPOCH + 900, "open": 100.0, "high": 101.0,
                 "low": 99.0, "close": -5.0, "volume": 0.0}]
        store.upsert_bars("EURUSD", "M15", bars)
        assert store.bar_stats("EURUSD", "M15")["bad_count"] == 1
    finally:
        store.close()


# --- 2. Phan tich 1 chuoi -------------------------------------------------

def test_analyze_thin_store_is_check(tmp_path):
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09)
        row = hv._analyze_series("EURUSD", "M15", store)
        assert row["count"] == 121
        assert row["verdict"] == "CHECK"
        assert any("121 bar" in r for r in row["reasons"])
        assert row["longest_gap_hours"] == pytest.approx(0.0)
    finally:
        store.close()


def test_analyze_ready_with_small_thresholds(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09)
        row = hv._analyze_series("EURUSD", "M15", store)
        assert row["verdict"] == "READY"
        assert row["reasons"] == []
    finally:
        store.close()


def test_analyze_gap_detected(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        # 100 bar, nghi 5 ngay (480 slot M15), 100 bar tiep.
        _seed_bars(store, "EURUSD", [1.09] * 100)
        _seed_bars(store, "EURUSD", [1.09] * 100,
                   start=BASE_EPOCH + (100 + 480) * 900)
        row = hv._analyze_series("EURUSD", "M15", store)
        assert row["count"] == 200
        assert row["longest_gap_hours"] == pytest.approx(120.0)
        assert row["verdict"] == "CHECK"
        assert any("120.0h" in r for r in row["reasons"])
    finally:
        store.close()


def test_analyze_return_stats_known(tmp_path):
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09, n_bars=121, amp=0.02)
        row = hv._analyze_series("EURUSD", "M15", store)
        # 120 return luan phien +0.02/-0.02: mean ~ 0, stdev ~ 0.02.
        assert row["mean_log_return"] == pytest.approx(0.0, abs=1e-9)
        assert row["stdev_log_return"] == pytest.approx(0.02, abs=1e-3)
        assert row["vol_daily_pct"] == pytest.approx(
            0.02 * math.sqrt(96) * 100, rel=0.05)
    finally:
        store.close()


def test_analyze_empty_series(tmp_path):
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        row = hv._analyze_series("BTCUSD", "M15", store)
        assert row["count"] == 0
        assert row["verdict"] == "CHECK"
        assert row["reasons"] == ["no bars in the store"]
    finally:
        store.close()


# --- 3. Bao cao tong hop --------------------------------------------------

def test_build_report_window_coverage(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09)
        rep = hv.build_history_validation_report(
            store, ["EURUSD"], ["M15"], days=1460, now=NOW)
        row = rep["series"]["EURUSD"]["M15"]
        # 121 bar M15 forex trong 4 nam ~ 0.1% cua so yeu cau.
        assert row["coverage_window_pct"] < 50.0
        assert row["verdict"] == "CHECK"
        assert rep["overall_verdict"] == "CHECK"
        assert rep["summary"] == {"total": 1, "ready": 0,
                                  "check": 1, "empty": 0}
        assert rep["window_days"] == 1460
    finally:
        store.close()


def test_build_report_overall_ready(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09)
        rep = hv.build_history_validation_report(
            store, ["EURUSD"], ["M15"], now=NOW)
        assert rep["overall_verdict"] == "READY"
        assert rep["summary"]["ready"] == 1
    finally:
        store.close()


def test_format_contains_sections(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09)
        rep = hv.build_history_validation_report(
            store, ["EURUSD"], ["M15"], days=1460, now=NOW)
        text = hv.format_history_validation_report(rep)
        assert "# DiamondX10 — History Validation Log" in text
        assert "Coverage by symbol" in text
        assert "Data quality" in text
        assert "Return stats" in text
        assert "Next steps" in text
        assert "EURUSD" in text and "M15" in text
        assert "1460" in text
        assert "ai-train --all --days 1460" in text
    finally:
        store.close()


def test_write_report_creates_file(tmp_path, monkeypatch):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    try:
        _seed_alternating(store, "EURUSD", 1.09)
        rep = hv.build_history_validation_report(
            store, ["EURUSD"], ["M15"], days=1460, now=NOW)
        path = hv.write_history_validation_report(
            rep, path=tmp_path / "sub" / "validation.md")
        assert path.exists()
        assert "History Validation Log" in path.read_text(
            encoding="utf-8")
    finally:
        store.close()


# --- 4. Mac dinh 1 nam ------------------------------------------------------

def test_one_year_default():
    assert hv.ONE_YEAR_DAYS == 365
    assert DEFAULT_HISTORY["backfill_days"] == 365


def test_min_bars_scales_with_window():
    """Nguong bar toi thieu giam ti le theo cua so (goc 1460 ngay)."""
    assert hv._min_bars_for_window("M15", 1460) == 20000
    assert hv._min_bars_for_window("M15", 730) == 10000
    assert hv._min_bars_for_window("H1", 730) == 2500
    assert hv._min_bars_for_window("D1", 730) == 400
    assert hv._min_bars_for_window("M15", 365) == 5000
    assert hv._min_bars_for_window("H1", 365) == 1250
    assert hv._min_bars_for_window("D1", 365) == 200
    assert hv._min_bars_for_window("M15") == 20000
    assert hv._min_bars_for_window("M15", None) == 20000


# --- 5. CLI -----------------------------------------------------------------

def test_cli_validate_history(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(hv, "MIN_BARS", {"M15": 10, "H1": 5, "D1": 2})
    store = HistoryStore(str(tmp_path / "history.db"))
    _seed_alternating(store, "EURUSD", 1.09)
    store.close()
    monkeypatch.setattr("diamondx10.__main__.load_config",
                        lambda: _cfg(tmp_path))
    out = tmp_path / "validation.md"
    rc = main(["validate-history", "--symbol", "EURUSD",
               "--timeframe", "M15", "--days", "1460",
               "--out", str(out)])
    assert rc == 0
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert "EURUSD" in text and "M15" in text
    assert "Validation log written" in capsys.readouterr().out


def test_cli_backfill_writes_validation_log(tmp_path, monkeypatch,
                                           capsys):
    """Backfill qua main() voi feed gia -> rc 0 + log kiem dinh
    duoc ghi (duong dan mac dinh duoc monkeypatch ve tmp)."""
    from test_backfill import FakeFeed, make_bars

    monkeypatch.setattr("diamondx10.__main__.load_config",
                        lambda: _cfg(tmp_path))
    monkeypatch.setattr(
        "diamondx10.history_validation.DEFAULT_VALIDATION_LOG_PATH",
        tmp_path / "backfill-validation.md")
    feed = FakeFeed(make_bars(10))
    monkeypatch.setattr("diamondx10.__main__._mt5_feed_for_symbol",
                        lambda cfg, symbol, mt5_module=None: feed)
    rc = main(["backfill", "--symbol", "EURUSD",
               "--timeframe", "M15", "--days", "30"])
    assert rc in (0, None)  # main() tra None khi backfill thanh cong
    log = tmp_path / "backfill-validation.md"
    assert log.exists()
    text = log.read_text(encoding="utf-8")
    assert "EURUSD" in text
    assert "Validation log written" in capsys.readouterr().out
