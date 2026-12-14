"""Phase D execution contract over the bridge (fake bridge only).

order_check pass/fail mapping, order_send retcode mapping
(done / partial / requote / invalid stops / market closed /
autotrading disabled), close_position partial-fill retry,
SL/TP attach verification, deviation revalidation at tap time
through the adapter, and the rule-76 test-mode path end to end
in armed mode (two keys in test config/env only):
recommendation -> tap -> order_send with SL/TP -> book entry ->
adoption on restart -> close-early -> close. Zero real orders:
every MT5 here is the scripted fake behind the real rpyc
whitelist bridge.
"""
import socket
import sys
import threading
import time as time_mod
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "phone-ta"))

import bridge_server  # noqa: E402
from diamondx10 import adoption as adoption_mod  # noqa: E402
from diamondx10 import decisions, killswitch  # noqa: E402
from diamondx10.config import load_config  # noqa: E402
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter  # noqa: E402
from diamondx10.execution import (  # noqa: E402
    check_margin, close_position, place_demo_order)
from diamondx10.listener import close_pending_position, place_pending_order  # noqa: E402
from diamondx10.live import send_test_recommendation  # noqa: E402
from diamondx10.pending import PendingOrderStore  # noqa: E402
from diamondx10.portfolio_review import PendingCloseStore  # noqa: E402

SECRET = "phase-d-exec-secret"


class ScriptedMT5:
    """Fake MT5 with scripted retcodes + real position state."""

    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_D1 = 16408
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_DONE_PARTIAL = 10010
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 2

    def __init__(self):
        self.positions = {}
        self.deals = []
        self.sent = []
        self.checked = []
        self.send_script = []      # retcodes for upcoming sends
        self.check_retcode = 0
        self.partial_fill_volume = None  # for DONE_PARTIAL opens
        self.close_partial_remaining = None  # volume left after partial close
        self.price = 3800.0
        self._next_ticket = 2000
        self._err = (0, "ok")

    def initialize(self, *a, **k):
        return True

    def login(self, *a, **k):
        return True

    def shutdown(self):
        return True

    def last_error(self):
        return self._err

    def account_info(self):
        return SimpleNamespace(login=987654321, server="FTMO-Server",
                               balance=10000.0, equity=10000.0,
                               trade_mode=0, currency="USD")

    def terminal_info(self):
        return SimpleNamespace(trade_allowed=True, connected=True)

    def symbol_info(self, name):
        if name != "XAUUSD":
            return None
        return SimpleNamespace(name=name, digits=2, point=0.01,
                               trade_contract_size=100.0,
                               volume_min=0.01, volume_max=100.0,
                               volume_step=0.01)

    def symbol_select(self, name, enable):
        return True

    def symbol_info_tick(self, name):
        return SimpleNamespace(bid=self.price, ask=self.price + 0.3,
                               last=self.price, volume=1.0,
                               time=int(time_mod.time()) + 7200)

    def copy_rates_from_pos(self, symbol, tf, start_pos, count):
        base = int(time_mod.time()) - int(count) * 900
        out = []
        price = self.price - 5.0
        for i in range(int(count)):
            price += 0.05
            out.append(SimpleNamespace(
                time=base + i * 900 + 7200, open=price,
                high=price + 0.4, low=price - 0.4, close=price + 0.02,
                tick_volume=10.0, spread=2, real_volume=0.0))
        return out

    def copy_rates_range(self, symbol, tf, dfrom, dto):
        return self.copy_rates_from_pos(symbol, tf, 0, 10)

    def positions_get(self, *args, **kwargs):
        ticket = kwargs.get("ticket")
        out = []
        for t, pos in self.positions.items():
            if ticket is not None and int(ticket) != t:
                continue
            out.append(SimpleNamespace(
                ticket=t, symbol="XAUUSD", type=pos["type"],
                volume=pos["volume"], price_open=pos["price_open"],
                price_current=self.price, sl=pos["sl"], tp=pos["tp"],
                profit=pos["profit"], time=pos["time"],
                magic=20261126, comment=""))
        return tuple(out)

    def history_deals_get(self, *args, **kwargs):
        position = kwargs.get("position")
        return tuple(SimpleNamespace(**d) for d in self.deals
                     if position is None
                     or d["position_id"] == int(position))

    def order_check(self, request):
        self.checked.append(dict(request))
        return SimpleNamespace(retcode=self.check_retcode,
                               comment="check")

    def order_send(self, request):
        self.sent.append(dict(request))
        retcode = self.send_script.pop(0) if self.send_script \
            else 10009
        if request.get("position"):
            ticket = int(request["position"])
            if retcode == 10010 and ticket in self.positions:
                remaining = self.close_partial_remaining
                if remaining:
                    self.positions[ticket]["volume"] = remaining
                else:
                    self._apply_close(ticket, request)
                return SimpleNamespace(
                    retcode=10010, order=ticket, deal=ticket * 10 + 1,
                    price=float(request["price"]),
                    volume=float(request["volume"]), comment="partial")
            if retcode == 10009 and ticket in self.positions:
                self._apply_close(ticket, request)
            return SimpleNamespace(
                retcode=retcode, order=ticket, deal=ticket * 10 + 1,
                price=float(request["price"]),
                volume=float(request["volume"]), comment=f"rc{retcode}")
        ticket = self._next_ticket
        self._next_ticket += 1
        if retcode in (10009, 10010):
            volume = float(request["volume"])
            if retcode == 10010 and self.partial_fill_volume:
                volume = self.partial_fill_volume
            self.positions[ticket] = {
                "type": int(request["type"]), "volume": volume,
                "price_open": float(request["price"]),
                "sl": float(request.get("sl") or 0.0),
                "tp": float(request.get("tp") or 0.0),
                "profit": 0.0, "time": int(time_mod.time()) + 7200}
        return SimpleNamespace(
            retcode=retcode, order=ticket, deal=ticket * 10,
            price=float(request["price"]),
            volume=float(request["volume"]), comment=f"rc{retcode}")

    def _apply_close(self, ticket, request):
        pos = self.positions.pop(ticket)
        direction = 1 if pos["type"] == 0 else -1
        profit = direction * (float(request["price"])
                              - pos["price_open"]) * pos["volume"] * 100
        self.deals.append({
            "ticket": ticket * 10 + 1, "order": ticket,
            "position_id": ticket, "symbol": "XAUUSD",
            "type": 1 - pos["type"], "entry": 1,
            "volume": pos["volume"], "price": float(request["price"]),
            "profit": profit, "swap": 0.0, "commission": 0.0,
            "time": int(time_mod.time()) + 7200, "magic": 20261126})


