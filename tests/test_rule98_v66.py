"""Test muc 98 (v66): CHALLENGE CONFIG — he thong chay XAUUSD-only
voi XA-M1.FTMO1 cho FTMO Challenge Phase 1 (Phu chot 2026-12-07:
"tap trung vao xauusd", khong EURUSD o Phase 1).

- Live: live.enabled_symbols = [XAUUSD];
  capital.active_desks = [xauusd] -> von demo KHONG chia nua
  (balance 10.000 -> 10.000/desk; risk/lenh XAUUSD 1,5% = 150).
- XAUUSD: params XA-M1.FTMO1 nguyen van (SMA 10/34, RSI mua
  50-75 / ban 30-45, cuc tri 85/15, ADX>=35, ATR%>=0,0003,
  SL 3.0xATR / TP 2.0xSL, trailing TAT, max hold 144) + 3 soft
  rule D1 (regime countertrend SMA20, persist >= 3, ADX D1
  >= 20) — KHONG cong sang (FTMO1 giao dich moi gio). Tu v77
  (muc 108) FTMO1 khong con la rule ship: config.example.yaml
  chuyen sang XA-AW1 (test o test_rule108_v77.py); cac test
  FTMO1 o day kiem config.ftmo1.yaml (ban giu nguyen FTMO1).
- EURUSD: params EU-P1 + cong sang GIU NGUYEN (research-only),
  khong live, khong verdict mac dinh.
- AI block XAUUSD 0,50 + fund.total_capital_usd 10.000 KHONG doi.

Khong can MT5, khong network.
"""
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import verdict_auto
from diamondx10.config import load_config
from diamondx10.live import (
    _desk_symbols,
    active_live_desks,
    live_enabled_symbols,
    resolve_live_capital,
    risk_pct_for_symbol,
    split_desk_capital,
    symbol_schedule,
)
from diamondx10.strategies import build_strategy
from diamondx10.strategies.soft_rules import resolve_soft_rules

REPO_ROOT = Path(__file__).resolve().parents[1]
# Rule file goc cua dot san FTMO1 (ngoai repo — nam trong thu muc
# phan tich cua Phu; test bo qua phan doi chieu file neu khong
# co tren may chay test, cac assert cung van giu nguyen van
# FTMO1 bang dict ky vong o duoi).
FTMO1_RULE_PATH = (
    Path.home() / "workspace" / "dx10-gold-analysis" / "hunted-rules"
    / "XA-M1.FTMO1" / "rule.yaml")

FTMO1_PARAMS = {
    "sma_fast": 10, "sma_slow": 34,
    "rsi_buy_low": 50, "rsi_buy_high": 75,
    "rsi_sell_low": 30, "rsi_sell_high": 45,
    "rsi_extreme_high": 85, "rsi_extreme_low": 15,
    "atr_sl_mult": 3.0, "tp_mult": 2.0,
    "trail_mult": 2.0, "trailing_enabled": 0,
    "max_hold_bars": 144, "adx_min": 35, "min_atr_pct": 0.0003,
}
EU_P1_PARAMS = {
    "sma_fast": 8, "sma_slow": 21,
    "rsi_buy_low": 60, "rsi_buy_high": 80,
    "rsi_sell_low": 30, "rsi_sell_high": 50,
    "rsi_extreme_high": 80, "rsi_extreme_low": 20,
    "atr_sl_mult": 3.5, "tp_mult": 1.5,
    "trail_mult": 1.5, "trailing_enabled": 0,
    "max_hold_bars": 144, "adx_min": 40, "min_atr_pct": 0.001,
}
D1_RULES = ["xauusd-d1-regime-filter", "xauusd-d1-persist-gate",
            "xauusd-d1-adx-gate"]


def _shipped_cfg():
    return load_config(str(REPO_ROOT / "config.example.yaml"))


def _ftmo1_cfg():
    # Tu v77 (muc 108) FTMO1 nam o config.ftmo1.yaml.
    return load_config(str(REPO_ROOT / "config.ftmo1.yaml"))


