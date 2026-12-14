"""Phase B observe-mode tests: order paths gated, gates intact.

Observe (Android parity): full live cycle runs, but order_send /
close never reach MT5, no pending orders are created, no Telegram
recommendations are sent, and would-be actions land in the
decisions log. Arming needs BOTH android_live.arm_orders=true
AND DX10_ARM_ORDERS=1.
"""
import csv
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions  # noqa: E402
from diamondx10.config import load_config  # noqa: E402
from diamondx10.execution import close_position, place_demo_order  # noqa: E402
from diamondx10.listener import run_listener  # noqa: E402
from diamondx10.live import process_symbol, run_live_cycle  # noqa: E402
from diamondx10.observe import (  # noqa: E402
    arm_requested_but_incomplete, observe_enabled, orders_armed)
from diamondx10.risk import DrawdownGuard  # noqa: E402

DESKS = {"forex": 2500, "xauusd": 2500, "crypto": 2500,
         "us_securities": 2500}


def trend_bars(pattern=(0.2, 0.2, -0.25), n=60, start=100.0):
    closes, c = [], start
    for i in range(n):
        c += pattern[i % len(pattern)]
        closes.append(round(c, 2))
    return [{"time": 1700000000 + i * 900, "open": cl - 0.05,
             "high": cl + 0.5, "low": cl - 0.5, "close": cl}
            for i, cl in enumerate(closes)]


class FakeMT5:
    TIMEFRAME_M15 = 15
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 1

    def __init__(self, order_check_retcode=0):
        self.sent_orders = []
        self.checked = []
        self._order_check_retcode = order_check_retcode

    def initialize(self, path=None):
        return True

    def login(self, login, password=None, server=None):
        return True

    def last_error(self):
        return (0, "ok")

    def symbol_info(self, symbol):
        return SimpleNamespace(name=symbol)

    def symbol_select(self, symbol, enable=True):
        return True

    def copy_rates_from_pos(self, symbol, timeframe, start, count):
        return [{"time": 1700000000 + i * 900, "open": 100.0,
                 "high": 100.5, "low": 99.5, "close": 100.0}
                for i in range(count)]

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=103.0, ask=103.1)

    def account_info(self):
        return SimpleNamespace(trade_mode=0, server="Exness-MT5Trial7",
                               demo=True, balance=10000.0)

    def history_deals_get(self, *args, **kwargs):
        return []

    def positions_get(self, symbol=None, group=None, ticket=None):
        return []

    def order_check(self, request):
        self.checked.append(dict(request))
        return SimpleNamespace(retcode=self._order_check_retcode)

    def order_send(self, request):
        self.sent_orders.append(dict(request))
        return SimpleNamespace(retcode=10009, order=777001,
                               comment="Done")

    def shutdown(self):
        return True


class FakeFeed:
    def __init__(self, bars_data, latest, mt5=None):
        self.bars_data = bars_data
        self._latest = latest
        self.mt5 = mt5

    def bars(self, n=60):
        return list(self.bars_data[-n:])

    def latest_price(self, symbol=None):
        return self._latest

    def account_info(self):
        return self.mt5.account_info() if self.mt5 is not None else None

    def close(self):
        return True


@pytest.fixture
def tmp_decisions(monkeypatch, tmp_path):
    log_path = tmp_path / "decisions-log.csv"
    state_path = tmp_path / "equity-state.json"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    return log_path, state_path


@pytest.fixture
def observe_env(monkeypatch):
    monkeypatch.setenv("DX10_OBSERVE", "1")
    monkeypatch.delenv("DX10_ARM_ORDERS", raising=False)
    monkeypatch.delenv("DX10_MT5_BRIDGE", raising=False)