@pytest.fixture()
def bridge():
    fake = ScriptedMT5()
    server = bridge_server.make_server(mt5_module=fake, secret=SECRET,
                                       port=0)
    thread = threading.Thread(target=server.start, daemon=True)
    thread.start()
    deadline = time_mod.time() + 5
    while time_mod.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", server.port),
                                          timeout=0.2):
                break
        except OSError:
            time_mod.sleep(0.05)
    yield fake, server.port
    server.close()


@pytest.fixture()
def adapter(bridge):
    _fake, port = bridge
    ad = MT5BridgeAdapter(port=port, secret=SECRET)
    ad.initialize()
    yield ad
    ad.shutdown()


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(decisions, "LOG", tmp_path / "log.csv")
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")
    monkeypatch.setattr(killswitch, "KILL_SWITCH_FILE",
                        tmp_path / "kill-switch.json")
    monkeypatch.setattr(adoption_mod, "ADOPTION_STATE",
                        tmp_path / "adoption-state.json")
    return tmp_path


def _cfg(armed=False):
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    cfg.setdefault("android_live", {})["arm_orders"] = armed
    return cfg


def _place(adapter, cfg, **kw):
    return place_demo_order(
        adapter, symbol="XAUUSD", action="BUY", volume=0.02,
        price=3800.0, sl=3790.0, tp=3825.0, desk="xauusd",
        manager="Yumi", cfg=cfg,
        account_info=adapter.account_info(), server="FTMO-Server",
        **kw)


