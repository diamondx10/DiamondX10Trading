"""Phase C order-idempotency + listener guard tests.

Before any order_send, a DX10 entry for the same
symbol+direction within 20 minutes blocks the duplicate
(log + Telegram private alert). Pending recommendations carry
node_id: the other node's listener expires and refuses them.
The listener treats Telegram 409 as "another node is polling".
"""
import csv
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions  # noqa: E402
from diamondx10.execution import (  # noqa: E402
    DX10_MAGIC, check_duplicate_order, close_position,
    place_demo_order)
from diamondx10.listener import (  # noqa: E402
    close_pending_position, place_pending_order, run_listener)
from diamondx10.node_guard import (  # noqa: E402
    MemoryHeartbeatStore, NodeGuard, NodeGuardRefused,
    set_active_guard)
from diamondx10.pending import PendingOrderStore  # noqa: E402
from diamondx10.portfolio_review import PendingCloseStore  # noqa: E402

CFG = {"telegram": {"chat_id": "1234567890", "bot_token": "TEST"},
       "mt5": {"demo_only": True},
       "node_guard": {"enabled": True, "freshness_min": 20,
                      "force": False}}
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
NOW_TS = NOW.timestamp()


@pytest.fixture(autouse=True)
def _reset_active_guard():
    set_active_guard(None)
    yield
    set_active_guard(None)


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


def raw_pos(ticket=900001, ptype=0, minutes_ago=5, magic=DX10_MAGIC,
            comment="DiamondX10", symbol="XAUUSD", volume=0.05):
    return SimpleNamespace(
        ticket=ticket, symbol=symbol, type=ptype, volume=volume,
        price_open=4200.0, price_current=4205.0, sl=4191.0,
        tp=4222.5, profit=25.0,
        time=int(NOW_TS - minutes_ago * 60),
        magic=magic, comment=comment)


class FakeMT5:
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1

    def __init__(self, positions=None, deals=None):
        self._positions = list(positions or [])
        self._deals = list(deals or [])
        self.sent_orders = []

    def initialize(self, path=None):
        return True

    def last_error(self):
        return (0, "ok")

    def symbol_info(self, symbol):
        return SimpleNamespace(name=symbol)

    def symbol_select(self, symbol, enable=True):
        return True

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=4205.0, ask=4205.3)

    def account_info(self):
        return SimpleNamespace(trade_mode=0, server="FTMO-Demo",
                               demo=True, balance=10000.0,
                               equity=10000.0)

    def positions_get(self, symbol=None, group=None, ticket=None):
        out = list(self._positions)
        if ticket is not None:
            out = [p for p in out if p.ticket == ticket]
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out

    def history_deals_get(self, *args, **kwargs):
        return list(self._deals)

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(dict(request))
        return SimpleNamespace(retcode=10009, order=777001,
                               comment="Done")


def yielded_guard(tmp_path):
    foreign = {"node_id": "android-phone", "hostname": "phone",
               "platform": "android",
               "started_utc": (NOW - timedelta(hours=1)).isoformat(),
               "last_seen_utc": NOW.isoformat(),
               "kill_switch_engaged": False, "mode": "active",
               "engine_version": "test"}
    store = MemoryHeartbeatStore(foreign)
    guard = NodeGuard(
        CFG, store=store, env={"DX10_NODE_ID": "windows-pc"},
        primary=True, now_fn=lambda: NOW,
        alert_fn=lambda text: None,
        kill_switch_path=tmp_path / "ks.json",
        ownership_path=tmp_path / "ownership.json")
    guard.startup()
    assert guard.role == "yielded"
    return guard


# ---------------------------------------------------------- duplicate check
def test_duplicate_within_window_blocked():
    mt5 = FakeMT5([raw_pos(minutes_ago=5)])
    dup, detail = check_duplicate_order(
        mt5, symbol="XAUUSD", action="BUY", now=NOW_TS)
    assert dup is True
    assert "900001" in detail


def test_duplicate_outside_window_allowed():
    mt5 = FakeMT5([raw_pos(minutes_ago=25)])
    dup, _ = check_duplicate_order(
        mt5, symbol="XAUUSD", action="BUY", now=NOW_TS)
    assert dup is False


def test_duplicate_different_direction_allowed():
    mt5 = FakeMT5([raw_pos(ptype=1, minutes_ago=5)])  # SELL open
    dup, _ = check_duplicate_order(
        mt5, symbol="XAUUSD", action="BUY", now=NOW_TS)
    assert dup is False


def test_foreign_magic_position_does_not_block():
    mt5 = FakeMT5([raw_pos(minutes_ago=5, magic=777,
                           comment="manual")])
    dup, _ = check_duplicate_order(
        mt5, symbol="XAUUSD", action="BUY", now=NOW_TS)
    assert dup is False


def test_recent_entry_deal_blocks_after_close():
    deal = SimpleNamespace(
        entry=0, type=0, symbol="XAUUSD", magic=DX10_MAGIC,
        time=int(NOW_TS - 3 * 60), position_id=900001)
    mt5 = FakeMT5([], deals=[deal])
    dup, _ = check_duplicate_order(
        mt5, symbol="XAUUSD", action="BUY", now=NOW_TS)
    assert dup is True