def _log_rows(log_path):
    if not log_path.exists():
        return []
    with open(log_path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _actions(log_path):
    return [r["action"] for r in _log_rows(log_path)]


def _process(cfg, mt5, feed, positions=None, **kwargs):
    guard = DrawdownGuard(10000, DESKS, max_drawdown_pct=10.0,
                          desk_warning_pct=5.0)
    return process_symbol(
        cfg, "forex", "EURUSD", feed=feed, mt5=mt5,
        account=mt5.account_info(), server="Exness-MT5Trial7",
        manager="Yuling Pan", guard=guard,
        positions=positions if positions is not None else [],
        volume=0.01, per_symbol_cap=2500.0, **kwargs)


# ---------------------------------------------------------- arming logic
def test_observe_default_off_on_windows():
    assert observe_enabled({}, env={}) is False
    assert observe_enabled({"android_live": {"arm_orders": True}},
                           env={}) is False


def test_observe_explicit_env():
    assert observe_enabled({}, env={"DX10_OBSERVE": "1"}) is True


def test_observe_bridge_defaults_on_until_armed():
    env = {"DX10_MT5_BRIDGE": "1"}
    assert observe_enabled({}, env=env) is True
    # One key only: still observe.
    assert observe_enabled({"android_live": {"arm_orders": True}},
                           env=env) is True
    env2 = {"DX10_MT5_BRIDGE": "1", "DX10_ARM_ORDERS": "1"}
    assert observe_enabled({}, env=env2) is True
    # Both keys: armed, observe off.
    cfg = {"android_live": {"arm_orders": True}}
    assert orders_armed(cfg, env=env2) is True
    assert observe_enabled(cfg, env=env2) is False
    # Arm env must be exactly "1".
    env3 = {"DX10_MT5_BRIDGE": "1", "DX10_ARM_ORDERS": "yes"}
    assert orders_armed(cfg, env=env3) is False
    assert observe_enabled(cfg, env=env3) is True


def test_arm_incomplete_detection():
    cfg = {"android_live": {"arm_orders": True}}
    assert arm_requested_but_incomplete(cfg, env={}) is True
    assert arm_requested_but_incomplete(
        {}, env={"DX10_ARM_ORDERS": "1"}) is True
    assert arm_requested_but_incomplete(
        cfg, env={"DX10_ARM_ORDERS": "1"}) is False
    assert arm_requested_but_incomplete({}, env={}) is False


# ---------------------------------------------------------- execution gate
def test_place_demo_order_observe_never_sends(tmp_decisions,
                                               observe_env):
    log_path, _ = tmp_decisions
    cfg = load_config()
    mt5 = FakeMT5()
    result = place_demo_order(
        mt5, symbol="EURUSD", action="BUY", volume=0.01, price=103.0,
        sl=101.5, tp=106.0, desk="forex", manager="Yuling Pan",
        cfg=cfg, account_info=mt5.account_info(),
        server="Exness-MT5Trial7")
    assert result["status"] == "OBSERVE"
    assert result["observe"] is True
    assert mt5.sent_orders == []
    assert len(mt5.checked) == 1  # margin gate still ran (read-only)
    assert "OBSERVE-WOULD-PLACE" in _actions(log_path)


def test_place_demo_order_observe_margin_failure_still_blocks(
        tmp_decisions, observe_env):
    cfg = load_config()
    mt5 = FakeMT5(order_check_retcode=10019)
    with pytest.raises(RuntimeError, match="margin"):
        place_demo_order(
            mt5, symbol="EURUSD", action="BUY", volume=0.01,
            price=103.0, sl=101.5, tp=106.0, desk="forex",
            manager="Yuling Pan", cfg=cfg,
            account_info=mt5.account_info(),
            server="Exness-MT5Trial7")
    assert mt5.sent_orders == []


def test_close_position_observe_never_sends(tmp_decisions, observe_env):
    log_path, _ = tmp_decisions
    cfg = load_config()
    mt5 = FakeMT5()
    result = close_position(
        mt5, symbol="EURUSD",
        position={"ticket": 42, "side": "BUY", "volume": 0.02,
                  "profit": -12.5},
        desk="forex", manager="Yuling Pan", cfg=cfg,
        account_info=mt5.account_info(), server="Exness-MT5Trial7")
    assert result["status"] == "OBSERVE-CLOSED"
    assert result["pnl"] == pytest.approx(-12.5)
    assert mt5.sent_orders == []
    assert "OBSERVE-WOULD-CLOSE" in _actions(log_path)


def test_armed_both_keys_sends(tmp_decisions, monkeypatch):
    monkeypatch.setenv("DX10_MT5_BRIDGE", "1")
    monkeypatch.setenv("DX10_ARM_ORDERS", "1")
    monkeypatch.delenv("DX10_OBSERVE", raising=False)
    cfg = load_config()
    cfg["android_live"] = {"arm_orders": True}
    mt5 = FakeMT5()
    result = place_demo_order(
        mt5, symbol="EURUSD", action="BUY", volume=0.01, price=103.0,
        sl=101.5, tp=106.0, desk="forex", manager="Yuling Pan",
        cfg=cfg, account_info=mt5.account_info(),
        server="Exness-MT5Trial7")
    assert result["status"] == "SENT"
    assert len(mt5.sent_orders) == 1


# ---------------------------------------------------------- live cycle
def test_process_symbol_observe_recommend(tmp_decisions, observe_env,
                                          tmp_path):
    log_path, _ = tmp_decisions
    cfg = load_config()
    mt5 = FakeMT5()
    feed = FakeFeed(trend_bars(), latest=103.0, mt5=mt5)
    positions = []
    from diamondx10.pending import PendingOrderStore
    store = PendingOrderStore(path=tmp_path / "pending-orders.json")
    result = _process(cfg, mt5, feed, positions=positions,
                      recommend_only=True, pending_store=store)
    assert result["status"] == "OBSERVE-RECOMMENDED"
    assert result["action"] == "BUY"
    assert result["would_be"]["volume"] == pytest.approx(0.01)
    assert result["would_be"]["sl"] == pytest.approx(101.5)
    assert "pending_id" not in result
    assert store._load() == {}  # no tappable pending order created
    assert mt5.sent_orders == []
    assert positions == []
    assert "OBSERVE-WOULD-RECOMMEND" in _actions(log_path)


def test_process_symbol_observe_direct(tmp_decisions, observe_env):
    log_path, _ = tmp_decisions
    cfg = load_config()
    mt5 = FakeMT5()
    feed = FakeFeed(trend_bars(), latest=103.0, mt5=mt5)
    positions = []
    result = _process(cfg, mt5, feed, positions=positions)
    assert result["status"] == "OBSERVE-WOULD-TRADE"
    assert mt5.sent_orders == []
    assert positions == []  # no phantom position appended
    assert "OBSERVE-WOULD-PLACE" in _actions(log_path)


def test_cycle_observe_no_telegram_no_orders(tmp_decisions,
                                              observe_env, tmp_path,
                                              monkeypatch):
    log_path, _ = tmp_decisions
    cfg = load_config()
    cfg.setdefault("telegram", {})["enabled"] = True
    mt5 = FakeMT5()
    sends = []

    def fake_telegram(text, reply_markup=None):
        sends.append((text, reply_markup))
        return True

    def feed_factory(symbol):
        return FakeFeed(trend_bars(), latest=103.0, mt5=mt5)

    from diamondx10 import ta_sync
    monkeypatch.setattr(ta_sync, "local_mirror_dir",
                        lambda: tmp_path / "ta-sync")
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)
    summary = run_live_cycle(
        cfg, "forex", symbols=["EURUSD"], mt5_module=mt5,
        telegram=fake_telegram, feed_factory=feed_factory,
        volume=0.01, recommend_only=True)
    assert summary["observe"] is True
    assert summary["n_observe"] == 1
    assert summary["n_recommended"] == 0
    assert mt5.sent_orders == []
    # No tappable recommendation: zero sends carry a keyboard, and
    # the only allowed sends are none at all with telegram enabled
    # but observe suppressing alerts (raw TA post is XAUUSD-only).
    assert all(markup is None for _t, markup in sends)
    assert sends == []
    actions = _actions(log_path)
    assert "OBSERVE-WOULD-RECOMMEND" in actions
    assert "OBSERVE-ALERT-SUPPRESSED" in actions
    # TA record still written (live engine is the TA writer).
    assert (tmp_path / "ta-sync" / "forex-latest.json").exists()