# ------------------------------------------------------- order_check
def test_order_check_pass_fail_mapping(adapter, bridge, isolated):
    fake, _port = bridge
    fake.check_retcode = 0
    ok, _msg = check_margin(adapter, "XAUUSD", 0.02, 3800.0,
                            adapter.account_info())
    assert ok is True
    fake.check_retcode = 10019  # NO_MONEY
    ok, msg = check_margin(adapter, "XAUUSD", 0.02, 3800.0,
                           adapter.account_info())
    assert ok is False
    assert "10019" in msg
    # place_demo_order refuses before order_send on margin fail.
    sent_before = len(fake.sent)
    with pytest.raises(RuntimeError, match="margin"):
        _place(adapter, _cfg())
    assert len(fake.sent) == sent_before


# ------------------------------------------------------- order_send
def test_order_send_done_attaches_sl_tp(adapter, bridge, isolated):
    fake, _port = bridge
    result = _place(adapter, _cfg())
    assert result["status"] == "SENT"
    assert result["partial"] is False
    assert result["filled_volume"] == 0.02
    assert result["fill_price"] == 3800.0
    request = fake.sent[-1]
    assert request["sl"] == 3790.0 and request["tp"] == 3825.0
    assert request["magic"] == 20261126
    # SL/TP attach verified on the broker position readback.
    pos = adapter.positions_get(ticket=result["order"])[0]
    assert pos.sl == 3790.0 and pos.tp == 3825.0
    assert pos.volume == 0.02


@pytest.mark.parametrize("retcode,label", [
    (10004, "REQUOTE"), (10016, "INVALID_STOPS"),
    (10018, "MARKET_CLOSED"), (10027, "AUTOTRADING_DISABLED"),
    (10006, "REJECT"),
])
def test_order_send_retcode_mapping(adapter, bridge, isolated,
                                    retcode, label):
    fake, _port = bridge
    fake.send_script = [retcode]
    with pytest.raises(RuntimeError) as excinfo:
        _place(adapter, _cfg())
    assert label in str(excinfo.value)
    assert str(retcode) in str(excinfo.value)
    # Exactly one send attempt: requote etc. never auto-retried.
    assert len(fake.sent) == 1
    assert fake.positions == {}


def test_order_send_partial_fill_readback(adapter, bridge, isolated):
    fake, _port = bridge
    fake.send_script = [10010]
    fake.partial_fill_volume = 0.01
    result = _place(adapter, _cfg())
    assert result["status"] == "SENT"
    assert result["partial"] is True
    assert result["filled_volume"] == 0.01
    assert fake.positions[result["order"]]["volume"] == 0.01


def test_order_send_partial_unconfirmed_raises(adapter, bridge,
                                               isolated):
    fake, _port = bridge
    fake.send_script = [10010]
    fake.partial_fill_volume = None  # position exists at full volume
    # Remove the position the fake created: simulate readback miss
    # by scripting a partial with no position (fake creates one;
    # clear it via a wrapper send that drops it).
    orig_send = fake.order_send

    def send_and_drop(request):
        result = orig_send(request)
        fake.positions.clear()
        return result

    fake.order_send = send_and_drop
    with pytest.raises(RuntimeError, match="partially filled"):
        _place(adapter, _cfg())


# ------------------------------------------------------ close paths
def _open_position(adapter, cfg):
    result = _place(adapter, cfg)
    return result["order"]


def test_close_position_done(adapter, bridge, isolated):
    fake, _port = bridge
    cfg = _cfg()
    ticket = _open_position(adapter, cfg)
    pos = {"ticket": ticket, "side": "BUY", "volume": 0.02,
           "profit": 0.0}
    result = close_position(
        adapter, symbol="XAUUSD", position=pos, desk="xauusd",
        manager="Yumi", cfg=cfg,
        account_info=adapter.account_info(), server="FTMO-Server")
    assert result["status"] == "CLOSED"
    assert result["attempts"] == 1
    assert ticket not in fake.positions


