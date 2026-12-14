"""Phase C startup-adoption tests.

On becoming active, a node rebuilds its local position book
from MT5 truth: DX10 positions adopted with real open epochs
(age / R / max_hold keep working), foreign positions watch-
only, drawdown guard re-anchored, day-loss baseline seeded
from history deals.
"""
import csv
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import adoption, decisions, portfolio_review  # noqa: E402
from diamondx10.positions import new_position, reconcile_positions  # noqa: E402
from diamondx10.risk import DrawdownGuard  # noqa: E402

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
CFG = {"fund": {"desks": {"xauusd": {"manager": "Yuling Pan"}}},
       "portfolio": {}}
DESKS = {"forex": 2500, "xauusd": 2500, "crypto": 2500,
         "us_securities": 2500}


@pytest.fixture
def tmp_decisions(monkeypatch, tmp_path):
    log_path = tmp_path / "decisions-log.csv"
    state_path = tmp_path / "equity-state.json"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    return log_path, state_path


def _actions(log_path):
    if not log_path.exists():
        return []
    with open(log_path, newline="", encoding="utf-8") as f:
        return [r["action"] for r in csv.DictReader(f)]


def raw_pos(ticket=900001, ptype=0, volume=0.05, entry=4200.0,
            sl=4191.0, tp=4222.5, profit=-45.0, opened_hours_ago=6,
            magic=20261126, comment="DiamondX10", symbol="XAUUSD"):
    opened = int((NOW - timedelta(hours=opened_hours_ago)).timestamp())
    return SimpleNamespace(
        ticket=ticket, symbol=symbol, type=ptype, volume=volume,
        price_open=entry, price_current=entry - 9.0, sl=sl, tp=tp,
        profit=profit, time=opened, magic=magic, comment=comment)


class FakeMT5:
    def __init__(self, positions=None, deals=None, balance=9850.0,
                 equity=9805.0):
        self._positions = list(positions or [])
        self._deals = list(deals or [])
        self._balance = balance
        self._equity = equity

    def positions_get(self, symbol=None, group=None, ticket=None):
        out = list(self._positions)
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out

    def history_deals_get(self, *args, **kwargs):
        return list(self._deals)

    def account_info(self):
        return SimpleNamespace(balance=self._balance,
                               equity=self._equity)


def _adopt(mt5, positions=None, **kwargs):
    return adoption.adopt_symbol_positions(
        CFG, "xauusd", "XAUUSD", mt5=mt5,
        positions=positions if positions is not None else [],
        now=NOW, **kwargs)


# ---------------------------------------------------------- adoption
def test_adopt_dx10_position_into_empty_book(tmp_decisions):
    log_path, _ = tmp_decisions
    positions = []
    report = _adopt(FakeMT5([raw_pos()]), positions)
    assert report["adopted"] == [900001]
    assert report["changed"] is True
    assert len(positions) == 1
    entry = positions[0]
    assert entry["ticket"] == 900001
    assert entry["adopted"] is True
    assert entry["direction"] == "BUY"
    assert entry["entry"] == pytest.approx(4200.0)
    assert entry["sl"] == pytest.approx(4191.0)
    assert entry["tp"] == pytest.approx(4222.5)
    # Real open epoch preserved -> age vs max_hold works.
    expected_open = int((NOW - timedelta(hours=6)).timestamp())
    assert entry["opened_epoch"] == pytest.approx(expected_open)
    # ATR approximated from SL distance / 3.0 (XA-AW1 SL = 3xATR).
    assert entry["atr"] == pytest.approx(3.0)
    assert "ADOPT-POSITION" in _actions(log_path)


def test_adopt_enriches_matching_book_entry(tmp_decisions):
    existing = new_position("xauusd", "XAUUSD", "BUY", 4200.0,
                            4191.0, 4222.5, 0.05, 100, 3.0)
    existing["opened_date"] = NOW.date().isoformat()
    positions = [existing]
    report = _adopt(FakeMT5([raw_pos()]), positions)
    assert report["enriched"] == [900001]
    assert report["adopted"] == []
    assert len(positions) == 1
    assert positions[0]["ticket"] == 900001
    assert positions[0]["adopted"] is True


