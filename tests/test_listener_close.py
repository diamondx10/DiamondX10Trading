"""Test listener cho khuyen nghi DONG SOM vi the (muc 99).

Nut [Close now] (cls:<id>) / [Keep holding] (keep:<id>) cua review
danh muc Yuling: dung Telegram gia + MT5 gia + PendingCloseStore
that tren file tam. Khong goi mang that, khong dong vao decisions/
that (LOG + state review deu tro vao tmp_path).
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, killswitch, portfolio_review
from diamondx10.listener import close_pending_position, run_listener
from diamondx10.pending import PendingOrderStore
from diamondx10.portfolio_review import PendingCloseStore

CHAT_ID = "1234567890"
ORIG_TEXT = ("💎 DiamondX10 — PORTFOLIO REVIEW — Yuling\n"
             "Position: #555001 BUY XAUUSD 0.45 lot @ 4000")


def _cfg():
    return {"language": "en",
            "telegram": {"enabled": True, "chat_id": CHAT_ID},
            "mt5": {"demo_only": True}}


def _close_record(**overrides):
    record = {"desk": "xauusd", "manager": "Yuling Pan",
              "symbol": "XAUUSD", "ticket": 555001, "side": "BUY",
              "entry": 4000.0, "sl": 3990.0, "tp": 4020.0,
              "volume": 0.45,
              "reasons": ["TA signal flipped to SELL against this "
                          "BUY position"]}
    record.update(overrides)
    return record


def _raw_position(ticket=555001, ptype=0, symbol="XAUUSD"):
    return SimpleNamespace(
        ticket=ticket, symbol=symbol, type=ptype, volume=0.45,
        price_open=4000.0, price_current=3995.0, sl=3990.0,
        tp=4020.0, profit=-100.0, time=1765000000)


class FakeTelegram:
    """Telegram gia: get_updates tra cac batch dinh san, ghi lai goi."""

    def __init__(self, batches):
        self._batches = list(batches)
        self.answers = []
        self.edits = []

    def get_updates(self, offset=None, timeout=30, cfg=None):
        if not self._batches:
            return []
        return self._batches.pop(0)

    def answer_callback_query(self, callback_query_id, text=None, cfg=None):
        self.answers.append((callback_query_id, text))
        return True

    def edit_message_text(self, chat_id, message_id, text,
                          reply_markup=None, cfg=None):
        self.edits.append((chat_id, message_id, text, reply_markup))
        return True

    def edit_message_reply_markup(self, chat_id, message_id,
                                  reply_markup=None, cfg=None):
        return True


class FakeMT5:
    """MT5 gia cho luong dong vi the: tai khoan demo FTMO-Demo."""

    TRADE_RETCODE_DONE = 10009
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1

    def __init__(self, positions=None, bid=3995.0, trade_mode=0,
                 order_send_retcode=10009, deals_pnl=-30.5):
        self._positions = list(positions or [])
        self._bid = bid
        self._trade_mode = trade_mode
        self._retcode = order_send_retcode
        self._deals_pnl = deals_pnl
        self.sent_orders = []

    def account_info(self):
        return SimpleNamespace(trade_mode=self._trade_mode,
                               server="FTMO-Demo",
                               demo=self._trade_mode == 0)

    def terminal_info(self):
        return SimpleNamespace(trade_allowed=True)

    def positions_get(self, symbol=None, ticket=None):
        out = list(self._positions)
        if ticket is not None:
            out = [p for p in out if p.ticket == ticket]
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=self._bid, ask=self._bid + 0.3)

    def order_send(self, request):
        self.sent_orders.append(request)
        comment = "Done" if self._retcode == 10009 else "Market closed"
        return SimpleNamespace(retcode=self._retcode, order=888001,
                               comment=comment)

    def history_deals_get(self, position=None):
        return [SimpleNamespace(profit=self._deals_pnl, swap=0.0,
                                commission=0.0)]

    def last_error(self):
        return (0, "ok")


def _callback(update_id, cb_id, chat_id, data, message_id=11,
              text=ORIG_TEXT):
    return {"update_id": update_id,
            "callback_query": {"id": cb_id, "data": data,
                               "message": {"message_id": message_id,
                                           "chat": {"id": chat_id},
                                           "text": text}}}


@pytest.fixture
def tmp_env(monkeypatch, tmp_path):
    """LOG tam + state review tam + kill switch TAT."""
    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(portfolio_review, "DEFAULT_STATE_PATH",
                        tmp_path / "portfolio-review-state.json")
    monkeypatch.setattr(killswitch, "is_engaged",
                        lambda path=None: False)
    return log_path, tmp_path


def _stores(tmp_path):
    closes = PendingCloseStore(path=tmp_path / "pending-closes.json")
    orders = PendingOrderStore(path=tmp_path / "pending-orders.json")
    return closes, orders


def _run(tg, closes, orders, mt5, tmp_path):
    return run_listener(_cfg(), telegram=tg, mt5_module=mt5,
                        pending_store=orders, once=True,
                        kill_switch_path=tmp_path / "kill-switch.json",
                        close_store=closes)


def _log_text(log_path):
    return log_path.read_text(encoding="utf-8") if log_path.exists() else ""


def test_close_success_via_callback(tmp_env):
    log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()])
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert len(mt5.sent_orders) == 1
    req = mt5.sent_orders[0]
    assert req["symbol"] == "XAUUSD"
    assert req["type"] == 1  # dong LONG bang deal SELL
    assert req["position"] == 555001
    assert req["volume"] == 0.45
    assert req["price"] == 3995.0  # bid
    stored = closes.get(close_id)
    assert stored["status"] == "closed"
    assert stored["close_price"] == 3995.0
    assert stored["pnl"] == -30.5
    assert tg.answers == [("cb-1", "Position closed")]
    assert len(tg.edits) == 1
    _chat, _mid, text, markup = tg.edits[0]
    assert "POSITION CLOSED" in text and "555001" in text
    assert "-30.50" in text
    assert markup == {"inline_keyboard": []}
    assert "PORTFOLIO-CLOSED-VIA-TELEGRAM" in _log_text(log_path)


def test_close_short_uses_ask_and_buy_deal(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record(side="SELL"))
    mt5 = FakeMT5(positions=[_raw_position(ptype=1)])
    result = close_pending_position(_cfg(), mt5, closes, close_id,
                                    kill_switch_path=None)
    assert result["kind"] == "closed"
    req = mt5.sent_orders[0]
    assert req["type"] == 0  # dong SHORT bang deal BUY
    assert req["price"] == pytest.approx(3995.3)  # ask


def test_close_position_gone(tmp_env):
    log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[])  # vi the da dong tu truoc
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert mt5.sent_orders == []
    assert closes.get(close_id)["status"] == "gone"
    assert tg.answers == [("cb-1", "Position no longer open")]
    assert "nothing to close" in tg.edits[0][2]
    assert "PORTFOLIO-CLOSE" in _log_text(log_path)


def test_close_kill_switch_on(tmp_env, monkeypatch):
    _log_path, tmp_path = tmp_env
    monkeypatch.setattr(killswitch, "is_engaged",
                        lambda path=None: True)
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()])
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert mt5.sent_orders == []
    assert closes.get(close_id)["status"] == "refused"
    assert tg.answers == [("cb-1", "Kill switch is ON")]


def test_close_expired(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record(), ttl_min=-1)
    mt5 = FakeMT5(positions=[_raw_position()])
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert mt5.sent_orders == []
    assert closes.get(close_id)["status"] == "expired"
    assert tg.answers == [("cb-1", "Close request expired")]


def test_close_single_use(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()])
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    tg2 = FakeTelegram([[_callback(2, "cb-2", 1234567890,
                                   f"cls:{close_id}")]])
    assert _run(tg2, closes, orders, mt5, tmp_path) == 0
    assert len(mt5.sent_orders) == 1  # khong dong lan 2
    assert tg2.answers == [("cb-2", "Close request already processed")]


def test_close_side_mismatch_refused(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record(side="BUY"))
    mt5 = FakeMT5(positions=[_raw_position(ptype=1)])  # da thanh SHORT
    result = close_pending_position(_cfg(), mt5, closes, close_id,
                                    kill_switch_path=None)
    assert result["kind"] == "refused"
    assert result["reason"] == "Position side changed"
    assert mt5.sent_orders == []
    assert closes.get(close_id)["status"] == "refused"


def test_close_mt5_rejects_with_retcode(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()], order_send_retcode=10018)
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert closes.get(close_id)["status"] == "failed"
    assert "Could not close position" in tg.edits[0][2]
    assert "10018" in tg.edits[0][2]


def test_close_not_demo_account_refused(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()], trade_mode=1)  # real
    result = close_pending_position(_cfg(), mt5, closes, close_id,
                                    kill_switch_path=None)
    assert result["kind"] == "refused"
    assert result["reason"] == "Not a demo account"
    assert mt5.sent_orders == []
    assert closes.get(close_id)["status"] == "refused"


def test_keep_consumes_and_records_declined_reasons(tmp_env):
    log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()])
    tg = FakeTelegram([[_callback(1, "cb-1", 1234567890,
                                  f"keep:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert mt5.sent_orders == []
    assert closes.get(close_id)["status"] == "kept"
    assert tg.answers == [("cb-1", "Kept — position left open by "
                                   "your choice")]
    assert "Kept — position left open by your choice" in tg.edits[0][2]
    state = portfolio_review.load_review_state()
    assert state["555001"]["declined_reasons"] == [
        "TA signal flipped to SELL against this BUY position"]
    assert "PORTFOLIO-KEEP" in _log_text(log_path)


def test_close_wrong_chat_no_permission(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, orders = _stores(tmp_path)
    close_id = closes.create(_close_record())
    mt5 = FakeMT5(positions=[_raw_position()])
    tg = FakeTelegram([[_callback(1, "cb-1", 111111,
                                  f"cls:{close_id}")]])
    assert _run(tg, closes, orders, mt5, tmp_path) == 0
    assert mt5.sent_orders == []
    assert tg.answers == [("cb-1", "No permission")]
    assert closes.get(close_id)["status"] == "pending"  # chua tieu thu


def test_close_core_not_found(tmp_env):
    _log_path, tmp_path = tmp_env
    closes, _orders = _stores(tmp_path)
    mt5 = FakeMT5(positions=[_raw_position()])
    result = close_pending_position(_cfg(), mt5, closes, "deadbeef",
                                    kill_switch_path=None)
    assert result["kind"] == "not_found"
    assert result["reason"] == "Close request not found"
    assert mt5.sent_orders == []