class _Account:
    def __init__(self, balance):
        self.balance = balance


# ---------------------------------------------------------- live set
def test_shipped_live_set_is_xauusd_only():
    # Muc 110 (v127): tap live = XAUUSD + EURUSD/AUDUSD tham do.
    cfg = _shipped_cfg()
    assert cfg["live"]["enabled_symbols"] == ["XAUUSD", "EURUSD", "AUDUSD"]
    assert live_enabled_symbols(cfg) == {"XAUUSD", "EURUSD", "AUDUSD"}
    assert active_live_desks(cfg) == ["xauusd", "forex"]
    assert symbol_schedule(cfg) == {"XAUUSD": 0, "EURUSD": 60, "AUDUSD": 120}
    assert _desk_symbols(cfg, "xauusd") == ["XAUUSD"]
    assert _desk_symbols(cfg, "forex") == ["EURUSD", "AUDUSD"]
    assert _desk_symbols(cfg, "crypto") == []


def test_shipped_capital_single_desk_150_per_trade():
    # Kiem qua code that: balance 10.000 chia cho 1 desk duy
    # nhat -> von desk = TOAN BO balance; 1,5% von desk = 150.
    cfg = _shipped_cfg()
    total, caps = resolve_live_capital(cfg, _Account(10000.0))
    assert total == pytest.approx(10000.0)
    assert caps == {"xauusd": pytest.approx(10000.0), "forex": pytest.approx(1000.0)}  # muc 110: desk tham do khong chia von
    assert risk_pct_for_symbol(cfg, "XAUUSD") == pytest.approx(1.5)
    per_symbol = split_desk_capital(caps["xauusd"], 1)
    assert per_symbol == pytest.approx(10000.0)
    risk = per_symbol * risk_pct_for_symbol(cfg, "XAUUSD") / 100.0
    assert risk == pytest.approx(150.00, abs=0.01)
    # Risk la % von desk, khong phai so co dinh $150: balance
    # len 10.500 (da lai $500 = muc tieu Phase 1) thi 1,5% = 157,50.
    _total, caps2 = resolve_live_capital(cfg, _Account(10500.0))
    risk2 = caps2["xauusd"] * risk_pct_for_symbol(cfg, "XAUUSD") / 100.0
    assert risk2 == pytest.approx(157.50, abs=0.01)


# ---------------------------------------------------------- FTMO1
def test_ftmo1_config_xauusd_is_ftmo1_verbatim():
    cfg = _ftmo1_cfg()
    xa = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    # build_strategy gop them mac dinh chung (rsi_period /
    # atr_period = 14) vao params — so sanh phan per-symbol.
    assert {k: xa.params[k] for k in FTMO1_PARAMS} == FTMO1_PARAMS
    assert xa.params["rsi_period"] == 14
    assert xa.params["atr_period"] == 14
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5


