"""Test quy tac cung + quy tac mem TA (hard/soft rules) va gate
adx_min / min_atr_pct — xem strategies/soft_rules.py.

Fixture: so gia / chat_id GIA (khong dung so that cua user).
"""
import copy
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.backtest import run_backtest
from diamondx10.config import DEFAULT, load_config
from diamondx10.data.feeds import SimulatedFeed
from diamondx10.signals import generate_signals
from diamondx10.strategies import (
    build_strategy,
    build_strategy_for_symbol,
    resolve_soft_rules,
    resolve_strategy_params,
)
from diamondx10.strategies.breakout import DonchianBreakout
from diamondx10.strategies.soft_rules import (
    evaluate_condition,
    hour_in_zone_from_bar_time,
    hour_utc_from_bar_time,
    validate_condition,
    validate_soft_rules,
)

REPO = Path(__file__).resolve().parents[1]


def bars_from_closes(closes, half_range=0.5):
    return [{"time": i, "open": c, "high": c + half_range,
             "low": c - half_range, "close": c}
            for i, c in enumerate(closes)]


def closes_from_changes(start, changes):
    out = [start]
    for d in changes:
        out.append(round(out[-1] + d, 6))
    return out


def buy_rsi60_closes():
    # RSI = 60, SMA5 > SMA20 -> BUY; ADX(14) ~ 19.0, ATR/gia ~ 0.0112.
    return closes_from_changes(100, [1] * 6 + [0.75, -2 / 3] * 6
                               + [0.75, 0.75])


def buy_bars():
    return bars_from_closes(buy_rsi60_closes())


def _cfg(symbols=None, strategy_extra=None, per_symbol=None,
         soft_rules=None):
    cfg = copy.deepcopy(DEFAULT)
    cfg["data"] = {"provider": "simulated",
                   "symbols": symbols or {
                       "forex": ["EURUSD"], "xauusd": ["XAUUSD"],
                       "crypto": ["BTCUSD", "ETHUSD", "BNBUSD"],
                       "us_securities": ["AMD", "CDNS", "SNPS", "INTC",
                                         "NVDA"]}}
    cfg["strategy"] = dict(cfg["strategy"])
    if strategy_extra:
        cfg["strategy"].update(strategy_extra)
    if per_symbol is not None:
        cfg["strategy"]["per_symbol"] = per_symbol
    if soft_rules is not None:
        cfg["strategy"]["soft_rules"] = soft_rules
    cfg["backtest"] = {"fee_pct": 0.0, "slippage_pct": 0.0}
    return cfg


# --- Quy tac cung -------------------------------------------------------

@pytest.mark.parametrize("key", [
    "risk_per_symbol_pct", "per_symbol_pct", "max_risk_per_trade_pct",
    "max_drawdown_pct", "desk_warning_pct", "fund_daily_loss_pct",
    "max_open_positions_fund", "max_open_positions_desk",
    "kill_switch", "demo_only",
    "no_trade_events", "require_fa", "verdict_max_age_hours",
    "fa_high_confidence", "pending_order_ttl_min",
    "max_entry_deviation_pct", "require_confirmation",
])
def test_hard_rule_key_in_shared_strategy_rejected(key):
    cfg = _cfg(strategy_extra={key: 1})
    with pytest.raises(ValueError, match="hard rule"):
        resolve_strategy_params(cfg, "forex", "EURUSD")
    with pytest.raises(ValueError, match=key):
        resolve_strategy_params(cfg, "forex", "EURUSD")


def test_hard_rule_key_in_desk_and_per_symbol_rejected():
    cfg = _cfg(strategy_extra={"desks": {"forex": {"demo_only": True}}})
    with pytest.raises(ValueError, match="hard rule"):
        resolve_strategy_params(cfg, "forex", "EURUSD")
    cfg = _cfg(per_symbol={"EURUSD": {"max_drawdown_pct": 5.0}})
    with pytest.raises(ValueError, match="max_drawdown_pct"):
        resolve_strategy_params(cfg, "forex", "EURUSD")
    # Khoa cung trong 1 soft rule cung bi chan (quet de quy).
    cfg = _cfg(soft_rules=[{"name": "x", "condition": {"type": "adx_min",
                                                        "value": 20},
                            "effect": "block",
                            "require_fa": True}])
    with pytest.raises(ValueError, match="hard rule"):
        resolve_soft_rules(cfg, "forex", "EURUSD")


def test_hard_rule_key_rejected_at_config_load(tmp_path):
    cfg = _cfg(strategy_extra={"kill_switch": True})
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="hard rule"):
        load_config(str(path))


