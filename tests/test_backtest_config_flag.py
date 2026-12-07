"""Test cho `backtest --config PATH` (v63) + file config.ftmo1.yaml.

--config cho phep kiem chung 1 rule chua nam trong config live
(vd XA-M1.FTMO1) ma khong sua config.yaml: backtest nap config tu
file chi dinh; file thieu thi loi LOUD (khong roi ve mac dinh).
"""
from datetime import datetime, timezone
from pathlib import Path

import diamondx10.__main__ as cli
from diamondx10.__main__ import main
from diamondx10.config import load_config
from diamondx10.data.history import HistoryStore

REPO = Path(__file__).resolve().parents[1]


def _fill_bars(db, symbol="XAUUSD", n=200):
    base = int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp())
    bars = []
    for i in range(n):
        close = 2000.0 + (i % 10) * 0.5
        bars.append({"time": base + i * 900, "open": close - 0.2,
                     "high": close + 0.5, "low": close - 0.5,
                     "close": close, "volume": 10.0})
    with HistoryStore(str(db)) as store:
        store.upsert_bars(symbol, "M15", bars)


def _patch_store(monkeypatch, tmp_path):
    db = tmp_path / "history.db"

    def _store(cfg):
        return HistoryStore(str(db))

    monkeypatch.setattr(cli, "_history_store", _store)
    return db


def _tmp_config(tmp_path, capital=7777):
    """Ban sao config.example.yaml voi von desk xauusd khac han —
    dau vet de biet chac backtest da nap file nay."""
    text = (REPO / "config.example.yaml").read_text(encoding="utf-8")
    old = 'xauusd: {manager: "Yumi", capital_usd: 2500}'
    assert old in text
    text = text.replace(old,
                        f'xauusd: {{manager: "Yumi", capital_usd: {capital}}}')
    path = tmp_path / "cfg-test.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_backtest_config_flag_loads_given_file(tmp_path, monkeypatch,
                                               capsys):
    db = _patch_store(monkeypatch, tmp_path)
    _fill_bars(db)
    cfg_path = _tmp_config(tmp_path)
    rc = main(["backtest", "--desk", "xauusd", "--source", "history",
               "--symbol", "XAUUSD", "--config", str(cfg_path)])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "von desk: 7777 USD" in out


def test_backtest_without_config_uses_default_capital(tmp_path,
                                                      monkeypatch, capsys):
    db = _patch_store(monkeypatch, tmp_path)
    _fill_bars(db)
    rc = main(["backtest", "--desk", "xauusd", "--source", "history",
               "--symbol", "XAUUSD"])
    assert rc in (0, None)
    out = capsys.readouterr().out
    assert "von desk: 7777 USD" not in out


def test_backtest_config_missing_file_fails_loudly(tmp_path, monkeypatch,
                                                   capsys):
    _patch_store(monkeypatch, tmp_path)
    missing = tmp_path / "khong-co-file-nay.yaml"
    rc = main(["backtest", "--desk", "xauusd", "--source", "history",
               "--symbol", "XAUUSD", "--config", str(missing)])
    assert rc == 1
    out = capsys.readouterr().out
    assert "ERROR" in out
    assert "khong tim thay file" in out


def test_ftmo1_config_file_contents():
    """config.ftmo1.yaml ship trong repo: dung tham so XA-M1.FTMO1,
    khong morning gate cho XAUUSD, giu 3 rule D1, risk 1.5 — va
    moi thu con lai giong config.example.yaml."""
    ft = load_config(str(REPO / "config.ftmo1.yaml"))
    base = load_config(str(REPO / "config.example.yaml"))

    assert ft["strategy"]["per_symbol"]["XAUUSD"] == {
        "sma_fast": 10, "sma_slow": 34, "rsi_buy_low": 50,
        "rsi_buy_high": 75, "rsi_sell_low": 30, "rsi_sell_high": 45,
        "rsi_extreme_high": 85, "rsi_extreme_low": 15,
        "atr_sl_mult": 3.0, "tp_mult": 2.0, "trail_mult": 2.0,
        "trailing_enabled": 0, "max_hold_bars": 144, "adx_min": 35,
        "min_atr_pct": 0.0003}

    def scoped(cfg, symbol):
        return [r for r in cfg["strategy"]["soft_rules"]
                if (r.get("scope") or {}).get("symbol") == symbol]

    rules = scoped(ft, "XAUUSD")
    assert [r["name"] for r in rules] == [
        "xauusd-d1-regime-filter", "xauusd-d1-persist-gate",
        "xauusd-d1-adx-gate"]
    assert all(r["effect"] == "block" for r in rules)
    # Rule cua symbol khac giu nguyen (khong anh huong desk xauusd).
    assert scoped(ft, "EURUSD") == scoped(base, "EURUSD")
    assert scoped(ft, "BTCUSD") == scoped(base, "BTCUSD")

    assert ft["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5
    # Tu v66 (muc 98): config live (base) DA ap dung FTMO1 nen
    # risk XAUUSD cua base cung la 1.5 (truoc v66 la 10.0).
    assert base["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5
    # Kho lich su van la data/history.db nhu config live.
    assert ft["history"]["db_path"] == base["history"]["db_path"]
    # Params symbol khac khong doi.
    for symbol, params in base["strategy"]["per_symbol"].items():
        if symbol != "XAUUSD":
            assert ft["strategy"]["per_symbol"][symbol] == params