def test_ftmo1_config_xauusd_matches_ftmo1_rule_file():
    # Doi chieu byte-equal voi rule file goc cua dot san FTMO1
    # (ca params lan muc risk 1,5%).
    if not FTMO1_RULE_PATH.exists():
        pytest.skip(f"rule file not on this machine: {FTMO1_RULE_PATH}")
    with open(FTMO1_RULE_PATH, encoding="utf-8") as f:
        rule = yaml.safe_load(f)
    cfg = _ftmo1_cfg()
    assert cfg["strategy"]["per_symbol"]["XAUUSD"] == \
        rule["strategy"]["per_symbol"]["XAUUSD"]
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == \
        rule["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5
    # Rule file chi co 3 soft rule D1 cho XAUUSD, khong cong gio.
    rule_names = [r["name"] for r in rule["strategy"]["soft_rules"]]
    assert rule_names == D1_RULES


def test_ftmo1_config_xauusd_soft_rules_three_d1_no_morning_gate():
    cfg = _ftmo1_cfg()
    # Khong con rule nao ten xauusd-morning-gate trong config.
    assert not any(r["name"] == "xauusd-morning-gate"
                   for r in cfg["strategy"]["soft_rules"])
    rules = resolve_soft_rules(cfg, "xauusd", "XAUUSD")
    assert [r["name"] for r in rules] == D1_RULES
    by_name = {r["name"]: r for r in rules}
    assert by_name["xauusd-d1-regime-filter"]["condition"] == {
        "type": "d1_countertrend", "sma_period": 20}
    assert by_name["xauusd-d1-persist-gate"]["condition"] == {
        "type": "d1_persist_min", "days": 3}
    assert by_name["xauusd-d1-adx-gate"]["condition"] == {
        "type": "d1_adx_min", "value": 20}
    for name in D1_RULES:
        assert by_name[name]["effect"] == "block"
        assert by_name[name]["scope"] == {"symbol": "XAUUSD"}
    # Khong con condition hour_window nao ap cho XAUUSD.
    assert not any(
        (r.get("condition") or {}).get("type") == "hour_window"
        for r in rules)


# ------------------------------------------------- EURUSD research
def test_eurusd_params_kept_but_not_live():
    cfg = _shipped_cfg()
    # Muc 110 (v127): EURUSD live la PROBE-MR tham do (EU-P1 +
    # cong sang My da thay, giu trong backup).
    eu = build_strategy("forex", symbol="EURUSD", cfg=cfg)
    assert eu.params["signal_mode"] == "mean_reversion"
    assert eu.params["tp_mode"] == "mean"
    assert eu.params["mr_adx_max"] == 30
    assert eu.params["atr_sl_mult"] == 1.5
    assert eu.params["max_hold_bars"] == 12
    assert cfg["risk"]["fixed_lot"]["EURUSD"] == 0.01
    rules = resolve_soft_rules(cfg, "forex", "EURUSD")
    assert [r["name"] for r in rules] == [
        "eurusd-awake-window-sgt", "eurusd-awake-window-et"]
    assert all(r["effect"] == "require" for r in rules)
    assert all(r["scope"] == {"symbol": "EURUSD"} for r in rules)
    # EURUSD live o vai tham do (muc 110).
    assert "EURUSD" in live_enabled_symbols(cfg)
    assert "EURUSD" in symbol_schedule(cfg)
    pairs = verdict_auto.watched_symbols(cfg)
    assert {s for _d, s in pairs} == {"XAUUSD", "EURUSD", "AUDUSD"}
    assert {d for d, _s in pairs} == {"xauusd", "forex"}


# ------------------------------------------------- khong doi
def test_ai_block_and_fund_total_unchanged():
    cfg = _shipped_cfg()
    assert cfg["fund"]["total_capital_usd"] == 10000
    ai_cfg = cfg.get("ai") or {}
    assert ai_cfg.get("block_on_low_win_prob") is True
    assert ai_cfg.get("min_win_prob") == 0.50
    assert ai_cfg.get("block_symbols") == ["XAUUSD"]


def test_pre_v66_config_backup_is_xa_m1_state():
    # Ban backup truoc v66 giu trang thai XA-M1 / bo 2 symbol cua
    # v60-v65 de khoi phuc neu Phu quyet dinh quay lai sau
    # challenge (xem muc 98 — revert la quyet dinh rieng).
    backup = REPO_ROOT / "docs" / "rule-backups" / \
        "config.example.xa-m1-eup1-pre-ftmo1.2026-12-07.yaml"
    with open(backup, encoding="utf-8") as f:
        old = yaml.safe_load(f)
    assert old["live"]["enabled_symbols"] == ["XAUUSD", "EURUSD"]
    assert old["capital"]["active_desks"] == ["xauusd", "forex"]
    assert old["strategy"]["per_symbol"]["XAUUSD"]["sma_fast"] == 12
    assert old["strategy"]["per_symbol"]["XAUUSD"]["tp_mult"] == 1.25
    assert old["strategy"]["per_symbol"]["XAUUSD"]["max_hold_bars"] == 72
    assert old["risk"]["per_symbol_pct"]["XAUUSD"] == 10.0
    assert any(r["name"] == "xauusd-morning-gate"
               for r in old["strategy"]["soft_rules"])