# --- Gate adx_min / min_atr_pct ------------------------------------------

def test_adx_min_gate_blocks_and_passes():
    # ADX(14) cua bars mua ~19.0: adx_min 20 chan, 10 cho qua.
    cfg = _cfg(strategy_extra={"adx_min": 20})
    strat = build_strategy("forex", symbol="EURUSD", cfg=cfg)
    action, reason, _ = strat.signal(buy_bars())
    assert action == "HOLD"
    assert "adx_min" in reason
    cfg = _cfg(strategy_extra={"adx_min": 10})
    strat = build_strategy("forex", symbol="EURUSD", cfg=cfg)
    assert strat.signal(buy_bars())[0] == "BUY"


def test_min_atr_pct_gate_blocks_and_passes():
    # ATR/gia cua bars mua ~0.0112: 0.02 chan, 0.001 cho qua.
    cfg = _cfg(strategy_extra={"min_atr_pct": 0.02})
    strat = build_strategy("forex", symbol="EURUSD", cfg=cfg)
    action, reason, _ = strat.signal(buy_bars())
    assert action == "HOLD"
    assert "min_atr_pct" in reason
    cfg = _cfg(strategy_extra={"min_atr_pct": 0.001})
    assert build_strategy("forex", symbol="EURUSD", cfg=cfg) \
        .signal(buy_bars())[0] == "BUY"


def test_gates_default_off_backward_compatible():
    cfg = _cfg()
    strat = build_strategy("forex", symbol="EURUSD", cfg=cfg)
    assert strat.params["adx_min"] == 0
    assert "min_atr_pct" not in strat.params
    action, _reason, levels = strat.signal(buy_bars())
    assert action == "BUY"
    assert "size_scale" not in levels


def test_donchian_min_atr_pct_default_preserved():
    strat = DonchianBreakout()
    assert strat.params["min_atr_pct"] == 0.003


# --- Bang per_symbol nghien cuu (config.example.yaml) ---------------------