def test_adopt_matches_by_ticket_first(tmp_decisions):
    existing = new_position("xauusd", "XAUUSD", "BUY", 4100.0,
                            4091.0, 4122.5, 0.05, 100, 3.0)
    existing["ticket"] = 900001
    positions = [existing]
    report = _adopt(FakeMT5([raw_pos()]), positions)
    assert report["enriched"] == [900001]
    assert len(positions) == 1


def test_foreign_position_watch_only_not_in_book(tmp_decisions):
    log_path, _ = tmp_decisions
    positions = []
    report = _adopt(
        FakeMT5([raw_pos(magic=777, comment="manual")]), positions)
    assert report["foreign"] == [900001]
    assert positions == []
    assert "ADOPT-FOREIGN-WATCHONLY" in _actions(log_path)


def test_missing_magic_counts_as_dx10(tmp_decisions):
    pos = raw_pos()
    del pos.magic
    positions = []
    report = _adopt(FakeMT5([pos]), positions)
    assert report["adopted"] == [900001]


def test_adopt_no_positions_no_change(tmp_decisions):
    report = _adopt(FakeMT5([]), [])
    assert report["changed"] is False
    assert report["balance"] == pytest.approx(9850.0)
    assert report["equity"] == pytest.approx(9805.0)


def test_adopt_survives_mt5_failure(tmp_decisions):
    class Broken:
        def positions_get(self, **kwargs):
            raise RuntimeError("bridge down")

    report = _adopt(Broken(), [])
    assert report["changed"] is False


def test_adopted_position_without_sl_uses_current_atr(tmp_decisions):
    positions = []
    _adopt(FakeMT5([raw_pos(sl=0.0, tp=0.0)]), positions,
           atr_value=4.2)
    assert positions[0]["atr"] == pytest.approx(4.2)


# ---------------------------------------------------------- review on adopted facts
def test_aged_adopted_position_watches_immediately():
    # Opened 17h ago; XA-AW1 max_hold 72 M15 bars = 18h.
    pos = portfolio_review.normalize_position(
        raw_pos(opened_hours_ago=17, profit=-120.0))
    pos["magic"] = 20261126
    review = portfolio_review.review_position(
        pos, "BUY", None, CFG, now=NOW, max_hold_bars=72,
        bar_minutes=15, contract_size=100)
    assert review["age_frac"] == pytest.approx(17 / 18, abs=0.02)
    assert review["action"] == "watch"
    assert review["pnl_r"] is not None and review["pnl_r"] < 0


def test_foreign_position_review_never_closes(tmp_decisions, tmp_path):
    # TA flips against a foreign position: review demotes the
    # close to watch and creates no pending close.
    cfg = {"portfolio": {"close_on_ta_flip": True},
           "mt5": {"demo_only": True}}
    foreign = raw_pos(magic=777, comment="manual")
    mt5 = FakeMT5([foreign])
    sent = []
    result = portfolio_review.run_portfolio_review(
        cfg, "xauusd", "XAUUSD", mt5=mt5, ta_signal="SELL",
        fa_verdict=None, now=NOW,
        send=lambda text, reply_markup=None: sent.append(text),
        state_path=tmp_path / "review-state.json",
        close_store=portfolio_review.PendingCloseStore(
            path=tmp_path / "pending-closes.json"),
        max_hold_bars=72)
    rows = result["positions"] if isinstance(result, dict) else result
    row = rows[0]
    assert row["foreign"] is True
    assert row["action"] == "watch"
    assert not row.get("pending_close_id")