def test_duplicate_check_never_raises():
    class Broken:
        def positions_get(self, **kw):
            raise RuntimeError("down")

        def history_deals_get(self, *a, **k):
            raise RuntimeError("down")

    dup, _ = check_duplicate_order(
        Broken(), symbol="XAUUSD", action="BUY", now=NOW_TS)
    assert dup is False


# ---------------------------------------------------------- execution gate
def _place(mt5, **kwargs):
    return place_demo_order(
        mt5, symbol="XAUUSD", action="BUY", volume=0.05,
        price=4205.0, sl=4191.0, tp=4222.5, desk="xauusd",
        manager="Yuling Pan", cfg=CFG,
        account_info=mt5.account_info(), server="FTMO-Demo",
        **kwargs)


def test_place_demo_order_duplicate_blocked(tmp_decisions,
                                            monkeypatch):
    log_path, _ = tmp_decisions
    monkeypatch.setattr(time, "time", lambda: NOW_TS)
    alerts = []
    monkeypatch.setattr(
        "diamondx10.execution._duplicate_alert",
        lambda cfg, symbol, action, detail:
        alerts.append((symbol, detail)))
    mt5 = FakeMT5([raw_pos(minutes_ago=5)])
    with pytest.raises(NodeGuardRefused):
        _place(mt5)
    assert mt5.sent_orders == []
    assert "DUPLICATE-ORDER-BLOCKED" in _actions(log_path)
    assert alerts and alerts[0][0] == "XAUUSD"


def test_place_demo_order_allowed_outside_window(tmp_decisions,
                                                 monkeypatch):
    monkeypatch.setattr(time, "time", lambda: NOW_TS)
    mt5 = FakeMT5([raw_pos(minutes_ago=45)])
    result = _place(mt5)
    assert result["order"] == 777001
    assert len(mt5.sent_orders) == 1
    assert mt5.sent_orders[0]["magic"] == DX10_MAGIC


def test_place_demo_order_guard_gate(tmp_decisions, tmp_path):
    guard = yielded_guard(tmp_path)
    mt5 = FakeMT5()
    with pytest.raises(NodeGuardRefused):
        _place(mt5, node_guard=guard)
    assert mt5.sent_orders == []


def test_close_position_guard_gate(tmp_decisions, tmp_path):
    guard = yielded_guard(tmp_path)
    mt5 = FakeMT5([raw_pos()])
    position = {"ticket": 900001, "symbol": "XAUUSD",
                "side": "BUY", "volume": 0.05, "entry": 4200.0,
                "sl": 4191.0, "tp": 4222.5}
    with pytest.raises(NodeGuardRefused):
        close_position(
            mt5, symbol="XAUUSD", position=position,
            desk="xauusd", manager="Yuling Pan", cfg=CFG,
            account_info=mt5.account_info(), server="FTMO-Demo",
            node_guard=guard)
    assert mt5.sent_orders == []


# ---------------------------------------------------------- listener pendings
def _pending_store(tmp_path, node_id="windows-pc"):
    store = PendingOrderStore(path=tmp_path / "pending.json")
    order_id = store.create({
        "desk": "xauusd", "symbol": "XAUUSD", "action": "BUY",
        "volume": 0.05, "price": 4205.0, "sl": 4191.0,
        "tp": 4222.5, "manager": "Yuling Pan",
        "node_id": node_id})
    return store, order_id


def test_pending_carries_node_id(tmp_path, monkeypatch):
    monkeypatch.setenv("DX10_NODE_ID", "windows-pc")
    store = PendingOrderStore(path=tmp_path / "pending.json")
    order_id = store.create({
        "desk": "xauusd", "symbol": "XAUUSD", "action": "BUY",
        "volume": 0.05, "price": 4205.0, "sl": 4191.0,
        "tp": 4222.5, "manager": "Yuling Pan"})
    record, _ = store.resolve(order_id)
    assert record["node_id"] == "windows-pc"


def test_foreign_pending_expired_and_refused(tmp_decisions, tmp_path):
    log_path, _ = tmp_decisions
    store, order_id = _pending_store(tmp_path, node_id="android-phone")
    mt5 = FakeMT5()
    result = place_pending_order(CFG, mt5, store, order_id)
    assert result["ok"] is False
    assert result["kind"] == "refused"
    assert mt5.sent_orders == []
    record, reason = store.resolve(order_id)
    assert record is None  # expired, no longer resolvable
    assert "FOREIGN-PENDING-EXPIRED" in _actions(log_path)


def test_own_pending_places(tmp_decisions, tmp_path, monkeypatch):
    monkeypatch.setenv("DX10_NODE_ID", "windows-pc")
    store, order_id = _pending_store(tmp_path)
    mt5 = FakeMT5()
    result = place_pending_order(CFG, mt5, store, order_id)
    assert result["ok"] is True
    assert result["kind"] == "placed"
    assert len(mt5.sent_orders) == 1