def test_per_symbol_table_from_example_yaml():
    with open(REPO / "config.example.yaml", encoding="utf-8") as f:
        example = yaml.safe_load(f)
    cfg = copy.deepcopy(DEFAULT)
    cfg["data"] = {"provider": "simulated",
                   "symbols": example["data"]["symbols"]}
    cfg["strategy"] = example["strategy"]
    expected = {
        # PROBE-MR (muc 110, v127) thay EU-P1.
        "EURUSD": {"signal_mode": "mean_reversion", "tp_mode": "mean",
                   "mr_rsi_thr": 30, "mr_dev_k": 0.8, "mr_adx_max": 30,
                   "mr_sma_period": 20, "atr_sl_mult": 1.5,
                   "trailing_enabled": 0, "max_hold_bars": 12},
        # PROBE-MR AUDUSD (muc 110, v127).
        "AUDUSD": {"signal_mode": "mean_reversion", "tp_mode": "mean",
                   "mr_rsi_thr": 30, "mr_dev_k": 0.8, "mr_adx_max": 25,
                   "mr_sma_period": 20, "atr_sl_mult": 1.0,
                   "trailing_enabled": 0, "max_hold_bars": 24},
        # XA-AW1 (muc 108, v77).
        "XAUUSD": {"sma_fast": 12, "sma_slow": 34, "rsi_buy_low": 50,
                   "rsi_buy_high": 70, "rsi_sell_low": 30,
                   "rsi_sell_high": 50, "rsi_extreme_high": 85,
                   "rsi_extreme_low": 15, "atr_sl_mult": 3.0,
                   "tp_mult": 2.5, "trail_mult": 2.0,
                   "trailing_enabled": 0, "max_hold_bars": 72,
                   "adx_min": 35, "min_atr_pct": 0.0003},
        # BTC-P1 (muc 91, v56).
        "BTCUSD": {"sma_fast": 9, "sma_slow": 21, "rsi_buy_low": 55,
                   "rsi_buy_high": 70, "rsi_sell_low": 25,
                   "rsi_sell_high": 45, "rsi_extreme_high": 85,
                   "rsi_extreme_low": 15, "atr_sl_mult": 2.5,
                   "tp_mult": 1.25, "trail_mult": 2.0,
                   "trailing_enabled": 0, "max_hold_bars": 0,
                   "adx_min": 50, "min_atr_pct": 0.0003},
        "ETHUSD": {"sma_fast": 9, "sma_slow": 21, "rsi_buy_low": 55,
                   "rsi_buy_high": 75, "rsi_sell_low": 25,
                   "rsi_sell_high": 45, "rsi_extreme_high": 85,
                   "rsi_extreme_low": 15, "atr_sl_mult": 2.0,
                   "tp_mult": 1.5, "trail_mult": 2.0, "adx_min": 25,
                   "min_atr_pct": 0.0015},
        "AMD": {"sma_fast": 8, "sma_slow": 21, "rsi_buy_low": 55,
                "rsi_buy_high": 75, "rsi_sell_low": 25,
                "rsi_sell_high": 45, "rsi_extreme_high": 85,
                "rsi_extreme_low": 15, "adx_min": 20,
                "min_atr_pct": 0.0020},
        # NVDA-P1 (muc 91, v56).
        "NVDA": {"sma_fast": 9, "sma_slow": 21, "rsi_buy_low": 55,
                 "rsi_buy_high": 80, "rsi_sell_low": 30,
                 "rsi_sell_high": 45, "rsi_extreme_high": 85,
                 "rsi_extreme_low": 15, "atr_sl_mult": 3.0,
                 "tp_mult": 1.5, "trail_mult": 2.0,
                 "trailing_enabled": 0, "max_hold_bars": 96,
                 "adx_min": 35, "min_atr_pct": 0.0003},
        # INTC-P1 (muc 91, v56).
        "INTC": {"sma_fast": 10, "sma_slow": 30, "rsi_buy_low": 55,
                 "rsi_buy_high": 75, "rsi_sell_low": 30,
                 "rsi_sell_high": 45, "rsi_extreme_high": 85,
                 "rsi_extreme_low": 15, "atr_sl_mult": 3.0,
                 "tp_mult": 1.5, "trail_mult": 2.0,
                 "trailing_enabled": 0, "max_hold_bars": 72,
                 "adx_min": 45, "min_atr_pct": 0.0003},
        # USOIL-P1 (muc 91, v56).
        "USOIL": {"sma_fast": 10, "sma_slow": 30, "rsi_buy_low": 60,
                  "rsi_buy_high": 70, "rsi_sell_low": 30,
                  "rsi_sell_high": 40, "rsi_extreme_high": 85,
                  "rsi_extreme_low": 15, "atr_sl_mult": 2.5,
                  "tp_mult": 1.25, "trail_mult": 2.0,
                  "trailing_enabled": 0, "max_hold_bars": 144,
                  "adx_min": 45, "min_atr_pct": 0.0015},
        # UKOIL: placeholder nghien cuu (UKOIL-P1 khong duoc duyet).
        "UKOIL": {"sma_fast": 5, "sma_slow": 20, "trailing_enabled": 1,
                  "adx_min": 0, "min_atr_pct": 0.0},
    }
    desk_of = {"EURUSD": "forex", "AUDUSD": "forex", "XAUUSD": "xauusd",
               "BTCUSD": "crypto", "ETHUSD": "crypto",
               "AMD": "us_securities",
               "NVDA": "us_securities", "INTC": "us_securities",
               "USOIL": "oil", "UKOIL": "oil"}
    for symbol, want in expected.items():
        got = resolve_strategy_params(cfg, desk_of[symbol], symbol)
        for key, value in want.items():
            assert got[key] == value, (symbol, key, got[key], value)
    # CDNS / SNPS: ra khoi danh muc 2026-11-29 (khong co tren
    # Exness-MT5Trial6) — resolve_strategy_params bao loi nhu symbol la.
    for symbol in ("CDNS", "SNPS"):
        with pytest.raises(ValueError, match="khong co trong config"):
            resolve_strategy_params(cfg, "us_securities", symbol)


# --- Soft rules: block / require / scale ----------------------------------

def _soft_cfg(rules, desk="forex", symbol="EURUSD"):
    return _cfg(soft_rules=rules)


def test_soft_rule_block_names_rule_in_reason():
    # ADX ~19 <= 20 nen adx_max 20 dung -> block.
    rules = [{"name": "eurusd-weak-trend-block",
              "scope": {"symbol": "EURUSD"},
              "condition": {"type": "adx_max", "value": 20},
              "effect": "block"}]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "HOLD"
    assert "eurusd-weak-trend-block" in sig["reason"]


def test_soft_rule_require_blocks_when_condition_false():
    # Tin hieu BUY (SMA bullish) nhung rule doi sma_cross bearish.
    rules = [{"name": "need-bearish",
              "condition": {"type": "sma_cross", "direction": "bearish"},
              "effect": "require"}]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "HOLD"
    assert "need-bearish" in sig["reason"]