def test_dx10_position_review_can_close(tmp_decisions, tmp_path):
    cfg = {"portfolio": {"close_on_ta_flip": True},
           "mt5": {"demo_only": True}}
    mt5 = FakeMT5([raw_pos()])
    result = portfolio_review.run_portfolio_review(
        cfg, "xauusd", "XAUUSD", mt5=mt5, ta_signal="SELL",
        fa_verdict=None, now=NOW, send=lambda *a, **k: None,
        state_path=tmp_path / "review-state.json",
        close_store=portfolio_review.PendingCloseStore(
            path=tmp_path / "pending-closes.json"),
        max_hold_bars=72)
    rows = result["positions"] if isinstance(result, dict) else result
    assert rows[0]["foreign"] is False


# ---------------------------------------------------------- guard + baseline
def test_reanchor_guard_to_live_balance():
    guard = DrawdownGuard(10000, DESKS, max_drawdown_pct=10.0,
                          desk_warning_pct=5.0)
    assert adoption.reanchor_guard(guard, 9850.0) is True
    assert guard.fund_capital == pytest.approx(9850.0)
    assert guard.fund_curve == [9850.0]
    assert guard.desk_curves["xauusd"] == [9850.0 / 4]
    assert adoption.reanchor_guard(guard, 9850.0) is False
    assert adoption.reanchor_guard(guard, None) is False


def test_realized_today_from_deals():
    deals = [
        SimpleNamespace(entry=0, profit=0.0, swap=0.0,
                        commission=-1.0),   # entry deal: skipped
        SimpleNamespace(entry=1, profit=-150.0, swap=-2.0,
                        commission=-1.0),   # closing
        SimpleNamespace(entry=1, profit=80.0, swap=0.0,
                        commission=-1.0),   # closing
    ]
    total = adoption.realized_today_from_deals(
        FakeMT5(deals=deals), now=NOW)
    assert total == pytest.approx(-74.0)


def test_realized_today_unreadable_is_none():
    class Broken:
        def history_deals_get(self, *a, **k):
            raise RuntimeError("no history")

    assert adoption.realized_today_from_deals(Broken(), now=NOW) is None


def test_day_loss_baseline_offset(tmp_path):
    path = tmp_path / "adoption-state.json"
    # MT5 says -200 realized today; local log knows -50 (the
    # other node closed -150). Offset = -150.
    offset = adoption.write_day_loss_baseline(
        -200.0, -50.0, path=path, now=NOW)
    assert offset == pytest.approx(-150.0)
    assert adoption.day_loss_baseline_offset(path=path, now=NOW) \
        == pytest.approx(-150.0)
    assert adoption.effective_realized_today(-60.0, path=path,
                                             now=NOW) \
        == pytest.approx(-210.0)
    # Next UTC day: offset expires.
    tomorrow = NOW + timedelta(days=1)
    assert adoption.day_loss_baseline_offset(path=path,
                                             now=tomorrow) == 0.0


def test_day_loss_baseline_noop_when_unreadable(tmp_path):
    path = tmp_path / "adoption-state.json"
    assert adoption.write_day_loss_baseline(None, 0.0, path=path,
                                            now=NOW) is None
    assert adoption.effective_realized_today(-10.0, path=path,
                                             now=NOW) == -10.0


# ---------------------------------------------------------- reconcile safety
def test_adopted_zero_sl_tp_not_book_closed(tmp_decisions):
    # A position whose SL/TP were removed on the broker must
    # not instantly "hit TP" (tp=0) in bar reconcile.
    positions = []
    _adopt(FakeMT5([raw_pos(sl=0.0, tp=0.0)]), positions,
           atr_value=3.0)
    guard = DrawdownGuard(10000, DESKS, max_drawdown_pct=10.0,
                          desk_warning_pct=5.0)
    bars = [{"time": int(NOW.timestamp()), "open": 4200.0,
             "high": 4210.0, "low": 4195.0, "close": 4205.0}]

    class StubStrat:
        def trailing_stop(self, entry, sl, direction, close, atr,
                          sl_initial=None):
            return sl

        def reversal_exit(self, direction, bars_):
            return False

    closed, still_open = reconcile_positions(
        guard, positions, "xauusd", "XAUUSD", bars, StubStrat(),
        fee_pct=0.0, manager="Yuling Pan")
    assert closed == []
    assert len(still_open) == 1
