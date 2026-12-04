"""Regression tests — rule 85: every Telegram message is English.

Even when the web-UI language is Vietnamese (cfg language "vi"), every
text rendered for Telegram (signal alerts, blocked alerts, post
summaries, listener answers/edits, inline buttons) must be fully
English. The Vietnamese phrases in the blocklist below are ASCII
(no diacritics), so a diacritics-only check would miss them — the
blocklist is required.
"""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, killswitch
from diamondx10 import posts as posts_mod
from diamondx10.config import load_config
from diamondx10.listener import run_listener
from diamondx10.live import _maybe_send_alert
from diamondx10.posts import PostStore, publish_synthesis_post
from diamondx10.synthesis import synthesize

# ASCII Vietnamese phrases that must never appear in a Telegram text.
VI_BLOCKLIST = (
    "tin cay", "mau thuan", "chan khong", "khong vao lenh",
    "dong thuan", "nguoc chieu", "trung lap", "chua co",
    "khong mo lenh", "khong du ky quy", "thi truong dong",
    "nhan dinh", "xac suat", "PTKT", "PTCB",
)


def _assert_english(text):
    assert isinstance(text, str) and text
    for phrase in VI_BLOCKLIST:
        assert phrase not in text, (
            f"Vietnamese leaked into Telegram text: {phrase!r} in {text!r}")


def _cfg_vi():
    cfg = load_config()
    cfg["language"] = "vi"
    cfg["telegram"] = {"enabled": True, "chat_id": "1234567890"}
    return cfg


@pytest.fixture
def tmp_decisions(monkeypatch, tmp_path):
    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    ks_path = tmp_path / "kill-switch.json"
    return log_path, ks_path


@pytest.fixture
def kill_off(monkeypatch):
    monkeypatch.setattr(killswitch, "is_engaged",
                        lambda path=None: False)


# --- (a) synthesize(): exact English rationale for Phu's case ---------

def test_synthesize_opposed_high_confidence_exact_english_rationale():
    # Phu's real message (2026-12-04 16:31 +08): TA SELL vs FA buy 0.615.
    out = synthesize("SELL", "buy", 0.615, load_config(), verdict_age_hours=1)
    # Internal recommendation codes stay Vietnamese ("MUA"/"BAN"/"CHO"/
    # "KHONG MUA") — they are not displayed text.
    assert out["recommendation"] == "KHONG MUA"
    assert out["blocked"] is True
    assert out["size"] == 0.0
    assert out["rationale"] == (
        "TA: SELL; FA: buy (confidence 0.615) — "
        "FA strongly conflicts with TA, blocked from entering.")
    _assert_english(out["rationale"])


# --- (b) rendered alerts with cfg language "vi" ------------------------

def test_blocked_fa_conflict_alert_english_under_vi_config():
    cfg = _cfg_vi()
    rationale = synthesize(
        "SELL", "buy", 0.615, cfg, verdict_age_hours=1)["rationale"]
    sent = []

    def capture(text, reply_markup=None):
        sent.append((text, reply_markup))
        return True

    result = {"symbol": "XAUUSD", "action": "SELL",
              "status": "BLOCKED-FA-CONFLICT",
              "reason": rationale, "volume": 0.06, "price": 3643.17,
              "sl": 3672.39, "tp": 3599.33, "manager": "Yumi",
              "time": "2026-12-04T08:31:00+00:00"}
    assert _maybe_send_alert(cfg, "xauusd", result, capture) is True
    assert len(sent) == 1
    text, keyboard = sent[0]
    assert "ORDER BLOCKED (BLOCKED-FA-CONFLICT)" in text
    assert "Reason: " in text
    assert rationale in text
    assert keyboard is None  # blocked alerts carry no buttons
    _assert_english(text)


def test_recommended_signal_alert_and_buttons_english_under_vi_config():
    cfg = _cfg_vi()
    sent = []

    def capture(text, reply_markup=None):
        sent.append((text, reply_markup))
        return True

    result = {"symbol": "XAUUSD", "action": "BUY", "status": "RECOMMENDED",
              "reason": "SMA10 (3640.10) > SMA30 (3635.50), RSI (61.0) in 55-75",
              "volume": 0.01, "price": 3648.55, "sl": 3630.0, "tp": 3675.0,
              "risk_usd": 200.0, "manager": "Yumi",
              "time": "2026-12-04T08:30:00+00:00", "pending_id": "abcd1234"}
    assert _maybe_send_alert(cfg, "xauusd", result, capture) is True
    assert len(sent) == 1
    text, keyboard = sent[0]
    assert "Not placed yet" in text
    assert "abcd1234" in text
    _assert_english(text)
    labels = [b["text"] for row in keyboard["inline_keyboard"] for b in row]
    assert any("Place BUY XAUUSD" in label for label in labels)
    assert "❌ Ignore" in labels
    for label in labels:
        _assert_english(label)