def test_soft_rule_require_passes_when_condition_true():
    rules = [{"name": "need-bullish",
              "condition": {"type": "sma_cross", "direction": "bullish"},
              "effect": "require"}]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "BUY"


def test_soft_rule_scale_halves_size_in_levels():
    # ADX ~19 <= 25 nen scale 0.5 ap dung; ly do + levels neu ten rule.
    rules = [{"name": "weak-adx-scale",
              "condition": {"type": "adx_max", "value": 25},
              "effect": {"type": "scale", "factor": 0.5}}]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "BUY"
    assert sig["levels"]["size_scale"] == 0.5
    assert sig["size_scale"] == 0.5
    assert "weak-adx-scale" in sig["reason"]


def test_soft_rule_scale_never_raises_size():
    # Scale factor > 1 phai bao loi luc validate (khong lang le cat).
    rules = [{"name": "too-big",
              "condition": {"type": "adx_max", "value": 25},
              "effect": {"type": "scale", "factor": 1.5}}]
    with pytest.raises(ValueError, match="scale factor"):
        validate_soft_rules(rules)


def test_soft_rule_pattern_condition():
    # Bars mua co doji (open == close) nhung khong co hammer.
    assert evaluate_condition(
        {"type": "pattern", "name": "doji"},
        {"patterns": [{"name": "doji"}]}) is True
    rules = [{"name": "need-hammer",
              "condition": {"type": "pattern", "name": "hammer"},
              "effect": "require"}]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "HOLD"
    assert "need-hammer" in sig["reason"]
    rules = [{"name": "need-doji",
              "condition": {"type": "pattern", "name": "doji"},
              "effect": "require"}]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "BUY"


def test_soft_rule_scope_filtering():
    rules = [
        {"name": "all-symbols",
         "condition": {"type": "adx_max", "value": 25},
         "effect": {"type": "scale", "factor": 0.5}},
        {"name": "crypto-only", "scope": {"desk": "crypto"},
         "condition": {"type": "adx_max", "value": 25},
         "effect": "block"},
        {"name": "btc-only", "scope": {"symbol": "BTCUSD"},
         "condition": {"type": "adx_max", "value": 25},
         "effect": "block"},
    ]
    cfg = _cfg(soft_rules=rules)
    assert [r["name"] for r in resolve_soft_rules(cfg, "forex", "EURUSD")] \
        == ["all-symbols"]
    assert [r["name"] for r in resolve_soft_rules(cfg, "crypto", "ETHUSD")] \
        == ["all-symbols", "crypto-only"]
    assert [r["name"] for r in resolve_soft_rules(cfg, "crypto", "BTCUSD")] \
        == ["all-symbols", "crypto-only", "btc-only"]
    # Instance theo desk (khong symbol) khong nhan rule scope-symbol.
    strat = build_strategy("crypto", cfg=cfg)
    assert [r["name"] for r in strat.soft_rules] == ["all-symbols",
                                                     "crypto-only"]


# --- Soft rules: validation fail LOUD --------------------------------------

