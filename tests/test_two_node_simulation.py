"""Phase C two-node simulation (VM verification).

Two engine instances — node A (Windows) and node B (Android) —
share one fake broker (same FTMO account) and one fake GitHub
heartbeat store. Verifies the switching contract ông chủ
approved: manual one-of-two activation, never both active.

  1. A active -> B startup refused order paths.
  2. A graceful shutdown (released marker) -> B claims at once
     and adopts A's open position.
  3. A crash (no marker) -> B waits until the heartbeat is
     stale, then claims and adopts.
  4. Duplicate-order attempt on the incoming node is blocked.
"""
import csv
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import adoption, decisions  # noqa: E402
from diamondx10.execution import (  # noqa: E402
    DX10_MAGIC, place_demo_order)
from diamondx10.listener import run_listener  # noqa: E402
from diamondx10.node_guard import (  # noqa: E402
    MemoryHeartbeatStore, NodeGuard, NodeGuardRefused,
    set_active_guard, wait_for_active)
from diamondx10.pending import PendingOrderStore  # noqa: E402
from diamondx10.risk import DrawdownGuard  # noqa: E402

CFG = {"telegram": {"chat_id": "1234567890", "bot_token": "TEST"},
       "mt5": {"demo_only": True},
       "node_guard": {"enabled": True, "freshness_min": 20,
                      "force": False},
       "fund": {"desks": {"xauusd": {"manager": "Yuling Pan"}}}}
DESKS = {"forex": 2500, "xauusd": 2500, "crypto": 2500,
         "us_securities": 2500}


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 14, 12, 0,
                            tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class SharedBroker:
    """One fake FTMO account seen identically by both nodes."""

    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1

    def __init__(self, clock):
        self._clock = clock
        self.positions = []
        self.sent_orders = []
        self._next_ticket = 900001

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
                               equity=10025.0)

    def positions_get(self, symbol=None, group=None, ticket=None):
        out = list(self.positions)
        if ticket is not None:
            out = [p for p in out if p.ticket == ticket]
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out

    def history_deals_get(self, *args, **kwargs):
        return []

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(dict(request))
        ticket = self._next_ticket
        self._next_ticket += 1
        self.positions.append(SimpleNamespace(
            ticket=ticket, symbol=request["symbol"],
            type=request["type"], volume=request["volume"],
            price_open=request["price"],
            price_current=request["price"],
            sl=request["sl"], tp=request["tp"], profit=25.0,
            time=int(self._clock.now.timestamp()),
            magic=request["magic"], comment=request["comment"]))
        return SimpleNamespace(retcode=10009, order=ticket,
                               comment="Done")


class FakeTelegram:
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


@pytest.fixture(autouse=True)
def _reset_active_guard():
    set_active_guard(None)
    yield
    set_active_guard(None)


@pytest.fixture
def world(monkeypatch, tmp_path):
    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")
    clock = Clock()
    store = MemoryHeartbeatStore()
    broker = SharedBroker(clock)
    monkeypatch.setattr(time, "time",
                        lambda: clock.now.timestamp())

    def make_node(node_id):
        return NodeGuard(
            CFG, store=store, env={"DX10_NODE_ID": node_id},
            primary=True, now_fn=clock,
            alert_fn=lambda text: None,
            kill_switch_path=tmp_path / f"ks-{node_id}.json",
            ownership_path=tmp_path / f"own-{node_id}.json")

    return {"clock": clock, "store": store, "broker": broker,
            "make_node": make_node, "log_path": log_path,
            "tmp_path": tmp_path}


def _actions(log_path):
    if not log_path.exists():
        return []
    with open(log_path, newline="", encoding="utf-8") as f:
        return [r["action"] for r in csv.DictReader(f)]


def _place(broker, guard):
    return place_demo_order(
        broker, symbol="XAUUSD", action="BUY", volume=0.05,
        price=4205.0, sl=4191.0, tp=4222.5, desk="xauusd",
        manager="Yuling Pan", cfg=CFG,
        account_info=broker.account_info(), server="FTMO-Demo",
        node_guard=guard)