def test_listener_duplicate_refused(tmp_decisions, tmp_path,
                                    monkeypatch):
    monkeypatch.setenv("DX10_NODE_ID", "windows-pc")
    monkeypatch.setattr(time, "time", lambda: NOW_TS)
    store, order_id = _pending_store(tmp_path)
    mt5 = FakeMT5([raw_pos(minutes_ago=5)])
    result = place_pending_order(CFG, mt5, store, order_id)
    assert result["ok"] is False
    assert result["kind"] == "refused"
    assert "Duplicate" in result["reason"]
    assert mt5.sent_orders == []


def test_listener_guard_refused(tmp_decisions, tmp_path):
    store, order_id = _pending_store(tmp_path)
    guard = yielded_guard(tmp_path)
    mt5 = FakeMT5()
    result = place_pending_order(CFG, mt5, store, order_id,
                                 node_guard=guard)
    assert result["ok"] is False
    assert result["kind"] == "refused"
    assert mt5.sent_orders == []


def test_foreign_pending_close_refused(tmp_decisions, tmp_path):
    log_path, _ = tmp_decisions
    closes = PendingCloseStore(path=tmp_path / "closes.json")
    close_id = closes.create({
        "desk": "xauusd", "symbol": "XAUUSD", "ticket": 900001,
        "side": "BUY", "manager": "Yuling Pan",
        "node_id": "android-phone"})
    mt5 = FakeMT5([raw_pos()])
    result = close_pending_position(CFG, mt5, closes, close_id)
    assert result["ok"] is False
    assert result["kind"] == "refused"
    assert mt5.sent_orders == []
    assert "FOREIGN-PENDING-EXPIRED" in _actions(log_path)


# ---------------------------------------------------------- listener 409
class FakeTelegram409:
    def __init__(self):
        self.polls = 0

    def get_updates_status(self, offset=None, timeout=30, cfg=None):
        self.polls += 1
        return None, "conflict"

    def get_updates(self, offset=None, timeout=30, cfg=None):
        raise AssertionError("status API must be preferred")

    def answer_callback_query(self, *a, **k):
        return True

    def edit_message_text(self, *a, **k):
        return True


class FakeTelegramOK:
    def __init__(self):
        self.polls = 0

    def get_updates_status(self, offset=None, timeout=30, cfg=None):
        self.polls += 1
        return [], None

    def get_updates(self, offset=None, timeout=30, cfg=None):
        return []

    def answer_callback_query(self, *a, **k):
        return True

    def edit_message_text(self, *a, **k):
        return True


def test_listener_409_backoff_once(tmp_decisions, tmp_path):
    log_path, _ = tmp_decisions
    tg = FakeTelegram409()
    rc = run_listener(CFG, telegram=tg, mt5_module=FakeMT5(),
                      pending_store=PendingOrderStore(
                          path=tmp_path / "p.json"),
                      once=True)
    assert rc == 1
    assert tg.polls == 1
    assert "TELEGRAM-409-CONFLICT" in _actions(log_path)


def test_listener_409_yields_to_fresh_foreign(tmp_decisions, tmp_path):
    # 409 + foreign heartbeat fresh: listener must not keep
    # polling — once mode returns 1 after the conflict.
    tg = FakeTelegram409()
    guard = yielded_guard(tmp_path)
    rc = run_listener(CFG, telegram=tg, mt5_module=FakeMT5(),
                      pending_store=PendingOrderStore(
                          path=tmp_path / "p.json"),
                      once=True, node_guard=guard)
    assert rc == 1
    assert tg.polls == 0  # yielded at startup, never polled


def test_listener_yielded_startup_waits(tmp_decisions, tmp_path):
    tg = FakeTelegramOK()
    guard = yielded_guard(tmp_path)
    rc = run_listener(CFG, telegram=tg, mt5_module=FakeMT5(),
                      pending_store=PendingOrderStore(
                          path=tmp_path / "p.json"),
                      once=True, node_guard=guard)
    assert rc == 1
    assert tg.polls == 0


def test_listener_active_polls(tmp_decisions, tmp_path):
    tg = FakeTelegramOK()
    store = MemoryHeartbeatStore()
    guard = NodeGuard(
        CFG, store=store, env={"DX10_NODE_ID": "windows-pc"},
        primary=False, now_fn=lambda: NOW,
        alert_fn=lambda text: None,
        kill_switch_path=tmp_path / "ks.json",
        ownership_path=tmp_path / "ownership.json")
    # Primary claims first (live loop), listener participates.
    primary = NodeGuard(
        CFG, store=store, env={"DX10_NODE_ID": "windows-pc"},
        primary=True, now_fn=lambda: NOW,
        alert_fn=lambda text: None,
        kill_switch_path=tmp_path / "ks.json",
        ownership_path=tmp_path / "ownership.json")
    primary.startup()
    rc = run_listener(CFG, telegram=tg, mt5_module=FakeMT5(),
                      pending_store=PendingOrderStore(
                          path=tmp_path / "p.json"),
                      once=True, node_guard=guard)
    assert rc == 0
    assert tg.polls == 1