@pytest.mark.parametrize("rules,match", [
    ([{"name": "x", "condition": {"type": "moon_phase"},
       "effect": "block"}], "khong biet"),
    ([{"name": "x", "condition": {"type": "rsi_range", "low": 70,
                                  "high": 50}, "effect": "block"}],
     "phai nho hon high"),
    ([{"name": "x", "condition": {"type": "rsi_range", "low": -5,
                                  "high": 50}, "effect": "block"}],
     "vuot khoang"),
    ([{"name": "x", "condition": {"type": "adx_min", "value": 120},
       "effect": "block"}], "vuot khoang"),
    ([{"name": "x", "condition": {"type": "atr_pct_min", "value": 0},
       "effect": "block"}], "phai > 0"),
    ([{"name": "x", "condition": {"type": "sma_cross",
                                  "direction": "sideways"},
       "effect": "block"}], "direction"),
    ([{"name": "x", "condition": {"type": "pattern", "name": "ufo"},
       "effect": "block"}], "pattern khong biet"),
    ([{"name": "x", "condition": {"type": "d1_countertrend"},
       "effect": "block"}], "thieu 'sma_period'"),
    ([{"name": "x", "condition": {"type": "d1_countertrend",
                                  "sma_period": 1},
       "effect": "block"}], "sma_period"),
    ([{"name": "x", "condition": {"type": "d1_countertrend",
                                  "sma_period": "20"},
       "effect": "block"}], "sma_period"),
    ([{"name": "x", "condition": {"type": "adx_min", "value": 20},
       "effect": "scale"}], "scale"),
    ([{"name": "x", "condition": {"type": "adx_min", "value": 20},
       "effect": {"type": "scale", "factor": 0}}], "scale factor"),
    ([{"name": "x", "condition": {"type": "adx_min", "value": 20},
       "effect": "block", "typo_key": 1}], "khoa khong biet"),
    ([{"name": "x", "condition": {"type": "adx_min", "value": 20,
                                  "extra": 1},
       "effect": "block"}], "khoa khong biet"),
    ([{"name": "dup", "condition": {"type": "adx_min", "value": 20},
       "effect": "block"},
      {"name": "dup", "condition": {"type": "adx_min", "value": 20},
       "effect": "block"}], "trung ten"),
    ([{"name": "x", "scope": {"desk": "metals"},
       "condition": {"type": "adx_min", "value": 20},
       "effect": "block"}], "desk khong biet"),
    ([{"name": "x", "scope": {"symbol": "DOGEUSD"},
       "condition": {"type": "adx_min", "value": 20},
       "effect": "block"}], "symbol khong biet"),
    ([{"name": "x", "scope": {"desk": "crypto", "symbol": "BTCUSD"},
       "condition": {"type": "adx_min", "value": 20},
       "effect": "block"}], "chi duoc 1"),
    ([{"condition": {"type": "adx_min", "value": 20},
       "effect": "block"}], "thieu 'name'"),
    ([{"name": "x", "effect": "block"}], "thieu 'condition'"),
    ([{"name": "x", "condition": {"type": "adx_min", "value": 20}}],
     "thieu 'effect'"),
])
def test_soft_rule_validation_rejects(rules, match):
    with pytest.raises(ValueError, match=match):
        validate_soft_rules(rules)


def test_soft_rule_block_runs_before_later_scale():
    # Rule block dung truoc -> HOLD, rule scale sau khong duoc ap.
    rules = [
        {"name": "first-block",
         "condition": {"type": "adx_max", "value": 20},
         "effect": "block"},
        {"name": "later-scale",
         "condition": {"type": "adx_max", "value": 25},
         "effect": {"type": "scale", "factor": 0.5}},
    ]
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD",
                           cfg=_soft_cfg(rules))
    assert sig["action"] == "HOLD"
    assert "first-block" in sig["reason"]
    assert sig["levels"] is None


# --- Backtest / backward compat --------------------------------------------

def test_backtest_applies_soft_scale_to_units():
    bars = SimulatedFeed("crypto").bars(60)
    base = run_backtest("crypto", 60, cfg=_cfg(),
                        symbols=["BTCUSD"], bars=bars)
    scaled_cfg = _cfg(soft_rules=[
        {"name": "always-scale",
         "condition": {"type": "adx_max", "value": 100},
         "effect": {"type": "scale", "factor": 0.5}}])
    scaled = run_backtest("crypto", 60, cfg=scaled_cfg,
                          symbols=["BTCUSD"], bars=bars)
    assert base["trades"] and scaled["trades"]
    assert len(base["trades"]) == len(scaled["trades"])
    for t0, t1 in zip(base["trades"], scaled["trades"]):
        assert t1["size_scale"] == 0.5
        assert t1["units"] == pytest.approx(t0["units"] * 0.5)


def test_backtest_block_rule_removes_trades():
    bars = SimulatedFeed("crypto").bars(60)
    blocked_cfg = _cfg(soft_rules=[
        {"name": "always-block",
         "condition": {"type": "adx_max", "value": 100},
         "effect": "block"}])
    result = run_backtest("crypto", 60, cfg=blocked_cfg,
                          symbols=["BTCUSD"], bars=bars)
    assert result["trades"] == []


def test_no_soft_rules_behaves_as_before():
    cfg = _cfg()
    sig = generate_signals("forex", buy_bars(), symbol="EURUSD", cfg=cfg)
    assert sig["action"] == "BUY"
    assert sig["size_scale"] == 1.0
    assert "size_scale" not in sig["levels"]
    strat = build_strategy_for_symbol(cfg, "forex", "EURUSD")
    assert strat.soft_rules == []


# --- Soft rules: hour_window (v2, cho C1-TIME72-SL3) ---------------------

GOOD_HOURS = [7, 8, 9, 10, 11, 17, 18, 19, 20]
SESSION_RULE = {"name": "xauusd-session-gate",
                "scope": {"symbol": "XAUUSD"},
                "condition": {"type": "hour_window",
                              "hours": GOOD_HOURS},
                "effect": "require"}