def _adopt(broker, clock, positions):
    guard = DrawdownGuard(10000, DESKS, max_drawdown_pct=10.0,
                          desk_warning_pct=5.0)
    report = adoption.adopt_symbol_positions(
        CFG, "xauusd", "XAUUSD", mt5=broker, guard=guard,
        positions=positions, now=clock.now)
    if report["changed"]:
        adoption.reanchor_guard(guard, report["balance"])
    return report, guard


# ---------------------------------------------------------- scenario 1+2
def test_graceful_switch_b_adopts_a_position(world):
    clock, broker = world["clock"], world["broker"]
    a = world["make_node"]("windows-pc")
    b = world["make_node"]("android-phone")

    # A starts, claims, opens a position.
    assert a.startup()["role"] == "active"
    result = _place(broker, a)
    assert result["order"] == 900001
    assert len(broker.positions) == 1

    # B starts while A is active: refused everywhere.
    assert b.startup()["role"] == "yielded"
    with pytest.raises(NodeGuardRefused):
        _place(broker, b)
    assert len(broker.sent_orders) == 1  # only A's order
    tg = FakeTelegram()
    rc = run_listener(CFG, telegram=tg, mt5_module=broker,
                      pending_store=PendingOrderStore(
                          path=world["tmp_path"] / "p.json"),
                      once=True, node_guard=b)
    assert rc == 1
    assert tg.polls == 0

    # A shuts down gracefully -> released marker -> B claims NOW.
    assert a.release() is True
    assert b.refresh(force=True)["role"] == "active"
    assert world["store"]._payload["node_id"] == "android-phone"

    # B adopts A's open position into its (empty) book.
    positions_b = []
    report, guard_b = _adopt(broker, clock, positions_b)
    assert report["adopted"] == [900001]
    assert positions_b[0]["ticket"] == 900001
    assert positions_b[0]["adopted"] is True
    assert guard_b.fund_capital == pytest.approx(10000.0)
    assert "ADOPT-POSITION" in _actions(world["log_path"])

    # B tries the same entry 5 minutes later: duplicate blocked.
    clock.advance(minutes=5)
    with pytest.raises(NodeGuardRefused):
        _place(broker, b)
    assert len(broker.sent_orders) == 1
    assert "DUPLICATE-ORDER-BLOCKED" in _actions(world["log_path"])

    # 25 minutes after A's entry the window has passed.
    clock.advance(minutes=20)
    result = _place(broker, b)
    assert result["order"] == 900002
    assert len(broker.sent_orders) == 2


# ---------------------------------------------------------- scenario 3
def test_crash_switch_b_waits_for_stale_then_claims(world):
    clock, broker = world["clock"], world["broker"]
    a = world["make_node"]("windows-pc")
    b = world["make_node"]("android-phone")

    assert a.startup()["role"] == "active"
    _place(broker, a)
    # A crashes: no release, heartbeat frozen at T0.
    assert b.startup()["role"] == "yielded"

    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock.advance(minutes=5)

    decision = wait_for_active(b, sleep_fn=fake_sleep,
                               log_fn=lambda t: None, poll_s=60)
    assert decision["role"] == "active"
    # B only claimed after the 20-min freshness window passed.
    assert clock.now >= datetime(2026, 12, 14, 12, 20,
                                 tzinfo=timezone.utc)
    assert sleeps

    positions_b = []
    report, _guard = _adopt(broker, clock, positions_b)
    assert report["adopted"] == [900001]


# ---------------------------------------------------------- scenario 4
def test_both_nodes_never_active_together(world):
    clock = world["clock"]
    a = world["make_node"]("windows-pc")
    b = world["make_node"]("android-phone")
    a.startup()
    b.startup()
    assert a.role == "active" and b.role == "yielded"
    # A refreshes (touch) — still sole owner.
    clock.advance(minutes=1)
    a.refresh(force=True)
    assert b.refresh(force=True)["role"] == "yielded"
    # Switch: A releases, B claims, A now yields on refresh.
    a.release()
    assert b.refresh(force=True)["role"] == "active"
    assert a.refresh(force=True)["role"] == "yielded"
    assert not (a.role == "active" and b.role == "active")