def test_synthesis_post_summary_english_under_vi_config(tmp_path, monkeypatch):
    outbox = []
    monkeypatch.setattr(
        posts_mod.telegram_mod, "send_message",
        lambda text, cfg=None, **kw: outbox.append(text) or True)
    store = PostStore(tmp_path / "posts.json")
    verdict = {"desk": "xauusd", "analyst": "Yumi", "direction": "buy",
               "confidence": 0.615,
               "drivers": ["Soft US jobs data", "Middle East tensions"],
               "risks": ["Profit taking after the rally"],
               "note": "",
               "created_utc": "2026-12-04T07:56:00+00:00"}
    syn = {"recommendation": "MUA", "size": 1.0, "blocked": False,
           "rationale": "TA: BUY; FA: buy (confidence 0.615) — "
                        "TA and FA strongly agree, full size.",
           "fa_status": "ok"}
    cfg = {"telegram": {"enabled": True, "chat_id": "1234567890"},
           "language": "vi"}
    post, created = publish_synthesis_post(
        store, cfg, "xauusd", "XAUUSD", "BUY",
        "SMA10 (3640.10) > SMA30 (3635.50), RSI (61.0) in 55-75",
        {"entry": 3648.55, "sl": 3630.0, "tp": 3675.0, "atr": 10.0},
        verdict, syn)
    assert created is True
    assert "FA buy (confidence 0.615)" in post["summary"]
    assert "risks: Profit taking after the rally" in post["summary"]
    _assert_english(post["summary"])
    assert len(outbox) == 1
    _assert_english(outbox[0])


# --- listener answer path with cfg language "vi" -----------------------

class _FakePendingStore:
    def __init__(self, orders=None):
        self.orders = dict(orders or {})

    def get(self, order_id):
        return self.orders.get(order_id)

    def resolve(self, order_id):
        order = self.orders.get(order_id)
        if order is None:
            return None, "Order not found"
        if order.get("expires_at", 0) < time.time():
            return None, "lenh da het han"
        if order.get("status") != "pending":
            return None, "lenh da duoc xu ly"
        return order, None

    def mark_cancelled(self, order_id):
        self.orders[order_id]["status"] = "cancelled"


class _FakeTelegram:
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


class _FakeMT5:
    TRADE_RETCODE_DONE = 10009
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1

    def __init__(self, bid=3643.17):
        self._bid = bid
        self.sent_orders = []

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=self._bid, ask=self._bid + 0.01)

    def account_info(self):
        return SimpleNamespace(trade_mode=0, server="Exness-MT5Trial6",
                              demo=True)

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(request)
        return SimpleNamespace(retcode=10009, order=777001, comment="Done")

    def last_error(self):
        return (0, "ok")


def _callback(cb_id, chat_id, data, message_id=11):
    return {"update_id": 1,
            "callback_query": {"id": cb_id, "data": data,
                               "message": {"message_id": message_id,
                                           "chat": {"id": chat_id},
                                           "text": "ORIG"}}}


def _cfg_listener_vi():
    return {"language": "vi",
            "telegram": {"enabled": True, "chat_id": "1234567890",
                         "max_entry_deviation_pct": 1.0},
            "mt5": {"demo_only": True}}


def test_listener_missing_order_answer_english_under_vi_config(
        tmp_decisions, kill_off):
    _log_path, ks_path = tmp_decisions
    tg = _FakeTelegram([[_callback("cb-1", 1234567890, "ord:ord-99")]])
    assert run_listener(_cfg_listener_vi(), telegram=tg,
                        mt5_module=_FakeMT5(),
                        pending_store=_FakePendingStore({}), once=True,
                        kill_switch_path=ks_path) == 0
    assert tg.answers == [("cb-1", "Order not found")]
    assert len(tg.edits) == 1
    _assert_english(tg.edits[0][2])


def test_listener_skip_answer_english_under_vi_config(
        tmp_decisions, kill_off):
    _log_path, ks_path = tmp_decisions
    order = {"desk": "xauusd", "manager": "Yumi", "symbol": "XAUUSD",
             "action": "BUY", "entry": 3643.17, "sl": 3630.0, "tp": 3675.0,
             "volume": 0.01, "risk_usd": 200.0, "status": "pending",
             "ticket": None, "expires_at": time.time() + 3600}
    tg = _FakeTelegram([[_callback("cb-1", 1234567890, "skip:ord-1")]])
    assert run_listener(_cfg_listener_vi(), telegram=tg,
                        mt5_module=_FakeMT5(),
                        pending_store=_FakePendingStore({"ord-1": order}),
                        once=True, kill_switch_path=ks_path) == 0
    assert tg.answers == [("cb-1", "Ignored")]
    assert len(tg.edits) == 1
    _assert_english(tg.edits[0][2])


# --- (d) HTF filter notes (rule 85 follow-up, v48) ----------------------

def test_htf_filter_notes_english():
    # The TA reason in the 2026-12-04 09:07 UTC TA sync file still said
    # "dong thuan" — htf_filter notes were missed by v47.
    from diamondx10.multitimeframe import htf_filter

    def _trend(direction, adx=28.5, trusted=True):
        return {"timeframe": "H1", "direction": direction, "adx": adx,
                "trusted": trusted, "htf_adx_min": 20}

    notes = [
        htf_filter("BUY", _trend("unknown", adx=None, trusted=False))[1],
        htf_filter("SELL", _trend("up", adx=12.3, trusted=False))[1],
        htf_filter("BUY", _trend("up"))[1],
        htf_filter("SELL", _trend("up"))[1],
        htf_filter("SELL", _trend("down"))[1],
        htf_filter("BUY", _trend("down"))[1],
        htf_filter("BUY", _trend("neutral"))[1],
    ]
    assert notes == [
        "[HTF H1: no data — filter not applied]",
        "[HTF H1: ADX low (12.3 < 20) — filter not applied]",
        "[HTF H1: trend UP, ADX 28.5 — in agreement]",
        "[HTF H1: trend UP — SELL blocked]",
        "[HTF H1: trend DOWN, ADX 28.5 — in agreement]",
        "[HTF H1: trend DOWN — BUY blocked]",
        "[HTF H1: trend neutral — allowed]",
    ]
    for note in notes:
        _assert_english(note)
