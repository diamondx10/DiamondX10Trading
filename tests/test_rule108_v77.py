"""Test muc 108 (v77): XA-AW1 — rule live XAUUSD cho khung gio
thuc cua Phu (Phu duyet 2026-12-14), thay XA-M1.FTMO1 (muc 98).

- XAUUSD ship: params XA-AW1 nguyen van (SMA 12/34, RSI mua
  50-70 / ban 30-50, cuc tri 85/15, ADX>=35, ATR%>=0,0003,
  SL 3.0xATR / TP 2.5xSL, trailing TAT, max hold 72) + 3 soft
  rule D1 + 2 cong khung gio thuc (hour_window require neo
  Asia/Singapore + America/New_York).
- Cong gio: nen tin hieu tu 12:00 SGT den truoc 12:00 ET
  (entry khop bar ke tiep 12:15 SGT-12:00 ET); ngoai khung
  BUY/SELL -> HOLD; tin hieu tho (duong thoat lenh) khong bi
  cong; thieu bar_time thi fail-closed.
- FTMO1 giu nguyen tai config.ftmo1.yaml + backup truoc v77.
- config.aw1.yaml (kit xac nhan feed FTMO) khop XA-AW1 ship.
- Phone TA (phone-ta/phone_ta.py) cung cong gio + params.

Khong can MT5, khong network.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.config import load_config
from diamondx10.strategies import build_strategy
from diamondx10.strategies.soft_rules import (
    apply_soft_rules,
    evaluate_condition,
    resolve_soft_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

AW1_PARAMS = {
    "sma_fast": 12, "sma_slow": 34,
    "rsi_buy_low": 50, "rsi_buy_high": 70,
    "rsi_sell_low": 30, "rsi_sell_high": 50,
    "rsi_extreme_high": 85, "rsi_extreme_low": 15,
    "atr_sl_mult": 3.0, "tp_mult": 2.5,
    "trail_mult": 2.0, "trailing_enabled": 0,
    "max_hold_bars": 72, "adx_min": 35, "min_atr_pct": 0.0003,
}
D1_RULES = ["xauusd-d1-regime-filter", "xauusd-d1-persist-gate",
            "xauusd-d1-adx-gate"]
AWAKE_RULES = ["xauusd-awake-window-sgt", "xauusd-awake-window-et"]
SGT_HOURS = [12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 0]
ET_HOURS = [23, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]


def _shipped_cfg():
    return load_config(str(REPO_ROOT / "config.example.yaml"))


def _epoch(y, mo, d, h, mi=0):
    return int(datetime(y, mo, d, h, mi,
                        tzinfo=timezone.utc).timestamp())


# ---------------------------------------------------------- params
def test_shipped_xauusd_is_aw1_verbatim():
    cfg = _shipped_cfg()
    xa = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    assert {k: xa.params[k] for k in AW1_PARAMS} == AW1_PARAMS
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5


def test_shipped_xauusd_matches_aw1_rule_file():
    rule_path = REPO_ROOT / "rules" / "XA-AW1" / "rule.yaml"
    with open(rule_path, encoding="utf-8") as f:
        rule = yaml.safe_load(f)
    cfg = _shipped_cfg()
    assert cfg["strategy"]["per_symbol"]["XAUUSD"] == \
        rule["strategy"]["per_symbol"]["XAUUSD"]
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == \
        rule["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5
    rule_names = [r["name"] for r in rule["strategy"]["soft_rules"]]
    assert rule_names == D1_RULES + AWAKE_RULES


def test_shipped_xauusd_soft_rules_d1_plus_awake_gate():
    cfg = _shipped_cfg()
    rules = resolve_soft_rules(cfg, "xauusd", "XAUUSD")
    assert [r["name"] for r in rules] == D1_RULES + AWAKE_RULES
    by_name = {r["name"]: r for r in rules}
    assert by_name["xauusd-awake-window-sgt"]["condition"] == {
        "type": "hour_window", "hours": SGT_HOURS,
        "tz": "Asia/Singapore"}
    assert by_name["xauusd-awake-window-et"]["condition"] == {
        "type": "hour_window", "hours": ET_HOURS,
        "tz": "America/New_York"}
    for name in AWAKE_RULES:
        assert by_name[name]["effect"] == "require"
        assert by_name[name]["scope"] == {"symbol": "XAUUSD"}
    for name in D1_RULES:
        assert by_name[name]["effect"] == "block"


# ---------------------------------------------------------- cong gio
# Nen tin hieu (UTC): (epoch, trong khung?)
BOUNDARIES = [
    # Mua dong EST: 12:00 SGT = 04:00 UTC = 23:00 EST hom truoc.
    (_epoch(2026, 12, 14, 4, 0), True),    # 12:00 SGT — vao
    (_epoch(2026, 12, 14, 3, 45), False),  # 11:45 SGT — chua
    (_epoch(2026, 12, 14, 16, 45), True),  # 00:45 SGT / 11:45 EST
    (_epoch(2026, 12, 14, 17, 0), False),  # 01:00 SGT / 12:00 EST
    # Mua he EDT: 00:00 SGT = 16:00 UTC = 12:00 EDT.
    (_epoch(2027, 6, 14, 15, 45), True),   # 23:45 SGT / 11:45 EDT
    (_epoch(2027, 6, 14, 16, 0), False),   # 00:00 SGT / 12:00 EDT
    (_epoch(2027, 6, 14, 4, 0), True),     # 12:00 SGT / 00:00 EDT
    # Tuan chuyen DST 2027: spring forward 14/03, fall back 07/11.
    (_epoch(2027, 3, 14, 16, 30), False),  # 00:30 SGT / 12:30 EDT
    (_epoch(2027, 3, 15, 15, 45), True),   # 23:45 SGT / 11:45 EDT
    (_epoch(2027, 11, 7, 16, 45), True),   # 00:45 SGT / 11:45 EST
    (_epoch(2027, 11, 7, 17, 0), False),   # 01:00 SGT / 12:00 EST
]


@pytest.mark.parametrize("bar_time,inside", BOUNDARIES)
def test_awake_gate_boundaries(bar_time, inside):
    cfg = _shipped_cfg()
    rules = resolve_soft_rules(cfg, "xauusd", "XAUUSD")
    ctx = {"bar_time": bar_time, "d1_regimes": {20: "up"},
           "d1_adx": 25.0, "d1_persist": 5}
    action, _scale, _applied, block = apply_soft_rules(
        rules, "BUY", ctx)
    if inside:
        assert action == "BUY" and block is None
    else:
        assert action == "HOLD"
        assert "awake-window" in block


def test_awake_gate_fail_closed_without_bar_time():
    cond = {"type": "hour_window", "hours": SGT_HOURS,
            "tz": "Asia/Singapore"}
    assert evaluate_condition(cond, {"bar_time": None}) is False
    assert evaluate_condition(cond, {}) is False


def _buy_bars(t_end):
    changes = [1, 1, 1, -1.8] * 40
    closes = [100.0]
    for d in changes:
        closes.append(round(closes[-1] + d, 6))
    n = len(closes)
    bars = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        bars.append({"time": t_end - (n - 1 - i) * 900, "open": o,
                     "high": max(o, c) + 1.2,
                     "low": min(o, c) - 0.15, "close": c})
    return bars


def test_signal_gate_end_to_end_and_exit_path_ungated():
    cfg = _shipped_cfg()
    xa = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    kw = dict(d1_regimes={20: "up"}, d1_adx=25.0, d1_persist=5)
    action, reason, levels = xa.signal(
        _buy_bars(_epoch(2026, 12, 14, 4, 0)), **kw)
    assert action == "BUY"
    assert levels is not None
    # Ngoai khung: BUY tho bi cong thanh HOLD, ly do neu ten rule.
    action, reason, levels = xa.signal(
        _buy_bars(_epoch(2026, 12, 14, 3, 45)), **kw)
    assert action == "HOLD"
    assert "xauusd-awake-window-sgt" in reason
    assert levels is None
    # Duong thoat lenh (apply_soft_rules=False, reversal_exit dung)
    # khong bi cong gio.
    action, _reason, levels = xa.signal(
        _buy_bars(_epoch(2026, 12, 14, 3, 45)),
        apply_soft_rules=False, **kw)
    assert action == "BUY"
    assert levels is not None


# ------------------------------------------------- FTMO1 giu nguyen
def test_pre_v77_backup_is_ftmo1_state():
    backup = REPO_ROOT / "docs" / "rule-backups" / \
        "config.example.ftmo1-pre-aw1.2026-12-14.yaml"
    with open(backup, encoding="utf-8") as f:
        old = yaml.safe_load(f)
    xau = old["strategy"]["per_symbol"]["XAUUSD"]
    assert xau["sma_fast"] == 10
    assert xau["tp_mult"] == 2.0
    assert xau["max_hold_bars"] == 144
    assert not any(r["name"].startswith("xauusd-awake-window")
                   for r in old["strategy"]["soft_rules"])


def test_aw1_confirmation_config_matches_ship():
    cfg = load_config(str(REPO_ROOT / "config.aw1.yaml"))
    assert cfg["strategy"]["per_symbol"]["XAUUSD"] == AW1_PARAMS
    rules = resolve_soft_rules(cfg, "xauusd", "XAUUSD")
    assert [r["name"] for r in rules] == D1_RULES + AWAKE_RULES


# ---------------------------------------------------------- phone TA
def _phone_module():
    sys.path.insert(0, str(REPO_ROOT / "phone-ta"))
    import phone_ta
    return phone_ta


def test_phone_params_and_gate_mirror_aw1():
    phone = _phone_module()
    assert phone.P["sma_fast"] == 12
    assert phone.P["sma_slow"] == 34
    assert phone.P["rsi_buy_high"] == 70
    assert phone.P["rsi_sell_high"] == 50
    assert phone.P["tp_sl_mult"] == 2.5
    for bar_time, inside in BOUNDARIES:
        assert phone.awake(bar_time) is inside, bar_time
    assert phone.awake(None) is False


def test_phone_signal_gate():
    phone = _phone_module()
    # Cung chuoi gia BUY nhu test Windows (RSI ~58, ADX du manh).
    changes = [1, 1, 1, -1.8] * 40
    closes = [100.0]
    for d in changes:
        closes.append(round(closes[-1] + d, 6))
    m15 = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        m15.append((o, max(o, c) + 1.2, min(o, c) - 0.15, c))
    h1 = m15[::4]
    # D1 tang deu 30 ngay: regime up, persist du, ADX du.
    d1 = [(100.0 + i, 101.0 + i, 99.5 + i, 100.5 + i)
          for i in range(30)]
    signal, reason, _ind = phone.compute_signal(
        m15, h1, d1, bar_time=_epoch(2026, 12, 14, 4, 0))
    assert signal == "BUY", reason
    signal, reason, _ind = phone.compute_signal(
        m15, h1, d1, bar_time=_epoch(2026, 12, 14, 3, 45))
    assert signal == "HOLD"
    assert "awake" in reason.lower()
