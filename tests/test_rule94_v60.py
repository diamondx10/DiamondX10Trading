"""Test muc 94 (v60): REFOCUS — he thong chay thu hep con
XAUUSD (XA-M1) + EURUSD (EU-P1), chi mo lenh moi trong khung
sang My 08:00-12:00 ET (Phu chot 2026-12-06 sau dot san rule
trong khung sang: XA-M1 thang cho vang — WR gop 64,6%,
+1.982/1000, 3/4 tieu chi ca 3 nam; EURUSD khong co ung vien
nao vuot EU-P1 nen GIU EU-P1 + cong sang).

- Live: live.enabled_symbols = [XAUUSD, EURUSD];
  capital.active_desks = [xauusd, forex] -> von demo chia 2
  (balance 10.000 -> 5.000/desk; risk/lenh XAUUSD 500,
  EURUSD 150). Lech pha: XAUUSD +0s, EURUSD +60s.
- XAUUSD: params XA-M1 nguyen van + 3 soft rule D1 (regime
  countertrend SMA20, persist >= 3, ADX D1 >= 20) + cong sang
  xauusd-morning-gate (hour_window neo America/New_York).
- EURUSD: params EU-P1 nguyen van + cong sang
  eurusd-morning-gate (cung cua so / cung neo).
- BTCUSD: RESEARCH-ONLY — van trong data.symbols + params
  BTC-P1 + soft rule D1 cho backtest; khong live, khong con
  trong watched_symbols mac dinh (khong sinh verdict).
- AI block XAUUSD 0,50 KHONG doi.

Khong can MT5, khong network.
"""
import sys
from datetime import datetime, timezone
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
from diamondx10.strategies.soft_rules import (
    evaluate_condition,
    resolve_soft_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
MORNING_COND = {"type": "hour_window", "hours": [8, 9, 10, 11],
                "tz": "America/New_York"}


def _shipped_cfg():
    return load_config(str(REPO_ROOT / "config.example.yaml"))


class _Account:
    def __init__(self, balance):
        self.balance = balance


def _epoch(year, month, day, hour):
    return int(datetime(year, month, day, hour,
                        tzinfo=timezone.utc).timestamp())


# ---------------------------------------------------------- live set
def test_shipped_live_set_is_two_symbols():
    # Ten test giu tu v60 (bo 2). Tu v66 (muc 98): tap live con
    # 1 symbol — XAUUSD (XA-M1.FTMO1); EURUSD rut thanh
    # research-only cho FTMO Challenge Phase 1.
    cfg = _shipped_cfg()
    # Muc 110 (v127): tap live = XAUUSD + EURUSD/AUDUSD tham do.
    assert cfg["live"]["enabled_symbols"] == ["XAUUSD", "EURUSD", "AUDUSD"]
    assert live_enabled_symbols(cfg) == {"XAUUSD", "EURUSD", "AUDUSD"}
    assert active_live_desks(cfg) == ["xauusd", "forex"]
    assert symbol_schedule(cfg) == {"XAUUSD": 0, "EURUSD": 60, "AUDUSD": 120}
    assert _desk_symbols(cfg, "xauusd") == ["XAUUSD"]
    assert _desk_symbols(cfg, "forex") == ["EURUSD", "AUDUSD"]
    assert _desk_symbols(cfg, "crypto") == []


def test_shipped_capital_split_two_desks():
    # Kiem qua code that: balance 10.000 chia 2 desk -> 5.000/desk;
    # moi desk 1 symbol live nen risk/lenh = ca von desk x risk %.
    # Tu v66 (muc 98): con 1 desk -> 10.000/desk, XAUUSD 1,5% = 150.
    cfg = _shipped_cfg()
    total, caps = resolve_live_capital(cfg, _Account(10000.0))
    assert total == pytest.approx(10000.0)
    # Muc 110: desk tham do forex nhan von danh nghia 1000, khong
    # chia von cua xauusd.
    assert caps == {"xauusd": pytest.approx(10000.0),
                    "forex": pytest.approx(1000.0)}
    expected_risk = {"XAUUSD": 150.00}
    for desk, symbol in (("xauusd", "XAUUSD"),):
        symbols = _desk_symbols(cfg, desk)
        assert symbols == [symbol]
        per_symbol = split_desk_capital(caps[desk], len(symbols))
        risk = per_symbol * risk_pct_for_symbol(cfg, symbol) / 100.0
        assert risk == pytest.approx(expected_risk[symbol], abs=0.01)


# ---------------------------------------------------------- XA-M1
def test_shipped_xauusd_is_xa_m1_verbatim():
    # Ten test giu tu v60. Tu v66 (muc 98): XA-M1 thay bang
    # XA-M1.FTMO1 (SMA 10/34, RSI 50-75/30-45, SL 3.0 / TP 2.0,
    # max hold 144) + risk 1,5%. Tu v77 (muc 108): XA-AW1 thay
    # FTMO1 (SMA 12/34, RSI 50-70/30-50, TP 2.5, max hold 72).
    cfg = _shipped_cfg()
    xa = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    p = xa.params
    assert (p["sma_fast"], p["sma_slow"]) == (12, 34)
    assert (p["rsi_buy_low"], p["rsi_buy_high"]) == (50, 70)
    assert (p["rsi_sell_low"], p["rsi_sell_high"]) == (30, 50)
    assert (p["rsi_extreme_high"], p["rsi_extreme_low"]) == (85, 15)
    assert p["atr_sl_mult"] == 3.0 and p["tp_mult"] == 2.5
    assert p["trailing_enabled"] == 0 and p["max_hold_bars"] == 72
    assert p["adx_min"] == 35 and p["min_atr_pct"] == 0.0003
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5


def test_shipped_xauusd_soft_rules_morning_plus_three_d1():
    # Ten test giu tu v60. Tu v66 (muc 98): cong sang XAUUSD da
    # GO — chi con 3 soft rule D1 (FTMO1 giao dich moi gio).
    # Tu v77 (muc 108): them 2 cong khung gio thuc XA-AW1.
    cfg = _shipped_cfg()
    rules = resolve_soft_rules(cfg, "xauusd", "XAUUSD")
    assert [r["name"] for r in rules] == [
        "xauusd-d1-regime-filter",
        "xauusd-d1-persist-gate", "xauusd-d1-adx-gate",
        "xauusd-awake-window-sgt", "xauusd-awake-window-et"]
    by_name = {r["name"]: r for r in rules}
    assert by_name["xauusd-d1-regime-filter"]["condition"] == {
        "type": "d1_countertrend", "sma_period": 20}
    assert by_name["xauusd-d1-persist-gate"]["condition"] == {
        "type": "d1_persist_min", "days": 3}
    assert by_name["xauusd-d1-adx-gate"]["condition"] == {
        "type": "d1_adx_min", "value": 20}
    for name in ("xauusd-d1-regime-filter", "xauusd-d1-persist-gate",
                 "xauusd-d1-adx-gate"):
        assert by_name[name]["effect"] == "block"
        assert by_name[name]["scope"] == {"symbol": "XAUUSD"}


# ---------------------------------------------------------- EU-P1
def test_shipped_eurusd_is_eu_p1_plus_morning_gate():
    cfg = _shipped_cfg()
    eu = build_strategy("forex", symbol="EURUSD", cfg=cfg)
    p = eu.params
    # Muc 110 (v127): EURUSD live la PROBE-MR (EU-P1 + cong sang
    # My da thay; EU-P1 giu trong backup).
    assert p["signal_mode"] == "mean_reversion" and p["tp_mode"] == "mean"
    assert p["mr_rsi_thr"] == 30 and p["mr_dev_k"] == 0.8
    assert p["mr_adx_max"] == 30 and p["mr_sma_period"] == 20
    assert p["atr_sl_mult"] == 1.5
    assert p["trailing_enabled"] == 0 and p["max_hold_bars"] == 12
    assert cfg["risk"]["fixed_lot"]["EURUSD"] == 0.01
    # Soft rule cua EURUSD la cap cong khung gio thuc.
    rules = resolve_soft_rules(cfg, "forex", "EURUSD")
    assert [r["name"] for r in rules] == [
        "eurusd-awake-window-sgt", "eurusd-awake-window-et"]
    assert all(r["effect"] == "require" for r in rules)
    assert all(r["scope"] == {"symbol": "EURUSD"} for r in rules)


# ------------------------------------------------- cong sang (hanh vi)
@pytest.mark.parametrize("symbol,desk", [("EURUSD", "forex")])
def test_shipped_morning_gate_dst_behaviour(symbol, desk):
    # Muc 110 (v127): EURUSD dung cap cong khung gio thuc nhu
    # XAUUSD (SGT [12..23,0] giao ET [23,0..11]): nen tin hieu
    # UTC 4-16 EST / 4-15 EDT duoc phep.
    cfg = _shipped_cfg()
    rules = resolve_soft_rules(cfg, desk, symbol)
    conds = [r["condition"] for r in rules
             if r["condition"]["type"] == "hour_window"]
    assert len(conds) == 2

    def allowed(epoch):
        return all(evaluate_condition(c, {"bar_time": epoch})
                   for c in conds)

    # EST — Thu hai 2026-12-07.
    assert allowed(_epoch(2026, 12, 7, 13)) is True
    assert allowed(_epoch(2026, 12, 7, 3)) is False   # 11:00 SGT
    assert allowed(_epoch(2026, 12, 7, 17)) is False  # 12:00 ET
    # EDT — Thu hai 2027-07-12.
    assert allowed(_epoch(2027, 7, 12, 15)) is True
    assert allowed(_epoch(2027, 7, 12, 16)) is False  # 12:00 ET


# ------------------------------------------------- BTCUSD research
def test_btcusd_research_only_coverage_kept():
    cfg = _shipped_cfg()
    # Van trong data.symbols + params BTC-P1 + soft rule D1
    # (backtest/nghien cuu khong doi)...
    assert cfg["data"]["symbols"]["crypto"] == [
        "BTCUSD", "ETHUSD", "BNBUSD"]
    assert "BTCUSD" in cfg["strategy"]["per_symbol"]
    assert [r["name"] for r in resolve_soft_rules(
        cfg, "crypto", "BTCUSD")] == [
        "btcusd-d1-regime-filter", "btcusd-d1-persist-gate"]
    # ...nhung khong live, khong lech pha, khong verdict mac dinh.
    assert "BTCUSD" not in live_enabled_symbols(cfg)
    assert "BTCUSD" not in symbol_schedule(cfg)
    pairs = verdict_auto.watched_symbols(cfg)
    # Tu v66 (muc 98): tap live con XAUUSD (FTMO1).
    # Muc 110 (v127): + EURUSD/AUDUSD tham do; BTCUSD van ngoai.
    assert {s for _d, s in pairs} == {"XAUUSD", "EURUSD", "AUDUSD"}


def test_ai_block_unchanged():
    cfg = _shipped_cfg()
    ai_cfg = cfg.get("ai") or {}
    assert ai_cfg.get("block_on_low_win_prob") is True
    assert ai_cfg.get("min_win_prob") == 0.50
    assert ai_cfg.get("block_symbols") == ["XAUUSD"]


def test_pre_v60_config_backup_is_r2_state():
    # Ban backup truoc v60 giu trang thai R2 / bo 3 symbol cua v58
    # de khoi phuc neu can.
    backup = REPO_ROOT / "docs" / "rule-backups" / \
        "config.example.r2-pre-refocus.2026-12-06.yaml"
    with open(backup, encoding="utf-8") as f:
        old = yaml.safe_load(f)
    assert old["live"]["enabled_symbols"] == [
        "XAUUSD", "EURUSD", "BTCUSD"]
    assert old["capital"]["active_desks"] == [
        "xauusd", "forex", "crypto"]
    assert old["strategy"]["per_symbol"]["XAUUSD"]["adx_min"] == 30
    assert not any(
        (r.get("condition") or {}).get("type") == "hour_window"
        for r in old["strategy"]["soft_rules"])