def _epoch_utc(year, month, day, hour):
    return int(datetime(year, month, day, hour,
                        tzinfo=timezone.utc).timestamp())


def bars_at_hour(closes, hour):
    """Bars tu closes, bar cuoi co `time` epoch UTC o gio `hour`
    (cac bar truoc giu `time` chi so — chi bar cuoi quyet dinh gio,
    vi chi bao khong dung `time`)."""
    bars = bars_from_closes(closes)
    bars[-1]["time"] = _epoch_utc(2026, 9, 1, hour)
    return bars


def test_hour_utc_from_bar_time():
    assert hour_utc_from_bar_time(_epoch_utc(2026, 9, 1, 9)) == 9
    assert hour_utc_from_bar_time(_epoch_utc(2026, 9, 1, 0)) == 0
    assert hour_utc_from_bar_time(_epoch_utc(2026, 9, 1, 23)) == 23
    # Chi so mo phong / gia tri khong phai epoch -> None.
    assert hour_utc_from_bar_time(20) is None
    assert hour_utc_from_bar_time(0) is None
    assert hour_utc_from_bar_time(None) is None
    assert hour_utc_from_bar_time("1756717200") is None
    assert hour_utc_from_bar_time(True) is None
    assert hour_utc_from_bar_time(float("nan")) is None


def test_hour_window_evaluate():
    cond = {"type": "hour_window", "hours": GOOD_HOURS}
    assert evaluate_condition(cond, {"hour_utc": 9}) is True
    assert evaluate_condition(cond, {"hour_utc": 20}) is True
    assert evaluate_condition(cond, {"hour_utc": 13}) is False
    assert evaluate_condition(cond, {"hour_utc": 0}) is False
    # Gio khong biet -> False (khong doan mo).
    assert evaluate_condition(cond, {"hour_utc": None}) is False
    assert evaluate_condition(cond, {}) is False


@pytest.mark.parametrize("hours,match", [
    (None, "list gio UTC"),
    ([], "list gio UTC"),
    ("7-11", "list gio UTC"),
    ([24], "0-23"),
    ([-1], "0-23"),
    ([7.5], "0-23"),
    (["7"], "0-23"),
    ([True], "0-23"),
    ([7, 7], "trung gio"),
])
def test_hour_window_validation_rejects(hours, match):
    with pytest.raises(ValueError, match=match):
        validate_condition(
            {"type": "hour_window", "hours": hours}, "x")


def test_hour_window_validation_rejects_extra_key():
    with pytest.raises(ValueError, match="khoa khong biet"):
        validate_condition(
            {"type": "hour_window", "hours": [9],
             "windows": [[7, 11]]}, "x")
    # Hop le: validate_soft_rules chap nhan rule ung vien day du.
    assert validate_soft_rules([SESSION_RULE])[0]["condition"]["type"] \
        == "hour_window"


def test_hour_window_require_blocks_entry_outside_good_hours():
    # Rule ung vien C1-TIME72-SL3 (scope XAUUSD, effect require).
    sig = generate_signals("xauusd", bars_at_hour(buy_rsi60_closes(), 9),
                           symbol="XAUUSD", cfg=_soft_cfg([SESSION_RULE]))
    assert sig["action"] == "BUY"
    sig = generate_signals("xauusd", bars_at_hour(buy_rsi60_closes(), 13),
                           symbol="XAUUSD", cfg=_soft_cfg([SESSION_RULE]))
    assert sig["action"] == "HOLD"
    assert "xauusd-session-gate" in sig["reason"]


@pytest.mark.parametrize("hour,allowed", [
    (7, True), (11, True), (17, True), (20, True),
    (6, False), (12, False), (16, False), (21, False), (0, False),
])
def test_hour_window_boundary_hours(hour, allowed):
    sig = generate_signals("xauusd", bars_at_hour(buy_rsi60_closes(), hour),
                           symbol="XAUUSD", cfg=_soft_cfg([SESSION_RULE]))
    assert (sig["action"] == "BUY") == allowed


def test_hour_window_unknown_time_blocks_new_orders():
    # Bar `time` chi so mo phong (khong phai epoch) -> gio khong biet
    # -> require khong thoa -> HOLD (fail closed).
    sig = generate_signals("xauusd", buy_bars(), symbol="XAUUSD",
                           cfg=_soft_cfg([SESSION_RULE]))
    assert sig["action"] == "HOLD"
    assert "xauusd-session-gate" in sig["reason"]


