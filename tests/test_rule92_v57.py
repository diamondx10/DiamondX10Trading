"""Test muc 92 (v57): BNBUSD them lai RESEARCH ONLY (Phu yeu cau
2026-12-05) — co trong data.symbols + per_symbol voi params
placeholder ship tu truoc v56 (lay tu backup v55) de backfill du
lieu Exness + backtest; KHONG nam trong tap live 6 symbol, KHONG
co rule da san, KHONG sinh verdict.

Chi dung bar gia (fake) + config that cua repo, khong can MT5,
khong co network.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.backtest import run_backtest
from diamondx10.config import load_config
from diamondx10.live import (
    _desk_symbols,
    live_enabled_symbols,
    symbol_schedule,
)
from diamondx10.strategies import build_strategy
from diamondx10.strategies.base import Strategy
from diamondx10.strategies.soft_rules import (
    resolve_soft_rules,
    validate_soft_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _shipped_cfg():
    return load_config(str(REPO_ROOT / "config.example.yaml"))


def _bars(closes, step=900, t0=0, half=0.5):
    return [{"time": t0 + i * step, "open": c, "high": c + half,
             "low": c - half, "close": c}
            for i, c in enumerate(closes)]


def _m15_uptrend_bars(n=200):
    closes = [100.0]
    for i in range(n - 1):
        closes.append(round(closes[-1] + (0.75 if i % 2 == 0 else -2 / 3),
                            6))
    return _bars(closes, step=900, t0=0)


def _h1_up_bars(n=110):
    closes = [100.0 + i * 1.0 for i in range(n)]
    return _bars(closes, step=3600, t0=-216000)


# ---------------- config ship: BNB research-only ----------------

def test_shipped_config_bnb_back_with_placeholder_params():
    cfg = _shipped_cfg()
    assert cfg["data"]["symbols"]["crypto"] == [
        "BTCUSD", "ETHUSD", "BNBUSD"]
    strat = build_strategy("crypto", symbol="BNBUSD", cfg=cfg)
    p = strat.params
    # Params placeholder nguyen van tu backup v55 (truoc v56).
    assert (p["sma_fast"], p["sma_slow"]) == (10, 30)
    assert p["adx_min"] == 20 and p["min_atr_pct"] == 0.0010
    # Khong co soft rule nao ship cho BNBUSD.
    assert strat.soft_rules == []
    # BNBUSD khong co muc risk rieng -> dung muc chung cua bang.
    assert "BNBUSD" not in cfg["risk"]["per_symbol_pct"]


def test_shipped_config_bnb_not_live():
    cfg = _shipped_cfg()
    # Tap live tu v58 (muc 93) chi con 3 symbol xac nhan tren
    # Exness; tu v60 (muc 94) con 2 symbol (XAUUSD + EURUSD);
    # tu v66 (muc 98) con 1 symbol (XAUUSD, FTMO1);
    # BNBUSD van ngoai tap live.
    assert live_enabled_symbols(cfg) == {
        "XAUUSD", "EURUSD", "AUDUSD"}  # muc 110: + tang tham do
    assert "BNBUSD" not in symbol_schedule(cfg)
    # Desk crypto khong con symbol live nao (BTCUSD cung da rut
    # thanh research-only o muc 94).
    assert _desk_symbols(cfg, "crypto") == []


# ---------------- duong backtest: Strategy khong sup ----------------

_BNB_RULE = {"name": "bnbusd-test-rule", "scope": {"symbol": "BNBUSD"},
             "effect": "block",
             "condition": {"type": "d1_persist_min", "days": 3}}


def test_bnb_scoped_soft_rule_validates_with_default_set():
    # KNOWN_SYMBOLS mac dinh phai co BNBUSD (v57 them lai) — neu
    # khong, validate bang danh sach mac dinh se bao loi nhu bug
    # muc 91 voi dau.
    out = validate_soft_rules([_BNB_RULE])
    assert out[0]["scope"] == {"symbol": "BNBUSD"}


def test_bnb_strategy_builds_with_bnb_soft_rule():
    # Duong Strategy.__init__ — noi tung sup engine truoc v56 khi
    # symbol khong co trong KNOWN_SYMBOLS mac dinh.
    strat = Strategy(soft_rules=[_BNB_RULE])
    assert [r["name"] for r in strat.soft_rules] == ["bnbusd-test-rule"]


def test_bnb_soft_rule_resolves_from_config():
    cfg = _shipped_cfg()
    cfg["strategy"] = dict(cfg["strategy"])
    cfg["strategy"]["soft_rules"] = list(
        cfg["strategy"].get("soft_rules") or []) + [_BNB_RULE]
    resolved = resolve_soft_rules(cfg, "crypto", "BNBUSD")
    assert [r["name"] for r in resolved] == ["bnbusd-test-rule"]
    strat = build_strategy("crypto", symbol="BNBUSD", cfg=cfg)
    assert [r["name"] for r in strat.soft_rules] == ["bnbusd-test-rule"]


def test_backtest_bnb_runs_on_fake_bars():
    # Backtest BNBUSD chay tron duong engine (khong loi symbol la).
    cfg = _shipped_cfg()
    result = run_backtest(
        "crypto", 30, cfg=cfg, symbols=["BNBUSD"],
        bars_by_symbol={"BNBUSD": _m15_uptrend_bars()},
        trend_bars_by_symbol={"BNBUSD": _h1_up_bars()})
    assert isinstance(result["trades"], list)
    for trade in result["trades"]:
        assert trade["symbol"] == "BNBUSD"
