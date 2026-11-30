"""Smoke test cho CLI history (tich hop Phase C): import-bars +
backtest/compare/sweep --source history, tren du lieu mo phong
xuat ra CSV roi nhap lai vao kho tam (khong cham data/history.db that).
"""
from datetime import datetime, timezone

import diamondx10.__main__ as cli
from diamondx10.__main__ import main
from diamondx10.data.history import HistoryStore


def _fill_october_bars(db):
    """200 bar M15 tu 2026-10-01 00:00 UTC (moi 15 phut) vao kho tam."""
    base = int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp())
    bars = []
    for i in range(200):
        close = 100.0 + (i % 10) * 0.1
        bars.append({"time": base + i * 900, "open": close - 0.02,
                     "high": close + 0.05, "low": close - 0.05,
                     "close": close, "volume": 10.0})
    with HistoryStore(str(db)) as store:
        store.upsert_bars("EURUSD", "M15", bars)


def _patch_store(monkeypatch, tmp_path):
    db = tmp_path / "history.db"

    def _store(cfg):
        return HistoryStore(str(db))

    monkeypatch.setattr(cli, "_history_store", _store)
    return db


def test_import_bars_then_backtest_history(tmp_path, monkeypatch, capsys):
    _patch_store(monkeypatch, tmp_path)
    out_dir = tmp_path / "exports"
    rc = main(["export-bars", "--desk", "forex", "--from", "simulated",
               "--out", str(out_dir)])
    assert rc in (0, None)
    csv_file = out_dir / "EURUSD_M15.csv"
    assert csv_file.exists()
    rc = main(["import-bars", "--file", str(csv_file), "--symbol", "EURUSD",
               "--timeframe", "M15"])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "OK: imported" in out
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD"])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "DU LIEU THAT" in out  # tieu de DU LIEU THAT — MT5 DEMO


def test_backtest_history_empty_store_fails_cleanly(tmp_path, monkeypatch,
                                                   capsys):
    _patch_store(monkeypatch, tmp_path)
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD"])
    assert rc == 1
    out = capsys.readouterr().out
    assert "ERROR" in out


def test_backtest_history_from_to_filters_window(tmp_path, monkeypatch,
                                                 capsys):
    # 200 bar: 2026-10-01 00:00 -> 2026-10-03 01:45 UTC; rieng ngay
    # 2026-10-01 co 96 bar (00:00-23:45).
    db = _patch_store(monkeypatch, tmp_path)
    _fill_october_bars(db)
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD", "--from", "2026-10-01",
               "--to", "2026-10-01"])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "DU LIEU THAT" in out
    assert "bars: 96 " in out
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD"])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "bars: 200 " in out
    # Walk-forward cung nhan --from/--to (2 ngay = 192 bar).
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD", "--walk-forward",
               "--from", "2026-10-01", "--to", "2026-10-02",
               "--train-bars", "60", "--test-bars", "20"])
    assert rc in (0, None)


def test_backtest_history_from_after_to_fails(tmp_path, monkeypatch, capsys):
    _patch_store(monkeypatch, tmp_path)
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD", "--from", "2026-10-02",
               "--to", "2026-10-01"])
    assert rc == 1
    assert "ERROR" in capsys.readouterr().out


def test_backtest_history_bad_from_date_fails(tmp_path, monkeypatch, capsys):
    _patch_store(monkeypatch, tmp_path)
    rc = main(["backtest", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD", "--from", "01/10/2026"])
    assert rc == 1
    assert "ERROR" in capsys.readouterr().out


def test_backtest_from_to_needs_history_source(tmp_path, monkeypatch, capsys):
    rc = main(["backtest", "--desk", "forex",
               "--from", "2026-10-01"])
    assert rc == 1
    assert "ERROR" in capsys.readouterr().out


def test_compare_history_uses_store(tmp_path, monkeypatch, capsys):
    _patch_store(monkeypatch, tmp_path)
    out_dir = tmp_path / "exports"
    main(["export-bars", "--desk", "forex", "--from", "simulated",
          "--out", str(out_dir)])
    main(["import-bars", "--file", str(out_dir / "EURUSD_M15.csv"),
          "--symbol", "EURUSD", "--timeframe", "M15"])
    rc = main(["compare", "--desk", "forex", "--source", "history",
               "--symbol", "EURUSD"])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "default" in out