def test_cycle_observe_kill_switch_still_blocks(tmp_decisions,
                                                 observe_env,
                                                 monkeypatch,
                                                 tmp_path):
    from diamondx10 import killswitch
    ks_path = tmp_path / "kill-switch.json"
    monkeypatch.setattr(killswitch, "KILL_SWITCH_FILE", ks_path)
    killswitch.engage("observe test", by="test")
    cfg = load_config()
    mt5 = FakeMT5()
    feed = FakeFeed(trend_bars(), latest=103.0, mt5=mt5)
    result = _process(cfg, mt5, feed, recommend_only=True)
    assert result["status"] == "BLOCKED-KILL-SWITCH"
    assert mt5.sent_orders == []


# ---------------------------------------------------------- listener
def test_listener_refuses_in_observe(observe_env):
    cfg = load_config()
    calls = []

    class FakeTelegram:
        def get_updates(self, offset=None, timeout=30, cfg=None):
            calls.append("get_updates")
            return []

        def answer_callback_query(self, *a, **k):
            calls.append("answer")
            return True

        def edit_message_text(self, *a, **k):
            calls.append("edit")
            return True

    rc = run_listener(cfg, telegram=FakeTelegram(),
                      mt5_module=FakeMT5(), once=True)
    assert rc == 1
    assert calls == []
