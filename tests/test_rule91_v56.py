"""Test muc 91 (v56): 5 rule san per-symbol duoc Phu duyet
2026-12-05 (EU-P1 / BTC-P1 / INTC-P1 / NVDA-P1 / USOIL-P1) + toggle
loc trend H1 theo symbol + fix KNOWN_SYMBOLS (soft rule scope dau)
+ tap live 6 symbol + bo BNBUSD khoi universe.

Chi dung bar gia (fake) + config that cua repo, khong can MT5,
khong co network.
"""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.backtest import run_backtest
from diamondx10.config import DEFAULT, load_config
from diamondx10.live import (
    _desk_symbols,
    live_enabled_symbols,
    symbol_schedule,
)
from diamondx10.multitimeframe import (
    resolve_timeframes,
    trend_enabled_for,
)
from diamondx10.strategies import build_strategy
from diamondx10.strategies.base import Strategy
from diamondx10.strategies.soft_rules import (
    resolve_soft_rules,
    validate_soft_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _bars(closes, step=3600, t0=0, half=0.5):
    return [{"time": t0 + i * step, "open": c, "high": c + half,
             "low": c - half, "close": c}
            for i, c in enumerate(closes)]


def _m15_uptrend_bars(n=200):
    closes = [100.0]
    for i in range(n - 1):
        closes.append(round(closes[-1] + (0.75 if i % 2 == 0 else -2 / 3),
                            6))
    return _bars(closes, step=900, t0=0)


def _h1_down_bars(n=110):
    closes = [300.0 - i * 1.0 for i in range(n)]
    return _bars(closes, step=3600, t0=-216000)


# ---------------- config ship: 5 rule P1 + tap live ----------------

def test_shipped_config_has_the_five_accepted_rules():
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    per_symbol = cfg["strategy"]["per_symbol"]

    eu = build_strategy("forex", symbol="EURUSD", cfg=cfg).params
    # v127 (muc 110): EURUSD live la PROBE-MR tham do, EU-P1 chi
    # con lich su nghien cuu trong backup.
    assert eu["signal_mode"] == "mean_reversion"
    assert eu["tp_mode"] == "mean"
    assert eu["mr_rsi_thr"] == 30 and eu["mr_dev_k"] == 0.8
    assert eu["mr_adx_max"] == 30 and eu["mr_sma_period"] == 20
    assert eu["atr_sl_mult"] == 1.5
    assert eu["trailing_enabled"] == 0 and eu["max_hold_bars"] == 12

    btc_strat = build_strategy("crypto", symbol="BTCUSD", cfg=cfg)
    btc = btc_strat.params
    assert (btc["sma_fast"], btc["sma_slow"]) == (9, 21)
    assert (btc["rsi_buy_low"], btc["rsi_buy_high"]) == (55, 70)
    assert btc["atr_sl_mult"] == 2.5 and btc["tp_mult"] == 1.25
    assert btc["trailing_enabled"] == 0 and btc["max_hold_bars"] == 0
    assert btc["adx_min"] == 50 and btc["min_atr_pct"] == 0.0003
    assert [r["name"] for r in btc_strat.soft_rules] == [
        "btcusd-d1-regime-filter", "btcusd-d1-persist-gate"]

    intc_strat = build_strategy("us_securities", symbol="INTC", cfg=cfg)
    intc = intc_strat.params
    assert (intc["sma_fast"], intc["sma_slow"]) == (10, 30)
    assert (intc["rsi_buy_low"], intc["rsi_buy_high"]) == (55, 75)
    assert (intc["rsi_sell_low"], intc["rsi_sell_high"]) == (30, 45)
    assert intc["atr_sl_mult"] == 3.0 and intc["tp_mult"] == 1.5
    assert intc["trailing_enabled"] == 0 and intc["max_hold_bars"] == 72
    assert intc["adx_min"] == 45 and intc["min_atr_pct"] == 0.0003
    assert [r["name"] for r in intc_strat.soft_rules] == [
        "intc-d1-regime-filter"]

    nvda = build_strategy("us_securities", symbol="NVDA", cfg=cfg).params
    assert (nvda["sma_fast"], nvda["sma_slow"]) == (9, 21)
    assert (nvda["rsi_buy_low"], nvda["rsi_buy_high"]) == (55, 80)
    assert nvda["atr_sl_mult"] == 3.0 and nvda["tp_mult"] == 1.5
    assert nvda["trailing_enabled"] == 0 and nvda["max_hold_bars"] == 96
    assert nvda["adx_min"] == 35 and nvda["min_atr_pct"] == 0.0003

    usoil = build_strategy("oil", symbol="USOIL", cfg=cfg).params
    assert (usoil["sma_fast"], usoil["sma_slow"]) == (10, 30)
    assert (usoil["rsi_buy_low"], usoil["rsi_buy_high"]) == (60, 70)
    assert (usoil["rsi_sell_low"], usoil["rsi_sell_high"]) == (30, 40)
    assert usoil["atr_sl_mult"] == 2.5 and usoil["tp_mult"] == 1.25
    assert usoil["trailing_enabled"] == 0 and usoil["max_hold_bars"] == 144
    assert usoil["adx_min"] == 45 and usoil["min_atr_pct"] == 0.0015

    risk = cfg["risk"]["per_symbol_pct"]
    assert risk["INTC"] == 1.0 and risk["NVDA"] == 1.0
    assert risk["USOIL"] == 1.0


def test_shipped_config_xauusd_r2_untouched():
    # Ten test giu tu v56 (R2 nguyen ven). Tu v60 (muc 94): XA-M1
    # THAY R2 lam phuong phap live XAUUSD — params + rule da doi
    # (xem tests/test_rule94_v60.py); risk 10% giu nguyen.
    # Tu v66 (muc 98): XA-M1.FTMO1 thay XA-M1 — params FTMO1,
    # chi 3 rule D1 (khong cong sang), risk 1,5%.
    # Tu v77 (muc 108): XA-AW1 thay FTMO1 — SMA 12/34, max hold
    # 72, 3 rule D1 + 2 cong khung gio thuc.
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    xa = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    assert (xa.params["sma_fast"], xa.params["sma_slow"]) == (12, 34)
    assert xa.params["adx_min"] == 35 and xa.params["max_hold_bars"] == 72
    assert [r["name"] for r in xa.soft_rules] == [
        "xauusd-d1-regime-filter",
        "xauusd-d1-persist-gate", "xauusd-d1-adx-gate",
        "xauusd-awake-window-sgt", "xauusd-awake-window-et"]
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5


def test_shipped_config_live_set_is_three_symbols():
    # v56 (muc 91): tap live 6 symbol. v58 (muc 93): thu hep con 3
    # symbol da XAC NHAN tren Exness — XAUUSD (R2), EURUSD (EU-P1),
    # BTCUSD (BTC-P1); INTC/USOIL that bai tren Exness, NVDA chi
    # dat mot phan (WR < 45%) nen Phu khong chon. v60 (muc 94):
    # refocus con 2 symbol — XAUUSD (XA-M1) + EURUSD (EU-P1);
    # BTCUSD rut thanh research-only. v66 (muc 98): con 1 symbol
    # — XAUUSD (XA-M1.FTMO1) cho FTMO Challenge Phase 1; EURUSD
    # rut thanh research-only.
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    # v127 (muc 110): tap live = XAUUSD (XA-AW1) + EURUSD/AUDUSD
    # (tang tham do PROBE-MR 0.01 lot).
    assert cfg["live"]["enabled_symbols"] == [
        "XAUUSD", "EURUSD", "AUDUSD"]
    assert live_enabled_symbols(cfg) == {
        "XAUUSD", "EURUSD", "AUDUSD"}
    assert symbol_schedule(cfg) == {
        "XAUUSD": 0, "EURUSD": 60, "AUDUSD": 120}
    # capital.active_desks: xauusd + forex (desk tham do, khong
    # chia von — muc 110).
    assert cfg["capital"]["active_desks"] == [
        "xauusd", "forex"]
    assert cfg["capital"]["probe_desks"] == ["forex"]
    assert _desk_symbols(cfg, "crypto") == []
    assert _desk_symbols(cfg, "us_securities") == []
    assert _desk_symbols(cfg, "oil") == []
    # Symbol khong live van nam trong data.symbols (data/news/verdict).
    # BNBUSD tu v57 (muc 92) la research-only: co trong data.symbols
    # nhung van KHONG live (tap live o tren khong doi).
    assert cfg["data"]["symbols"]["crypto"] == [
        "BTCUSD", "ETHUSD", "BNBUSD"]
    assert cfg["data"]["symbols"]["oil"] == ["UKOIL", "USOIL"]
    assert cfg["data"]["symbols"]["us_securities"] == [
        "AMD", "INTC", "NVDA"]


def test_shipped_config_bnb_research_only_v57():
    # v56 (muc 91) bo BNBUSD khoi universe; v57 (muc 92) them lai
    # RESEARCH ONLY: co trong data.symbols + per_symbol (params
    # placeholder) de backfill/backtest, nhung KHONG vao tap live
    # va KHONG khoi phuc vao stress scenarios.
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    assert "BNBUSD" in cfg["data"]["symbols"]["crypto"]
    assert "BNBUSD" in cfg["strategy"]["per_symbol"]
    assert "BNBUSD" not in live_enabled_symbols(cfg)
    for scenario in cfg["risk"]["stress_scenarios"]:
        assert "BNBUSD" not in scenario["shocks"]


def test_shipped_config_nvda_trend_override_off():
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    tf_cfg = resolve_timeframes(cfg)
    assert tf_cfg["trend_enabled"] is True
    assert trend_enabled_for(tf_cfg, "NVDA") is False
    assert trend_enabled_for(tf_cfg, "INTC") is True
    assert trend_enabled_for(tf_cfg, "XAUUSD") is True
    assert trend_enabled_for(tf_cfg, "BTCUSD") is True
    # v127 (muc 110): PROBE-MR khong dung loc H1.
    assert trend_enabled_for(tf_cfg, "EURUSD") is False
    assert trend_enabled_for(tf_cfg, "AUDUSD") is False
    assert trend_enabled_for(tf_cfg, "USOIL") is True


# ---------------- toggle H1 theo symbol ----------------

def test_trend_enabled_for_fallbacks():
    # Khong co muc timeframes -> tat het.
    assert trend_enabled_for(resolve_timeframes({}), "NVDA") is False
    # Co global ma khong ghi de -> theo global.
    tf = resolve_timeframes({"timeframes": {"trend_enabled": True}})
    assert trend_enabled_for(tf, "NVDA") is True
    # Ghi de khong co khoa trend_enabled -> theo global.
    tf = resolve_timeframes({"timeframes": {
        "trend_enabled": True, "per_symbol": {"NVDA": {}}}})
    assert trend_enabled_for(tf, "NVDA") is True
    # Ghi de bat rieng khi global tat.
    tf = resolve_timeframes({"timeframes": {
        "trend_enabled": False,
        "per_symbol": {"INTC": {"trend_enabled": True}}}})
    assert trend_enabled_for(tf, "INTC") is True
    assert trend_enabled_for(tf, "NVDA") is False


def test_resolve_timeframes_rejects_bad_per_symbol():
    with pytest.raises(ValueError):
        resolve_timeframes({"timeframes": {
            "per_symbol": {"NVDA": {"timing_enabled": True}}}})
    with pytest.raises(ValueError):
        resolve_timeframes({"timeframes": {"per_symbol": ["NVDA"]}})


def _securities_cfg():
    cfg = copy.deepcopy(DEFAULT)
    cfg["data"] = {"provider": "simulated",
                   "symbols": {"us_securities": ["INTC", "NVDA"]}}
    cfg["backtest"] = {"fee_pct": 0.0, "slippage_pct": 0.0}
    cfg["timeframes"] = {
        "entry": "M15", "trend": "H1", "timing": "M5",
        "trend_enabled": True, "timing_enabled": False,
        "htf_adx_min": 20, "trend_bars": 60,
        "per_symbol": {"NVDA": {"trend_enabled": False}}}
    return cfg


def test_backtest_nvda_h1_off_intc_h1_on_same_desk():
    """NVDA (ghi de TAT) vao lenh duoc duoi trend H1 giam trong khi
    INTC (cung desk, loc BAT) bi chan het — chung minh toggle theo
    symbol, khong phai theo desk."""
    m15 = _m15_uptrend_bars()
    h1_down = _h1_down_bars()
    result = run_backtest(
        "us_securities", 30, cfg=_securities_cfg(),
        symbols=["INTC", "NVDA"],
        bars_by_symbol={"INTC": m15, "NVDA": m15},
        trend_bars_by_symbol={"INTC": h1_down, "NVDA": h1_down})
    by_symbol = {}
    for trade in result["trades"]:
        by_symbol.setdefault(trade["symbol"], []).append(trade)
    assert len(by_symbol.get("NVDA", [])) > 0
    assert by_symbol.get("INTC", []) == []
    # NVDA tat co y -> khong bi ghi la thieu bar trend.
    assert result["multitimeframe"]["missing_trend_bars"] == []


def test_backtest_without_override_both_blocked():
    """Bo ghi de thi ca 2 symbol cung desk deu bi loc H1 chan
    (hanh vi truoc v56)."""
    cfg = _securities_cfg()
    del cfg["timeframes"]["per_symbol"]
    m15 = _m15_uptrend_bars()
    h1_down = _h1_down_bars()
    result = run_backtest(
        "us_securities", 30, cfg=cfg, symbols=["INTC", "NVDA"],
        bars_by_symbol={"INTC": m15, "NVDA": m15},
        trend_bars_by_symbol={"INTC": h1_down, "NVDA": h1_down})
    assert result["trades"] == []


# ---------------- fix KNOWN_SYMBOLS (soft rule scope dau) ----------------

_OIL_RULE = {"name": "usoil-test-rule", "scope": {"symbol": "USOIL"},
             "effect": "block",
             "condition": {"type": "d1_persist_min", "days": 3}}


def test_oil_scoped_soft_rule_validates_with_default_set():
    # Truoc v56: validate bang KNOWN_SYMBOLS mac dinh (thieu dau)
    # -> ValueError. Gio phai qua.
    out = validate_soft_rules([_OIL_RULE])
    assert out[0]["scope"] == {"symbol": "USOIL"}
    ukoil_rule = dict(_OIL_RULE, name="ukoil-test-rule",
                      scope={"symbol": "UKOIL"})
    assert validate_soft_rules([ukoil_rule])[0]["scope"] == {
        "symbol": "UKOIL"}


def test_oil_strategy_builds_with_oil_soft_rule():
    # Duong Strategy.__init__ — noi tung sup engine truoc v56.
    strat = Strategy(soft_rules=[_OIL_RULE])
    assert [r["name"] for r in strat.soft_rules] == ["usoil-test-rule"]


def test_oil_soft_rule_resolves_from_config():
    cfg = copy.deepcopy(DEFAULT)
    cfg["strategy"] = dict(cfg["strategy"])
    cfg["strategy"]["soft_rules"] = [_OIL_RULE]
    resolved = resolve_soft_rules(cfg, "oil", "USOIL")
    assert [r["name"] for r in resolved] == ["usoil-test-rule"]
    strat = build_strategy("oil", symbol="USOIL", cfg=cfg)
    assert [r["name"] for r in strat.soft_rules] == ["usoil-test-rule"]


# ---------------- tap live: tuong thich nguoc ----------------

def test_live_set_absent_means_no_filtering():
    cfg = copy.deepcopy(DEFAULT)
    cfg["data"] = {"symbols": {
        "xauusd": ["XAUUSD"], "forex": ["EURUSD"],
        "crypto": ["BTCUSD", "ETHUSD"],
        "us_securities": ["AMD", "INTC", "NVDA"],
        "oil": ["UKOIL", "USOIL"]}}
    cfg["capital"] = {"active_desks": [
        "xauusd", "forex", "crypto", "us_securities", "oil"]}
    cfg.pop("live", None)
    assert live_enabled_symbols(cfg) is None
    assert _desk_symbols(cfg, "crypto") == ["BTCUSD", "ETHUSD"]
    schedule = symbol_schedule(cfg)
    assert len(schedule) == 9
    assert schedule["XAUUSD"] == 0 and schedule["USOIL"] == 480