def test_close_position_partial_retries_remainder(adapter, bridge,
                                                  isolated):
    fake, _port = bridge
    cfg = _cfg()
    ticket = _open_position(adapter, cfg)
    fake.send_script = [10010, 10009]
    fake.close_partial_remaining = 0.01
    pos = {"ticket": ticket, "side": "BUY", "volume": 0.02,
           "profit": 0.0}
    result = close_position(
        adapter, symbol="XAUUSD", position=pos, desk="xauusd",
        manager="Yumi", cfg=cfg,
        account_info=adapter.account_info(), server="FTMO-Server")
    assert result["status"] == "CLOSED"
    assert result["attempts"] == 2
    assert result["partial"] is True
    assert ticket not in fake.positions
    # Second send carried only the remaining volume.
    assert fake.sent[-1]["volume"] == 0.01


def test_close_position_partial_stuck_raises(adapter, bridge,
                                             isolated):
    fake, _port = bridge
    cfg = _cfg()
    ticket = _open_position(adapter, cfg)
    fake.send_script = [10010, 10010, 10010]
    fake.close_partial_remaining = 0.01
    pos = {"ticket": ticket, "side": "BUY", "volume": 0.02,
           "profit": 0.0}
    with pytest.raises(RuntimeError, match="still open"):
        close_position(
            adapter, symbol="XAUUSD", position=pos, desk="xauusd",
            manager="Yumi", cfg=cfg,
            account_info=adapter.account_info(), server="FTMO-Server")
    assert ticket in fake.positions  # never book-closed on failure


def test_close_position_retcode_mapping(adapter, bridge, isolated):
    fake, _port = bridge
    cfg = _cfg()
    ticket = _open_position(adapter, cfg)
    fake.send_script = [10018]
    pos = {"ticket": ticket, "side": "BUY", "volume": 0.02,
           "profit": 0.0}
    with pytest.raises(RuntimeError, match="MARKET_CLOSED"):
        close_position(
            adapter, symbol="XAUUSD", position=pos, desk="xauusd",
            manager="Yumi", cfg=cfg,
            account_info=adapter.account_info(), server="FTMO-Server")
    assert ticket in fake.positions


# ------------------------------------------- listener tap revalidation
def _pending_store(tmp_path):
    return PendingOrderStore(path=tmp_path / "pending.json")


def _create_pending(store, entry=3800.0):
    return store.create({
        "desk": "xauusd", "manager": "Yumi", "symbol": "XAUUSD",
        "action": "BUY", "entry": entry, "sl": 3790.0, "tp": 3825.0,
        "volume": 0.02, "risk_usd": 20.0,
        "signal_bar_time": 1767225600, "atr": 3.33}, ttl_min=15)


def test_listener_deviation_revalidation(adapter, bridge, isolated):
    fake, _port = bridge
    cfg = _cfg()
    store = _pending_store(isolated)
    order_id = _create_pending(store)
    # Price moved 2% from the recommendation: refused, no send.
    outcome = place_pending_order(
        cfg, adapter, store, order_id,
        price_fn=lambda symbol: 3800.0 * 1.02)
    assert outcome["ok"] is False
    assert outcome["kind"] == "refused"
    assert fake.sent == []
    # Within 1%: placed, book entry written with fill facts.
    outcome = place_pending_order(
        cfg, adapter, store, order_id,
        price_fn=lambda symbol: 3800.0 * 1.005)
    assert outcome["ok"] is True
    assert outcome["kind"] == "placed"
    state = decisions.load_equity_state()
    book = state["positions"]
    assert len(book) == 1
    assert book[0]["ticket"] == outcome["ticket"]
    assert book[0]["entry_bar_time"] == 1767225600
    assert book[0]["volume"] == 0.02
    assert book[0]["sl"] == 3790.0 and book[0]["tp"] == 3825.0
    assert book[0]["opened_epoch"]


def test_listener_observe_refuses_without_marking(adapter, bridge,
                                                  isolated, monkeypatch):
    fake, _port = bridge
    cfg = _cfg()
    monkeypatch.setenv("DX10_OBSERVE", "1")
    store = _pending_store(isolated)
    order_id = _create_pending(store)
    outcome = place_pending_order(
        cfg, adapter, store, order_id,
        price_fn=lambda symbol: 3800.0)
    assert outcome["ok"] is False
    assert outcome["kind"] == "refused"
    assert fake.sent == []
    # Still pending (not marked placed): a second tap resolves it.
    order, _reason = store.resolve(order_id)
    assert order is not None


