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

Luu y v60 (muc 94, 2026-12-06): refocus con 2 symbol (XAUUSD
XA-M1 + EURUSD EU-P1) — cac test trang thai ship trong file nay
da cap nhat theo muc 94 (tap live 2 symbol, chia von 2 desk,
watched/pull chi 2 symbol); co che (loc theo enabled_symbols,
override khong loc, thieu khoa thi keo tat ca) khong doi. Xem
tests/test_rule94_v60.py cho goi muc 94 day du.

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
    # Ten test giu tu v58 (bo 3 xac nhan). Tu v60 (muc 94): tap
    # live con 2 symbol — XAUUSD (XA-M1) + EURUSD (EU-P1);
    # BTCUSD rut thanh research-only. Tu v66 (muc 98): tap live
    # con 1 symbol — XAUUSD (XA-M1.FTMO1); EURUSD rut thanh
    # research-only cho FTMO Challenge Phase 1.
    cfg = _shipped_cfg()
    # Thu tu trong config: XAUUSD dau tien. Muc 110 (v127): tap
    # live = XAUUSD + EURUSD/AUDUSD (tang tham do).
    assert cfg["live"]["enabled_symbols"] == [
        "XAUUSD", "EURUSD", "AUDUSD"]
    assert live_enabled_symbols(cfg) == {
        "XAUUSD", "EURUSD", "AUDUSD"}
    assert active_live_desks(cfg) == ["xauusd", "forex"]


def test_shipped_stagger_offsets_three_symbols():
    cfg = _shipped_cfg()
    assert symbol_schedule(cfg) == {
        "XAUUSD": 0, "EURUSD": 60, "AUDUSD": 120}


def test_shipped_capital_split_three_desks():
    # Code that: resolve_live_capital chia balance cho
    # len(capital.active_desks) — tu v60 con 2 desk -> 5.000,00/desk
    # o balance 10.000; moi desk dung 1 symbol live nen symbol
    # nhan ca von desk. Tu v66 (muc 98) con 1 desk -> 10.000/desk,
    # risk/lenh XAUUSD 1,5% = 150.
    cfg = _shipped_cfg()
    total, caps = resolve_live_capital(cfg, _Account(10000.0))
    assert total == pytest.approx(10000.0)
    assert caps == {"xauusd": pytest.approx(10000.0), "forex": pytest.approx(1000.0)}  # muc 110: desk tham do khong chia von
    expected_risk = {"XAUUSD": 150.00}
    for desk, symbol in (("xauusd", "XAUUSD"),):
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
    # Muc 110 (v127): AUDUSD vao data.symbols (tang tham do).
    assert symbols["forex"] == ["EURUSD", "AUDUSD"]
    assert symbols["crypto"] == ["BTCUSD", "ETHUSD", "BNBUSD"]
    assert symbols["us_securities"] == ["AMD", "INTC", "NVDA"]
    assert symbols["oil"] == ["UKOIL", "USOIL"]


# ---------------------------------------------------- verdict-watch
def test_watched_symbols_default_is_live_set():
    cfg = _shipped_cfg()
    pairs = verdict_auto.watched_symbols(cfg)
    # Tu v60 (muc 94): tap live con XAUUSD + EURUSD.
    # Tu v66 (muc 98): tap live con XAUUSD (FTMO1).
    # Muc 110 (v127): + EURUSD/AUDUSD tang tham do.
    assert {s for _d, s in pairs} == {"XAUUSD", "EURUSD", "AUDUSD"}
    assert {d for d, _s in pairs} == {"xauusd", "forex"}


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
    assert len(pairs) == 11  # muc 110: + AUDUSD


def _verdict(desk, symbol, direction="buy"):
    return {"desk": desk, "analyst": "Rich", "direction": direction,
            "confidence": 0.8, "drivers": ["d"], "risks": ["r"],
            "note": "test", "symbol": symbol,
            "created_utc": datetime.now(timezone.utc).isoformat()}


def test_pull_all_stores_only_live_symbols(tmp_path):
    repo = tmp_path / "repo"
    vdir = repo / "verdicts"
    vdir.mkdir(parents=True)
    # Tu v60 (muc 94): BTCUSD khong con la symbol live — verdict
    # cua no (neu con tren GitHub) cung KHONG duoc luu; chi
    # XAUUSD / EURUSD (tap live) moi luu.
    for desk, symbol in (("xauusd", "XAUUSD"), ("crypto", "BTCUSD"),
                         ("oil", "UKOIL"),
                         ("us_securities", "NVDA")):
        (vdir / f"{symbol.lower()}-latest.json").write_text(
            json.dumps(_verdict(desk, symbol)), encoding="utf-8")
    store = tmp_path / "store.json"
    rc = verdict_auto.cmd_verdict_pull_all(
        _shipped_cfg(), repo=repo, no_git=True, store_path=store)
    assert rc == 0
    verdicts = load_verdicts(store)
    assert "XAUUSD" in verdicts
    assert "BTCUSD" not in verdicts
    assert "UKOIL" not in verdicts
    assert "NVDA" not in verdicts
