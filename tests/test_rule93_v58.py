"""Test muc 93 (v58): thu hep TOAN BO he thong chay ve 3 symbol
da xac nhan tren Exness — XAUUSD / EURUSD / BTCUSD (Phu chot
2026-12-05 sau bang xac nhan Exness: EU-P1 + BTC-P1 + R2 dat;
NVDA-P1 mot phan — WR < 45% — khong chon; INTC-P1 + USOIL-P1
that bai).

- Live: live.enabled_symbols dung 3 symbol + capital.active_desks
  con 3 desk (xauusd / forex / crypto) -> von demo chia 3.
- Lech pha: XAUUSD +0s, EURUSD +60s, BTCUSD +120s.
- verdict-watch / verdict-pull mac dinh chi keo 3 symbol nay
  (watched_symbols loc theo live.enabled_symbols); --desk /
  --symbol van la override cua nguoi van hanh (khong loc).
- data.symbols / backtest / nghien cuu KHONG doi: cac symbol
  khac van du trong config.

Khong can MT5, khong network: git pull duoc bo qua bang no_git.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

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
from diamondx10.synthesis import load_verdicts

REPO_ROOT = Path(__file__).resolve().parents[1]


def _shipped_cfg():
    return load_config(str(REPO_ROOT / "config.example.yaml"))


class _Account:
    def __init__(self, balance):
        self.balance = balance


# ---------------------------------------------------------- live set
def test_shipped_live_set_is_confirmed_three():
    cfg = _shipped_cfg()
    # Thu tu trong config: XAUUSD dau tien.
    assert cfg["live"]["enabled_symbols"] == [
        "XAUUSD", "EURUSD", "BTCUSD"]
    assert live_enabled_symbols(cfg) == {
        "XAUUSD", "EURUSD", "BTCUSD"}
    assert active_live_desks(cfg) == ["xauusd", "forex", "crypto"]


def test_shipped_stagger_offsets_three_symbols():
    cfg = _shipped_cfg()
    assert symbol_schedule(cfg) == {
        "XAUUSD": 0, "EURUSD": 60, "BTCUSD": 120}


def test_shipped_capital_split_three_desks():
    # Code that: resolve_live_capital chia balance cho
    # len(capital.active_desks) — 3 desk -> 3.333,33/desk o
    # balance 10.000; moi desk dung 1 symbol live nen symbol
    # nhan ca von desk.
    cfg = _shipped_cfg()
    total, caps = resolve_live_capital(cfg, _Account(10000.0))
    assert total == pytest.approx(10000.0)
    assert caps == {"xauusd": pytest.approx(10000.0 / 3),
                    "forex": pytest.approx(10000.0 / 3),
                    "crypto": pytest.approx(10000.0 / 3)}
    expected_risk = {"XAUUSD": 333.33, "EURUSD": 100.00,
                     "BTCUSD": 266.67}
    for desk, symbol in (("xauusd", "XAUUSD"), ("forex", "EURUSD"),
                         ("crypto", "BTCUSD")):
        symbols = _desk_symbols(cfg, desk)
        assert symbols == [symbol]
        per_symbol = split_desk_capital(caps[desk], len(symbols))
        risk = per_symbol * risk_pct_for_symbol(cfg, symbol) / 100.0
        assert risk == pytest.approx(expected_risk[symbol], abs=0.01)


def test_research_coverage_unchanged():
    # data.symbols giu nguyen ca 10 symbol (data + backtest +
    # nghien cuu); chi live + verdict moi thu hep.
    cfg = _shipped_cfg()
    symbols = cfg["data"]["symbols"]
    assert symbols["xauusd"] == ["XAUUSD"]
    assert symbols["forex"] == ["EURUSD"]
    assert symbols["crypto"] == ["BTCUSD", "ETHUSD", "BNBUSD"]
    assert symbols["us_securities"] == ["AMD", "INTC", "NVDA"]
    assert symbols["oil"] == ["UKOIL", "USOIL"]


# ---------------------------------------------------- verdict-watch
def test_watched_symbols_default_is_live_set():
    cfg = _shipped_cfg()
    pairs = verdict_auto.watched_symbols(cfg)
    assert {s for _d, s in pairs} == {"XAUUSD", "EURUSD", "BTCUSD"}
    assert {d for d, _s in pairs} == {"xauusd", "forex", "crypto"}


def test_watched_symbols_desk_override_unfiltered():
    # --desk la override cua nguoi van hanh: keo ca symbol khong
    # live cua desk do, khong loc theo tap live.
    cfg = _shipped_cfg()
    assert verdict_auto.watched_symbols(cfg, desk="oil") == [
        ("oil", "UKOIL"), ("oil", "USOIL")]
    assert verdict_auto.watched_symbols(cfg, desk="crypto") == [
        ("crypto", "BTCUSD"), ("crypto", "ETHUSD"),
        ("crypto", "BNBUSD")]


def test_watched_symbols_no_enabled_key_watches_all():
    # Config cu khong co live.enabled_symbols -> khong loc
    # (tuong thich nguoc nhu live).
    cfg = _shipped_cfg()
    del cfg["live"]["enabled_symbols"]
    pairs = verdict_auto.watched_symbols(cfg)
    assert len(pairs) == 10


def _verdict(desk, symbol, direction="buy"):
    return {"desk": desk, "analyst": "Rich", "direction": direction,
            "confidence": 0.8, "drivers": ["d"], "risks": ["r"],
            "note": "test", "symbol": symbol,
            "created_utc": datetime.now(timezone.utc).isoformat()}


def test_pull_all_stores_only_live_symbols(tmp_path):
    repo = tmp_path / "repo"
    vdir = repo / "verdicts"
    vdir.mkdir(parents=True)
    for desk, symbol in (("crypto", "BTCUSD"), ("oil", "UKOIL"),
                         ("us_securities", "NVDA")):
        (vdir / f"{symbol.lower()}-latest.json").write_text(
            json.dumps(_verdict(desk, symbol)), encoding="utf-8")
    store = tmp_path / "store.json"
    rc = verdict_auto.cmd_verdict_pull_all(
        _shipped_cfg(), repo=repo, no_git=True, store_path=store)
    assert rc == 0
    verdicts = load_verdicts(store)
    assert "BTCUSD" in verdicts
    assert "UKOIL" not in verdicts
    assert "NVDA" not in verdicts