def test_listener_failed_send_keeps_pending(adapter, bridge, isolated):
    fake, _port = bridge
    cfg = _cfg()
    fake.send_script = [10004]  # requote
    store = _pending_store(isolated)
    order_id = _create_pending(store)
    outcome = place_pending_order(
        cfg, adapter, store, order_id,
        price_fn=lambda symbol: 3800.0)
    assert outcome["ok"] is False
    assert outcome["kind"] == "failed"
    assert "REQUOTE" in outcome["error"]
    order, _reason = store.resolve(order_id)
    assert order is not None  # kept for retry within TTL
    state = decisions.load_equity_state()
    assert not (state or {}).get("positions")


# --------------------------------------- armed test-mode E2E (rule 76)
class _FeedStub:
    """Minimal feed for send_test_recommendation over the adapter."""

    def __init__(self, adapter):
        self.mt5 = adapter
        self.timeframe = "M15"

    def bars(self, n=60):
        from diamondx10.data.mt5_feed import _rate_to_bar
        rates = self.mt5.copy_rates_from_pos("XAUUSD", 15, 0, n)
        return [_rate_to_bar(r) for r in rates]

    def latest_price(self, symbol=None):
        return float(self.mt5.symbol_info_tick("XAUUSD").bid)

    def account_info(self):
        return self.mt5.account_info()

    def broker_symbol(self, symbol):
        return symbol

    def close(self):
        return True


def test_armed_test_mode_end_to_end(adapter, bridge, isolated,
                                    monkeypatch):
    """Rule-76 test-mode path, armed (two keys, test only):
    recommendation -> tap -> fill 0.01 lot with SL/TP -> book ->
    restart adoption -> close-early -> close."""
    fake, _port = bridge
    cfg = _cfg(armed=True)
    monkeypatch.setenv("DX10_ARM_ORDERS", "1")
    monkeypatch.setenv("DX10_MT5_BRIDGE", "1")
    store = _pending_store(isolated)
    feed = _FeedStub(adapter)

    # telegram.enabled=false in the example config: no alert is
    # sent; the pending record is the recommendation under test.
    result = send_test_recommendation(
        cfg, feed_factory=lambda symbol: feed,
        mt5_module=adapter, pending_store=store, telegram=None)
    assert result is not None
    assert result["status"] == "RECOMMENDED"
    assert result["volume"] == 0.01  # rule 76 fixed test volume
    order_id = result["pending_id"]

    # Tap: listener revalidates + places through the adapter.
    outcome = place_pending_order(cfg, adapter, store, order_id)
    assert outcome["ok"] is True, outcome
    ticket = outcome["ticket"]
    assert ticket in fake.positions
    assert fake.positions[ticket]["volume"] == 0.01
    request = fake.sent[-1]
    assert request["sl"] == result["sl"]
    assert request["tp"] == result["tp"]

    # Book entry exists (Phase D fill recording).
    state = decisions.load_equity_state()
    assert len(state["positions"]) == 1
    assert state["positions"][0]["ticket"] == ticket

    # Restart: wipe the book, adoption rebuilds it from MT5.
    decisions.save_equity_state({"guard": state.get("guard"),
                                 "positions": []})
    positions = []
    from diamondx10.risk import DrawdownGuard
    guard = DrawdownGuard(10000.0, {"xauusd": 10000.0})
    report = adoption_mod.adopt_symbol_positions(
        cfg, "xauusd", "XAUUSD", mt5=adapter,
        broker_symbol="XAUUSD", guard=guard, positions=positions)
    assert report["adopted"] == [ticket]
    assert positions[0]["ticket"] == ticket
    assert positions[0]["volume"] == 0.01
    assert positions[0]["opened_epoch"]

    # Close-early flow: pending close -> tap -> broker close.
    close_store = PendingCloseStore(path=isolated / "closes.json")
    close_id = close_store.create({
        "desk": "xauusd", "manager": "Yumi", "symbol": "XAUUSD",
        "ticket": ticket, "side": "BUY", "volume": 0.01,
        "reasons": ["test close"]}, ttl_min=15)
    outcome = close_pending_position(cfg, adapter, close_store,
                                     close_id)
    assert outcome["ok"] is True, outcome
    assert ticket not in fake.positions