def test_hour_window_block_with_bad_hours():
    # Cung condition, effect block: gio trong danh sach -> chan.
    bad_hours = [h for h in range(24) if h not in GOOD_HOURS]
    rules = [{"name": "no-night",
              "condition": {"type": "hour_window", "hours": bad_hours},
              "effect": "block"}]
    sig = generate_signals("forex", bars_at_hour(buy_rsi60_closes(), 13),
                           symbol="EURUSD", cfg=_soft_cfg(rules))
    assert sig["action"] == "HOLD"
    sig = generate_signals("forex", bars_at_hour(buy_rsi60_closes(), 9),
                           symbol="EURUSD", cfg=_soft_cfg(rules))
    assert sig["action"] == "BUY"


def _reversal_closes():
    # Nhu test_reversal_exit_closes_position: BUY roi dao thanh SELL.
    start = buy_rsi60_closes()[-1]
    sell_part = closes_from_changes(start, [-1] * 6 + [2 / 3, -0.75] * 6
                                    + [-0.75, -0.75])[1:]
    return buy_rsi60_closes() + sell_part


def test_hour_window_does_not_block_reversal_exit():
    # Lenh BUY dang mo, tin hieu dao chieu SELL xuat hien luc 13h UTC
    # (ngoai gio tot): reversal van dong lenh — cong phien chi chan
    # MO lenh moi, khong chan dong lenh.
    strat = build_strategy("forex", cfg=_soft_cfg([{
        "name": "session-gate",
        "condition": {"type": "hour_window", "hours": GOOD_HOURS},
        "effect": "require"}]))
    bars = bars_at_hour(_reversal_closes(), 13)
    assert strat.signal(bars)[0] == "HOLD"  # mo lenh moi bi chan
    assert strat.reversal_exit("BUY", bars) is True


def test_reversal_exit_ignores_soft_rules():
    # Lam ro ngu nghia da chot: soft rule chi anh huong lenh MOI.
    strat = build_strategy("forex", cfg=_soft_cfg([{
        "name": "always-block",
        "condition": {"type": "adx_max", "value": 100},
        "effect": "block"}]))
    bars = bars_at_hour(_reversal_closes(), 9)
    assert strat.signal(bars)[0] == "HOLD"
    assert strat.reversal_exit("BUY", bars) is True
    assert strat.reversal_exit("SELL", bars) is False


# --- Soft rules: hour_window neo tz (v5, muc 94 — cong sang My) --------

MORNING_RULE = {"name": "xauusd-morning-gate",
                "scope": {"symbol": "XAUUSD"},
                "condition": {"type": "hour_window",
                              "hours": [8, 9, 10, 11],
                              "tz": "America/New_York"},
                "effect": "require"}
MORNING_COND = MORNING_RULE["condition"]


def _epoch_dt(year, month, day, hour):
    return int(datetime(year, month, day, hour,
                        tzinfo=timezone.utc).timestamp())


def bars_at_epoch(closes, epoch):
    """Bars tu closes, bar cuoi co `time` = epoch UTC cho truoc."""
    bars = bars_from_closes(closes)
    bars[-1]["time"] = epoch
    return bars


def test_hour_in_zone_from_bar_time():
    ny = "America/New_York"
    # Mua dong (EST, UTC-5): 13:00 UTC = 08:00 ET; 12:00 UTC = 07:00 ET.
    assert hour_in_zone_from_bar_time(_epoch_dt(2026, 12, 7, 13), ny) == 8
    assert hour_in_zone_from_bar_time(_epoch_dt(2026, 12, 7, 12), ny) == 7
    # Mua he (EDT, UTC-4): 12:00 UTC = 08:00 ET.
    assert hour_in_zone_from_bar_time(_epoch_dt(2027, 7, 12, 12), ny) == 8
    # Khong xac dinh duoc -> None (khong doan mo).
    assert hour_in_zone_from_bar_time(20, ny) is None
    assert hour_in_zone_from_bar_time(None, ny) is None
    assert hour_in_zone_from_bar_time("1756717200", ny) is None
    assert hour_in_zone_from_bar_time(
        _epoch_dt(2026, 12, 7, 13), "Mars/Olympus") is None


def test_hour_window_tz_evaluate_winter_est():
    # Thu hai 2026-12-07 (EST): cua 08:00-12:00 ET = 13:00-17:00 UTC.
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2026, 12, 7, 13)}) is True
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2026, 12, 7, 16)}) is True
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2026, 12, 7, 12)}) is False
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2026, 12, 7, 17)}) is False


