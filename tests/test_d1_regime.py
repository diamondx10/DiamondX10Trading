"""Test regime D1 cho A3 (muc 87) — resample H1->D1, trang thai D1,
condition d1_countertrend, va tich hop vao signal / backtest.

Dinh nghia GOC (hunt F1 regime.py): trang thai ngay D dung close
ngay D-1 so voi SMA20 cac close ngay; thieu du lieu -> 'flat'.

Them follow-up hunt 2026-12-05: D1QuantitiesIndex (ADX14 D1 +
persist trang thai) + 2 condition moi d1_adx_min / d1_persist_min
(loc regime D1 — chan khi ADX D1 thap / trang thai moi doi).
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from diamondx10.backtest import _run_segment
from diamondx10.models.quant import adx as repo_adx
from diamondx10.models.quant import adx_series as repo_adx_series
from diamondx10.multitimeframe import (
    D1QuantitiesIndex,
    D1RegimeIndex,
    d1_regime_state,
    d1_regimes_for_periods,
    resample_daily,
)
from diamondx10.signals import generate_signals
from diamondx10.strategies.base import Strategy
from diamondx10.strategies.soft_rules import (
    evaluate_condition,
    validate_condition,
)

D1_RULE = {"name": "xauusd-d1-regime-filter",
           "scope": {"symbol": "XAUUSD"},
           "effect": "block",
           "condition": {"type": "d1_countertrend", "sma_period": 20}}


def _epoch(year, month, day, hour=0, minute=0):
    return int(datetime(year, month, day, hour, minute,
                        tzinfo=timezone.utc).timestamp())


def _h1_bars(days, close_start=1000.0, close_step=10.0, base_hour=0):
    """Bar H1 gia: moi ngay 24 bar, close tang deu close_step/ngay."""
    bars = []
    for d in range(days):
        for h in range(24):
            t = _epoch(2025, 1, 1, base_hour) + (d * 24 + h) * 3600
            c = close_start + d * close_step + h * 0.1
            bars.append({"time": t, "open": c - 0.05, "high": c + 0.05,
                         "low": c - 0.05, "close": c})
    return bars


def _daily_bars(n_days, close_start=1000.0, close_step=10.0):
    """Bar D1 truc tiep (dung cho test state): close tang deu."""
    return [{"time": _epoch(2025, 1, 1) + d * 86400,
             "open": close_start + d * close_step,
             "high": close_start + d * close_step + 1,
             "low": close_start + d * close_step - 1,
             "close": close_start + d * close_step}
            for d in range(n_days)]


def _sell_closes():
    """Anh xa nguoc cua fixture BUY (RSI ~40, SMA5 < SMA20 -> SELL)."""
    out = [100.0]
    for d in [-1] * 6 + [-0.75, 2 / 3] * 6 + [-0.75, -0.75]:
        out.append(round(out[-1] + d, 6))
    return out


def _m15_sell_bars(n=120, start_day=10):
    """Bar M15 co time epoch (ngay 2025-02-10 tro di), gia giam dan
    theo pattern SELL lap lai — tin hieu tho la SELL."""
    closes = []
    while len(closes) < n:
        closes.extend(_sell_closes()[1:])
    closes = closes[:n]
    base = _epoch(2025, 2, start_day, 7, 0)
    return [{"time": base + i * 900, "open": c, "high": c + 0.5,
             "low": c - 0.5, "close": c} for i, c in enumerate(closes)]


def _strategy_with_d1_rule():
    params = {"sma_fast": 5, "sma_slow": 20, "rsi_period": 14,
              "rsi_buy_low": 50, "rsi_buy_high": 70,
              "rsi_sell_low": 30, "rsi_sell_high": 50,
              "rsi_extreme_high": 80, "rsi_extreme_low": 20,
              "atr_period": 14, "atr_sl_mult": 1.5, "tp_mult": 2.0,
              "trail_mult": 1.5, "trailing_enabled": 0,
              "max_hold_bars": 0, "adx_min": 0, "min_atr_pct": 0.0}
    return Strategy(params=params, soft_rules=[dict(D1_RULE)])


# --- resample_daily -------------------------------------------------------
def test_resample_daily_groups_h1_by_utc_date():
    h1 = _h1_bars(3)
    daily = resample_daily(h1)
    assert len(daily) == 3
    assert [d["date"] for d in daily] == [
        "2025-01-01", "2025-01-02", "2025-01-03"]
    # Ngay 1: open = mo bar H1 dau, close = dong bar H1 cuoi.
    assert daily[0]["open"] == pytest.approx(1000.0 - 0.05)
    assert daily[0]["close"] == pytest.approx(1000.0 + 23 * 0.1)
    assert daily[0]["high"] == pytest.approx(1000.0 + 23 * 0.1 + 0.05)
    assert daily[0]["low"] == pytest.approx(1000.0 - 0.05)
    assert resample_daily([]) == []
    assert resample_daily(None) == []


# --- d1_regime_state ------------------------------------------------------
def test_d1_state_up_down_flat_by_prev_close_vs_sma20():
    # Close tang deu: close(D-1) > SMA20 -> up (tu ngay thu 21).
    daily = _daily_bars(30)
    assert d1_regime_state(daily, _epoch(2025, 1, 22), 20) == "up"
    # Close giam deu: close(D-1) < SMA20 -> down.
    daily_down = _daily_bars(30, close_step=-10.0)
    assert d1_regime_state(daily_down, _epoch(2025, 1, 22), 20) == "down"
    # Close phang: close == SMA -> flat.
    daily_flat = _daily_bars(30, close_step=0.0)
    assert d1_regime_state(daily_flat, _epoch(2025, 1, 22), 20) == "flat"


def test_d1_state_uses_prev_day_only_no_lookahead():
    # Bar ngay D (2025-01-22) co close rat cao nhung trang thai ngay D
    # chi dung bar qua D-1: them bar ngay D khong doi ket qua.
    daily = _daily_bars(25)
    epoch = _epoch(2025, 1, 22, 12, 0)
    before = d1_regime_state(daily, epoch, 20)
    daily_today = daily + [{"time": _epoch(2025, 1, 22),
                            "open": 9999.0, "high": 9999.0,
                            "low": 9999.0, "close": 9999.0}]
    assert d1_regime_state(daily_today, epoch, 20) == before


def test_d1_state_flat_when_sma_unavailable_or_no_data():
    daily = _daily_bars(19)  # chua du 20 close
    assert d1_regime_state(daily, _epoch(2025, 1, 20), 20) == "flat"
    assert d1_regime_state([], _epoch(2025, 1, 22), 20) == "flat"
    assert d1_regime_state(None, _epoch(2025, 1, 22), 20) == "flat"
    assert d1_regime_state(_daily_bars(30), None, 20) == "flat"
    assert d1_regime_state(_daily_bars(30), "not-a-time", 20) == "flat"


def test_d1_regimes_for_periods():
    daily = _daily_bars(60)
    # Ngay 2025-03-01: 59 close truoc do -> du ca SMA20 va SMA50.
    out = d1_regimes_for_periods(daily, _epoch(2025, 3, 1), [20, 50])
    assert out == {20: "up", 50: "up"}
    assert d1_regimes_for_periods(daily, _epoch(2025, 3, 1), []) == {}


def test_d1_index_matches_state_function_every_day():
    daily = resample_daily(_h1_bars(60))
    idx = D1RegimeIndex(daily, 20)
    for d in range(1, 61):
        epoch = _epoch(2025, 1, 1) + (d - 1) * 86400 + 43200
        assert idx.state_at(epoch) == d1_regime_state(daily, epoch, 20)
    # Ngay truoc bar D1 dau tien -> flat.
    assert idx.state_at(_epoch(2024, 12, 15)) == "flat"
    assert D1RegimeIndex([], 20).state_at(_epoch(2025, 1, 22)) == "flat"


def test_d1_index_matches_state_on_date_without_bar():
    # Bo 1 ngay giua (khong co bar): trang thai ngay do = trang thai
    # tinh tu cac close truoc do, giong d1_regime_state.
    daily = [b for b in _daily_bars(40)
             if b["time"] != _epoch(2025, 1, 25)]
    idx = D1RegimeIndex(daily, 20)
    epoch = _epoch(2025, 1, 25, 12, 0)
    assert idx.state_at(epoch) == d1_regime_state(daily, epoch, 20) == "up"


# --- validate_condition ---------------------------------------------------
def test_validate_d1_countertrend_good_and_bad():
    validate_condition({"type": "d1_countertrend", "sma_period": 20},
                       "ok")
    validate_condition({"type": "d1_countertrend", "sma_period": 50},
                       "ok")
    for bad in ({"type": "d1_countertrend"},
                {"type": "d1_countertrend", "sma_period": 1},
                {"type": "d1_countertrend", "sma_period": 251},
                {"type": "d1_countertrend", "sma_period": "20"},
                {"type": "d1_countertrend", "sma_period": 20.5},
                {"type": "d1_countertrend", "sma_period": 20,
                 "extra": 1}):
        with pytest.raises(ValueError):
            validate_condition(bad, "bad")


# --- evaluate_condition ---------------------------------------------------
def _cond():
    return {"type": "d1_countertrend", "sma_period": 20}


def test_evaluate_d1_countertrend_blocks_only_counter_trend():
    cond = _cond()
    # Regime up: SELL bi chan, BUY khong.
    assert evaluate_condition(cond, {"d1_regimes": {20: "up"}},
                              "SELL") is True
    assert evaluate_condition(cond, {"d1_regimes": {20: "up"}},
                              "BUY") is False
    # Regime down: BUY bi chan, SELL khong.
    assert evaluate_condition(cond, {"d1_regimes": {20: "down"}},
                              "BUY") is True
    assert evaluate_condition(cond, {"d1_regimes": {20: "down"}},
                              "SELL") is False
    # Flat / thieu regime / thieu action: khong chan (fail-open).
    assert evaluate_condition(cond, {"d1_regimes": {20: "flat"}},
                              "SELL") is False
    assert evaluate_condition(cond, {"d1_regimes": {20: "flat"}},
                              "BUY") is False
    assert evaluate_condition(cond, {"d1_regimes": {}}, "SELL") is False
    assert evaluate_condition(cond, {}, "SELL") is False
    assert evaluate_condition(cond, {"d1_regimes": {20: "up"}},
                              None) is False
    assert evaluate_condition(cond, {"d1_regimes": {20: "up"}},
                              "HOLD") is False
    # Chu ky khac trong ctx khong anh huong rule nay.
    assert evaluate_condition(cond, {"d1_regimes": {50: "up"}},
                              "SELL") is False


# --- Strategy.signal + generate_signals ----------------------------------
def test_strategy_signal_d1_blocks_counter_trend_only():
    strat = _strategy_with_d1_rule()
    bars = _m15_sell_bars()
    raw_action, _, _ = Strategy(params=strat.params,
                                soft_rules=[]).signal(bars)
    assert raw_action == "SELL"  # fixture phai ra SELL tho truoc
    # Regime up -> SELL bi chan.
    action, reason, levels = strat.signal(bars, d1_regimes={20: "up"})
    assert action == "HOLD"
    assert levels is None
    assert "xauusd-d1-regime-filter" in reason
    # Regime down -> SELL cung huong, khong chan.
    action, _, levels = strat.signal(bars, d1_regimes={20: "down"})
    assert action == "SELL"
    assert levels is not None
    # Flat / khong co regime -> khong chan.
    assert strat.signal(bars, d1_regimes={20: "flat"})[0] == "SELL"
    assert strat.signal(bars, d1_regimes=None)[0] == "SELL"
    assert strat.signal(bars)[0] == "SELL"


def test_generate_signals_d1_regime_threaded():
    strat = _strategy_with_d1_rule()
    bars = _m15_sell_bars()
    sig = generate_signals("xauusd", bars,
                           strategies={"xauusd": strat},
                           d1_regimes={20: "up"})
    assert sig["action"] == "HOLD"
    sig = generate_signals("xauusd", bars,
                           strategies={"xauusd": strat},
                           d1_regimes={20: "down"})
    assert sig["action"] == "SELL"


# --- Config shipped (config.example.yaml) ---------------------------------
def test_shipped_config_has_r2_rules_and_c1_params_unchanged():
    # Ten test giu tu v54 (R2). Tu v60 (muc 94): XA-M1 thay R2 —
    # cong sang + ca 3 rule D1 (them d1-adx-gate) + params XA-M1.
    # Tu v66 (muc 98): XA-M1.FTMO1 thay XA-M1 — cong sang XAUUSD
    # GO, chi con 3 rule D1 + params FTMO1. Tu v77 (muc 108):
    # XA-AW1 — 3 rule D1 + 2 cong khung gio thuc + params AW1.
    from diamondx10.config import load_config
    from diamondx10.strategies.soft_rules import resolve_soft_rules

    repo = Path(__file__).resolve().parents[1]
    cfg = load_config(str(repo / "config.example.yaml"))
    rules = resolve_soft_rules(cfg, "xauusd", "XAUUSD")
    names = [r["name"] for r in rules]
    assert names == ["xauusd-d1-regime-filter",
                     "xauusd-d1-persist-gate", "xauusd-d1-adx-gate",
                     "xauusd-awake-window-sgt",
                     "xauusd-awake-window-et"]
    d1 = rules[0]
    assert d1["condition"] == {"type": "d1_countertrend", "sma_period": 20}
    assert d1["effect"] == "block"
    assert d1["scope"] == {"symbol": "XAUUSD"}
    persist = rules[1]
    assert persist["condition"] == {"type": "d1_persist_min", "days": 3}
    assert persist["effect"] == "block"
    assert persist["scope"] == {"symbol": "XAUUSD"}
    adx_gate = rules[2]
    assert adx_gate["condition"] == {"type": "d1_adx_min", "value": 20}
    assert adx_gate["effect"] == "block"
    assert adx_gate["scope"] == {"symbol": "XAUUSD"}
    # Params XA-AW1 (muc 108) — thay params FTMO1 cua muc 98.
    xau = cfg["strategy"]["per_symbol"]["XAUUSD"]
    assert (xau["atr_sl_mult"], xau["tp_mult"], xau["trailing_enabled"],
            xau["max_hold_bars"], xau["adx_min"]) == (3.0, 2.5, 0, 72, 35)
    assert (xau["sma_fast"], xau["sma_slow"]) == (12, 34)


# --- Live process_symbol + D1 (muc 87 — A3) ------------------------------
# Feed/MT5 gia + tmp decisions (mau test_live / test_live_mtf).


def _epoch_bars(closes, day=10, hour=9):
    base = _epoch(2025, 2, day, hour, 0)
    return [{"time": base + i * 900, "open": c, "high": c + 0.5,
             "low": c - 0.5, "close": c} for i, c in enumerate(closes)]


def _cfg_d1_only():
    """Cfg toi thieu cho test live: param don gian (khong phu thuoc
    ADX) + CHI rule D1 (khong cong phien, khong loc H1)."""
    from diamondx10.config import load_config

    cfg = load_config()
    cfg["timeframes"] = {"entry": "M15", "trend": "H1", "timing": "M5",
                         "trend_enabled": False, "timing_enabled": False,
                         "htf_adx_min": 20, "trend_bars": 60}
    per = cfg["strategy"].setdefault("per_symbol", {})
    per["XAUUSD"] = {"sma_fast": 5, "sma_slow": 20, "rsi_buy_low": 50,
                     "rsi_buy_high": 70, "rsi_sell_low": 30,
                     "rsi_sell_high": 50, "rsi_extreme_high": 80,
                     "rsi_extreme_low": 20, "atr_sl_mult": 1.5,
                     "tp_mult": 2.0, "trailing_enabled": 0,
                     "max_hold_bars": 0, "adx_min": 0, "min_atr_pct": 0.0}
    cfg["strategy"]["soft_rules"] = [dict(D1_RULE)]
    return cfg


@pytest.fixture
def _tmp_decisions(monkeypatch, tmp_path):
    from diamondx10 import decisions

    log_path = tmp_path / "decisions-log.csv"
    state_path = tmp_path / "equity-state.json"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    return log_path, state_path


def _call_xauusd(cfg, mt5, feed, outcome_path, **kwargs):
    from diamondx10.live import process_symbol
    from test_live import make_guard

    return process_symbol(
        cfg, "xauusd", "XAUUSD", feed=feed, mt5=mt5,
        account=mt5.account_info(), server="Exness-MT5Trial7",
        manager="Yumi", guard=make_guard(), positions=[],
        volume=0.01, per_symbol_cap=2500.0,
        outcome_store=outcome_path, **kwargs)


def test_live_d1_blocks_counter_trend_sell(_tmp_decisions, tmp_path):
    from test_live import FakeLiveFeed, FakeMT5Live

    cfg = _cfg_d1_only()
    mt5 = FakeMT5Live()
    feed = FakeLiveFeed(_epoch_bars(_sell_closes()), latest=95.0, mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path,
                          d1_bars=_daily_bars(45))
    assert result["status"] == "HELD"
    assert "xauusd-d1-regime-filter" in result["reason"]
    assert mt5.sent_orders == []


def test_live_d1_allows_aligned_sell(_tmp_decisions, tmp_path):
    from test_live import FakeLiveFeed, FakeMT5Live

    cfg = _cfg_d1_only()
    mt5 = FakeMT5Live()
    feed = FakeLiveFeed(_epoch_bars(_sell_closes()), latest=95.0, mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path,
                          d1_bars=_daily_bars(45, close_step=-10.0))
    assert result["status"] == "TRADED"
    assert result["action"] == "SELL"


def test_live_d1_missing_bars_warns_and_runs(_tmp_decisions, tmp_path,
                                             capsys):
    from test_live import FakeLiveFeed, FakeMT5Live

    cfg = _cfg_d1_only()
    mt5 = FakeMT5Live()
    # Feed khong co bars_for_days -> khong lay duoc bar D1.
    feed = FakeLiveFeed(_epoch_bars(_sell_closes()), latest=95.0, mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path)
    assert result["status"] == "TRADED"
    assert "D1" in capsys.readouterr().out


def test_live_d1_fetched_from_feed(_tmp_decisions, tmp_path):
    from test_live import FakeMT5Live
    from test_live_mtf import FakeMTFFeed

    cfg = _cfg_d1_only()
    mt5 = FakeMT5Live()
    # bars_for_days tra bar D1 (up) cho ca H1 lan D1; loc H1 tat
    # nen chi loc D1 tac dong.
    feed = FakeMTFFeed(_epoch_bars(_sell_closes()), 95.0,
                       _daily_bars(45), mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path)
    assert result["status"] == "HELD"
    assert "xauusd-d1-regime-filter" in result["reason"]
    assert mt5.sent_orders == []


# --- TA sync phoi D1 (muc 103, v72) --------------------------------------

def _cfg_d1_full():
    """Cfg nhu _cfg_d1_only + ca 3 rule D1 cua FTMO1 (regime + persist
    + adx) de luong D1 (d1_adx) cung duoc tinh."""
    cfg = _cfg_d1_only()
    cfg["strategy"]["soft_rules"] = [
        dict(D1_RULE),
        {"name": "xauusd-d1-persist-gate", "scope": {"symbol": "XAUUSD"},
         "effect": "block",
         "condition": {"type": "d1_persist_min", "days": 3}},
        {"name": "xauusd-d1-adx-gate", "scope": {"symbol": "XAUUSD"},
         "effect": "block",
         "condition": {"type": "d1_adx_min", "value": 20}},
    ]
    return cfg


def test_live_ta_sync_record_carries_d1_trend(_tmp_decisions, tmp_path):
    from test_live import FakeLiveFeed, FakeMT5Live

    cfg = _cfg_d1_only()
    mt5 = FakeMT5Live()
    feed = FakeLiveFeed(_epoch_bars(_sell_closes()), latest=95.0, mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path,
                          d1_bars=_daily_bars(45))
    ind = result["ta_sync"]["indicators"]
    # Bar D1 tang deu -> regime 'up' — cung gia tri soft rule da dung.
    assert ind["d1_trend"] == "up"
    # Cfg chi co rule regime -> chua tinh luong D1 -> d1_adx null.
    assert ind["d1_adx"] is None


def test_live_ta_sync_record_carries_d1_adx(_tmp_decisions, tmp_path):
    from test_live import FakeLiveFeed, FakeMT5Live

    cfg = _cfg_d1_full()
    mt5 = FakeMT5Live()
    feed = FakeLiveFeed(_epoch_bars(_sell_closes()), latest=95.0, mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path,
                          d1_bars=_daily_bars(45))
    ind = result["ta_sync"]["indicators"]
    assert ind["d1_trend"] == "up"
    assert isinstance(ind["d1_adx"], float) and ind["d1_adx"] > 0


def test_live_ta_sync_record_d1_null_when_bars_missing(_tmp_decisions,
                                                       tmp_path):
    from test_live import FakeLiveFeed, FakeMT5Live

    cfg = _cfg_d1_full()
    mt5 = FakeMT5Live()
    feed = FakeLiveFeed(_epoch_bars(_sell_closes()), latest=95.0, mt5=mt5)
    outcome_path = tmp_path / "signal-outcomes.jsonl"
    result = _call_xauusd(cfg, mt5, feed, outcome_path)
    ind = result["ta_sync"]["indicators"]
    assert ind["d1_trend"] is None and ind["d1_adx"] is None
    assert result["status"] == "TRADED"  # fail-open nhu chinh soft rule


def test_run_segment_d1_blocks_counter_trend_trade():
    strat = _strategy_with_d1_rule()
    bars = _m15_sell_bars(n=200)
    kwargs = dict(symbol="XAUUSD", capital=2500.0, risk_pct=10.0,
                  contract_size=100.0, fee_pct=0.0, slippage_pct=0.0,
                  cfg=None, desk="xauusd")
    # Khong co regime D1: co ca lenh SELL (nguoc trend D1) va BUY.
    plain = _run_segment(strat, bars, **kwargs)
    plain_sells = [t for t in plain["trades"]
                   if t["direction"] == "SELL"]
    assert len(plain_sells) >= 1
    # Regime up (close D1 tang deu) trong suot doan: SELL bi chan het,
    # BUY cung huong van mo binh thuong.
    daily = resample_daily(_h1_bars(60))
    idx = D1RegimeIndex(daily, 20)
    blocked = _run_segment(strat, bars, d1_indexes={20: idx}, **kwargs)
    assert [t for t in blocked["trades"]
            if t["direction"] == "SELL"] == []
    assert len([t for t in blocked["trades"]
                if t["direction"] == "BUY"]) >= 1
    # Regime down: BUY bi chan het, SELL cung huong van mo.
    daily_down = resample_daily(_h1_bars(60, close_step=-10.0))
    idx_down = D1RegimeIndex(daily_down, 20)
    allowed = _run_segment(strat, bars, d1_indexes={20: idx_down},
                           **kwargs)
    assert [t for t in allowed["trades"]
            if t["direction"] == "BUY"] == []
    assert len([t for t in allowed["trades"]
                if t["direction"] == "SELL"]) >= 1


# --- adx_series (models.quant) -------------------------------------------
def test_adx_series_last_equals_adx_and_first_14_none():
    bars = _daily_bars(40)
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    closes = [b["close"] for b in bars]
    series = repo_adx_series(highs, lows, closes)
    assert len(series) == 40
    assert series[:14] == [None] * 14
    assert series[-1] == repo_adx(highs, lows, closes)
    assert repo_adx_series([], [], []) == []
    assert repo_adx_series(highs[:10], lows[:10], closes[:10])[-1] is None


# --- D1QuantitiesIndex ----------------------------------------------------
def _quant_from_daily(n_days, close_step=10.0, close_start=1000.0):
    return D1QuantitiesIndex(_daily_bars(n_days, close_start,
                                         close_step))


def test_d1_quantities_adx_matches_repo_adx_on_prefix():
    """ADX D1 cua index == adx() tren chuoi prefix den ngay do
    (EWM nhan qua — gia tri tai i chi phu thuoc cac bar <= i)."""
    idx = _quant_from_daily(40)
    bars = _daily_bars(40)
    for k in range(15, 40):
        epoch = _epoch(2025, 1, 1) + k * 86400
        got = idx.adx_at(epoch)
        want = repo_adx([b["high"] for b in bars[:k]],
                        [b["low"] for b in bars[:k]],
                        [b["close"] for b in bars[:k]])
        assert got is not None and want is not None
        assert abs(got - want) < 1e-9


def test_d1_quantities_persist_runs_and_first_day():
    # 40 ngay tang deu: state flat ngay 0-19 (20 ngay dau ep flat
    # nhu replica), up ngay 20-39.
    idx = _quant_from_daily(40)
    # Ngay dau tien: chua co ngay dong nao -> persist 0, ADX None.
    assert idx.persist_at(_epoch(2025, 1, 1)) == 0
    assert idx.adx_at(_epoch(2025, 1, 1)) is None
    # Ngay 22/1 (dong ngay 0-20): chuoi up dai 1 (chi ngay 20).
    assert idx.persist_at(_epoch(2025, 1, 22)) == 1
    # Ngay 10/2 (dong ngay 0-39): up dai 20.
    assert idx.persist_at(_epoch(2025, 2, 10)) == 20
    # Cung ngay nhung gio khac nhau -> cung persist (tinh theo ngay).
    assert idx.persist_at(_epoch(2025, 2, 10, 15, 30)) == 20
    # Doi chieu tung ngay voi state tinh truc tiep tu close + SMA20
    # (cung dinh nghia replica: 20 ngay dau ep flat) + dem chuoi
    # bang tay. Luu y: khong dung d1_regime_state lam chuan o day —
    # ham do tra 'up' ngay co du 20 close (ngay 20), con replica ep
    # flat den het ngay 19; chenh nhau dung 1 ngay bien, khong anh
    # huong so lieu validation (cua so mo rong 90 ngay).
    bars = _daily_bars(40)
    closes = [b["close"] for b in bars]
    raw = []
    for i in range(40):
        if i < 20:
            raw.append("flat")
        else:
            sma20 = sum(closes[i - 19:i + 1]) / 20
            raw.append("up" if closes[i] > sma20
                       else "down" if closes[i] < sma20 else "flat")
    for k in range(1, 40):
        run = 1
        for j in range(k - 2, -1, -1):
            if raw[j] == raw[k - 1]:
                run += 1
            else:
                break
        assert idx.persist_at(_epoch(2025, 1, 1) + k * 86400) == run, k


def test_d1_quantities_empty_and_flat_bars():
    idx = D1QuantitiesIndex([])
    assert idx.adx_at(_epoch(2025, 1, 10)) is None
    assert idx.persist_at(_epoch(2025, 1, 10)) is None
    # Bar D1 phang (khong bien dong): ADX = 0, state flat, persist
    # = so ngay da dong.
    flat = D1QuantitiesIndex(_daily_bars(30, close_step=0.0))
    assert flat.adx_at(_epoch(2025, 1, 31)) == 0.0
    assert flat.persist_at(_epoch(2025, 1, 31)) == 30


# --- validate / evaluate: d1_adx_min + d1_persist_min ---------------------
def test_validate_d1_adx_min_and_persist_min_good_and_bad():
    validate_condition({"type": "d1_adx_min", "value": 20}, "ok")
    validate_condition({"type": "d1_adx_min", "value": 0}, "ok")
    validate_condition({"type": "d1_adx_min", "value": 100}, "ok")
    validate_condition({"type": "d1_persist_min", "days": 3}, "ok")
    validate_condition({"type": "d1_persist_min", "days": 60}, "ok")
    for bad in ({"type": "d1_adx_min"},
                {"type": "d1_adx_min", "value": -1},
                {"type": "d1_adx_min", "value": 101},
                {"type": "d1_adx_min", "value": "20"},
                {"type": "d1_adx_min", "value": 20, "extra": 1},
                {"type": "d1_persist_min"},
                {"type": "d1_persist_min", "days": 0},
                {"type": "d1_persist_min", "days": 61},
                {"type": "d1_persist_min", "days": 3.5},
                {"type": "d1_persist_min", "days": "3"},
                {"type": "d1_persist_min", "days": 3, "extra": 1}):
        with pytest.raises(ValueError):
            validate_condition(bad, "bad")


def test_evaluate_d1_adx_min_blocks_when_weak_only():
    cond = {"type": "d1_adx_min", "value": 20}
    # ADX D1 < 20 -> chan (True); >= 20 -> khong chan.
    assert evaluate_condition(cond, {"d1_adx": 19.99}) is True
    assert evaluate_condition(cond, {"d1_adx": 0.0}) is True
    assert evaluate_condition(cond, {"d1_adx": 20.0}) is False
    assert evaluate_condition(cond, {"d1_adx": 45.0}) is False
    # Thieu du lieu (None) -> khong chan (fail-open).
    assert evaluate_condition(cond, {"d1_adx": None}) is False
    assert evaluate_condition(cond, {}) is False


def test_evaluate_d1_persist_min_blocks_when_too_fresh_only():
    cond = {"type": "d1_persist_min", "days": 3}
    # persist < 3 -> chan (True); >= 3 -> khong chan.
    assert evaluate_condition(cond, {"d1_persist": 0}) is True
    assert evaluate_condition(cond, {"d1_persist": 2}) is True
    assert evaluate_condition(cond, {"d1_persist": 3}) is False
    assert evaluate_condition(cond, {"d1_persist": 20}) is False
    # Thieu du lieu (None) -> khong chan (fail-open).
    assert evaluate_condition(cond, {"d1_persist": None}) is False
    assert evaluate_condition(cond, {}) is False


# --- Strategy.signal + generate_signals (2 condition moi) -----------------
def _strategy_with_regime_rules(rules):
    params = {"sma_fast": 5, "sma_slow": 20, "rsi_period": 14,
              "rsi_buy_low": 50, "rsi_buy_high": 70,
              "rsi_sell_low": 30, "rsi_sell_high": 50,
              "rsi_extreme_high": 80, "rsi_extreme_low": 20,
              "atr_period": 14, "atr_sl_mult": 1.5, "tp_mult": 2.0,
              "trail_mult": 1.5, "trailing_enabled": 0,
              "max_hold_bars": 0, "adx_min": 0, "min_atr_pct": 0.0}
    return Strategy(params=params, soft_rules=rules)


_ADX_RULE = {"name": "xauusd-d1-adx-filter",
             "scope": {"symbol": "XAUUSD"},
             "effect": "block",
             "condition": {"type": "d1_adx_min", "value": 20}}
_PERSIST_RULE = {"name": "xauusd-d1-persist-filter",
                "scope": {"symbol": "XAUUSD"},
                "effect": "block",
                "condition": {"type": "d1_persist_min", "days": 3}}


def test_strategy_signal_d1_adx_and_persist_block():
    bars = _m15_sell_bars()
    strat = _strategy_with_regime_rules([_ADX_RULE])
    # ADX D1 yeu (10 < 20) -> SELL bi chan; manh (25) -> khong chan.
    action, reason, levels = strat.signal(bars, d1_adx=10.0)
    assert action == "HOLD" and levels is None
    assert "xauusd-d1-adx-filter" in reason
    assert strat.signal(bars, d1_adx=25.0)[0] == "SELL"
    # Thieu ADX -> fail-open, khong chan.
    assert strat.signal(bars, d1_adx=None)[0] == "SELL"
    assert strat.signal(bars)[0] == "SELL"
    # persist: moi doi 2 ngay (< 3) -> chan; du 3 ngay -> khong chan.
    strat_p = _strategy_with_regime_rules([_PERSIST_RULE])
    assert strat_p.signal(bars, d1_persist=2)[0] == "HOLD"
    assert strat_p.signal(bars, d1_persist=3)[0] == "SELL"
    assert strat_p.signal(bars, d1_persist=None)[0] == "SELL"
    # Ca hai rule cung luc: chi can 1 chan la du.
    strat_both = _strategy_with_regime_rules([_ADX_RULE, _PERSIST_RULE])
    assert strat_both.signal(bars, d1_adx=25.0,
                             d1_persist=2)[0] == "HOLD"
    assert strat_both.signal(bars, d1_adx=25.0,
                             d1_persist=5)[0] == "SELL"


def test_generate_signals_d1_quantities_threaded():
    strat = _strategy_with_regime_rules([_ADX_RULE, _PERSIST_RULE])
    bars = _m15_sell_bars()
    sig = generate_signals("xauusd", bars,
                           strategies={"xauusd": strat},
                           d1_adx=10.0, d1_persist=10)
    assert sig["action"] == "HOLD"
    sig = generate_signals("xauusd", bars,
                           strategies={"xauusd": strat},
                           d1_adx=25.0, d1_persist=10)
    assert sig["action"] == "SELL"


# --- _run_segment dang moi {"regimes": ..., "quant": ...} ------------------
def test_run_segment_new_shape_quant_blocks_weak_adx():
    strat = _strategy_with_regime_rules([_ADX_RULE])
    bars = _m15_sell_bars(n=200)
    kwargs = dict(symbol="XAUUSD", capital=2500.0, risk_pct=10.0,
                  contract_size=100.0, fee_pct=0.0, slippage_pct=0.0,
                  cfg=None, desk="xauusd")
    # Khong co luong D1: co lenh binh thuong.
    plain = _run_segment(strat, bars, **kwargs)
    assert len(plain["trades"]) >= 1
    # Bar D1 phang (ADX = 0 < 20): moi lenh bi chan.
    flat_quant = D1QuantitiesIndex(_daily_bars(60, close_step=0.0))
    blocked = _run_segment(strat, bars,
                           d1_indexes={"quant": flat_quant}, **kwargs)
    assert blocked["trades"] == []
    # Bar D1 trend manh (ADX cao): lenh mo binh thuong.
    trend_quant = D1QuantitiesIndex(_daily_bars(60, close_step=10.0))
    allowed = _run_segment(strat, bars,
                           d1_indexes={"quant": trend_quant}, **kwargs)
    assert len(allowed["trades"]) >= 1