def test_hour_window_tz_evaluate_summer_edt():
    # Thu hai 2027-07-12 (EDT): cua 08:00-12:00 ET = 12:00-16:00 UTC.
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2027, 7, 12, 12)}) is True
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2027, 7, 12, 15)}) is True
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2027, 7, 12, 11)}) is False
    assert evaluate_condition(
        MORNING_COND, {"bar_time": _epoch_dt(2027, 7, 12, 16)}) is False


def test_hour_window_tz_evaluate_unknown_time_is_false():
    # Thieu bar_time / time khong phai epoch -> False (fail closed,
    # giong hour_utc None cua v2).
    assert evaluate_condition(MORNING_COND, {}) is False
    assert evaluate_condition(MORNING_COND, {"bar_time": None}) is False
    assert evaluate_condition(MORNING_COND, {"bar_time": 20}) is False
    # hour_utc mot minh KHONG duoc dung thay bar_time cho rule co tz.
    assert evaluate_condition(
        MORNING_COND, {"hour_utc": 13}) is False


def test_hour_window_tz_validation():
    validate_condition(MORNING_COND, "x")  # tz hop le: khong loi
    rule = validate_soft_rules([MORNING_RULE])[0]
    assert rule["condition"]["tz"] == "America/New_York"
    for bad_tz in ("Mars/Olympus", "", "  ", 5, None):
        with pytest.raises(ValueError, match="tz"):
            validate_condition(
                {"type": "hour_window", "hours": [8], "tz": bad_tz},
                "x")


def test_hour_window_tz_require_gate_on_signals():
    # Qua duong generate_signals that: bar cuoi 13:00 UTC Thu hai
    # mua dong = 08:00 ET -> duoc mo lenh; 12:00 UTC = 07:00 ET ->
    # HOLD; 17:00 UTC = 12:00 ET (cua chi den truoc 12:00) -> HOLD.
    cfg = _soft_cfg([MORNING_RULE])
    sig = generate_signals(
        "xauusd", bars_at_epoch(buy_rsi60_closes(),
                                _epoch_dt(2026, 12, 7, 13)),
        symbol="XAUUSD", cfg=cfg)
    assert sig["action"] == "BUY"
    for hour in (12, 17):
        sig = generate_signals(
            "xauusd", bars_at_epoch(buy_rsi60_closes(),
                                    _epoch_dt(2026, 12, 7, hour)),
            symbol="XAUUSD", cfg=cfg)
        assert sig["action"] == "HOLD"
        assert "xauusd-morning-gate" in sig["reason"]


def test_hour_window_tz_march_transition_week():
    # Tuan chuyen mua 2027: Thu sau 12/03 con EST (cua = 13:00-17:00
    # UTC), Chu nhat 14/03 07:00 UTC sang EDT, Thu hai 15/03 cua da
    # dich sang 12:00-16:00 UTC. Cung 1 gio UTC 12:00: truoc chuyen
    # mua thi NGOAI cua (07:00 EST), sau chuyen mua thi TRONG cua
    # (08:00 EDT).
    cfg = _soft_cfg([MORNING_RULE])
    sig = generate_signals(
        "xauusd", bars_at_epoch(buy_rsi60_closes(),
                                _epoch_dt(2027, 3, 12, 12)),
        symbol="XAUUSD", cfg=cfg)
    assert sig["action"] == "HOLD"
    sig = generate_signals(
        "xauusd", bars_at_epoch(buy_rsi60_closes(),
                                _epoch_dt(2027, 3, 12, 13)),
        symbol="XAUUSD", cfg=cfg)
    assert sig["action"] == "BUY"
    sig = generate_signals(
        "xauusd", bars_at_epoch(buy_rsi60_closes(),
                                _epoch_dt(2027, 3, 15, 12)),
        symbol="XAUUSD", cfg=cfg)
    assert sig["action"] == "BUY"
    sig = generate_signals(
        "xauusd", bars_at_epoch(buy_rsi60_closes(),
                                _epoch_dt(2027, 3, 15, 16)),
        symbol="XAUUSD", cfg=cfg)
    assert sig["action"] == "HOLD"


def test_hour_window_without_tz_stays_utc():
    # Tuong thich nguoc: rule khong co khoa tz van doc hour_utc
    # (v2), ke ca khi ctx co bar_time khac gio.
    cond = {"type": "hour_window", "hours": [9]}
    assert evaluate_condition(
        cond, {"hour_utc": 9, "bar_time": _epoch_dt(2026, 12, 7, 13)}
    ) is True
    assert evaluate_condition(
        cond, {"hour_utc": 13, "bar_time": _epoch_dt(2026, 12, 7, 9)}
    ) is False
