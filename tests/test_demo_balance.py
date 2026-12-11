"""Test muc 75 (von live theo so du demo) + muc 76 (quickstart.bat test).

- Muc 75 (dinh chinh 2026-12-03 — Phu: "chi co 1 desk la xauusd thoi
  nen khong chia 4 nua"): von desk = so du demo / so desk DANG CHAY
  LIVE (capital.active_desks). Hien chi ["xauusd"] nen desk vang nhan
  TOAN BO so du (2.000 USD -> XAUUSD risk 10% = 200 USD/lenh).
  Cong thuc tong quat: them desk thi tu chia lai (test 2 desk).
- Muc 76: che do TEST gui dung 1 khuyen nghi thu XAUUSD 0,01 lot,
  tin Telegram ghi ro TEST ORDER; normal mode khong gui khi khong co
  tin hieu; listener dat lenh thu qua cung path dat lenh.

Dung MT5 gia + feed gia + PendingOrderStore that (file tam), khong can
terminal that, khong co lenh that.
"""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import audit, decisions, killswitch
from diamondx10.decisions import save_equity_state
from diamondx10.live import (
    active_live_desks,
    load_guard_and_positions,
    resolve_live_capital,
    run_live_cycle,
    run_live_loop,
    send_test_recommendation,
)
from diamondx10.listener import place_pending_order
from diamondx10.pending import PendingOrderStore
from diamondx10.execution import position_size_lots
from diamondx10.risk import DrawdownGuard
from diamondx10.telegram import format_signal_alert as tg_format_alert
from test_live import FakeLiveFeed, FakeMT5Live, flat_bars, trend_bars

DESKS = {"forex": 2500, "xauusd": 2500, "crypto": 2500, "us_securities": 2500}


class FakeMT5Balance(FakeMT5Live):
    """MT5 gia voi so du tuy chinh (mac dinh 2.000 USD — so du demo that)."""

    def __init__(self, balance=2000.0, **kwargs):
        super().__init__(**kwargs)
        self._balance = balance

    def account_info(self):
        return SimpleNamespace(trade_mode=self._trade_mode,
                               server=self._server, demo=True,
                               balance=self._balance)


class FakeMT5NoBalance(FakeMT5Live):
    """MT5 gia khong tra balance (MT5 chua noi / account loi)."""

    def account_info(self):
        return SimpleNamespace(trade_mode=self._trade_mode,
                               server=self._server, demo=True)


def _cfg(active_desks=("xauusd",)):
    """Config toi thieu cho desk xauusd live (khong dung load_config —
    config.yaml local trong checkout la ban cu, thieu muc capital)."""
    return {
        "language": "en",
        "fund": {"total_capital_usd": 10000, "desks": {
            d: {"manager": m, "capital_usd": 2500}
            for d, m in [("forex", "Yuling Pan"), ("xauusd", "Yumi"),
                         ("crypto", "Rich"),
                         ("us_securities", "Kathy")]}},
        "capital": {"use_demo_balance": True,
                    "active_desks": list(active_desks)},
        "risk": {"max_risk_per_trade_pct": 1.0, "max_drawdown_pct": 10.0,
                 "desk_warning_pct": 5.0,
                 "fund_daily_loss_pct": 3.0,
                 "max_open_positions_fund": 10,
                 "max_open_positions_desk": 2,
                 "per_symbol_pct": {"EURUSD": 3.0, "XAUUSD": 10.0,
                                    "BTCUSD": 8.0}},
        "data": {"symbols": {"xauusd": ["XAUUSD"]}},
        "backtest": {"fee_pct": 0.02},
        "telegram": {"enabled": True, "chat_id": "1234567890"},
        "no_trade_events": [],
    }


def _patch_all(monkeypatch, tmp_path):
    """LOG + equity state + kill switch + audit tam (khong cham file that)."""
    # Test quickstart co the de lai DIAMONDX10_TEST_MODE=1 trong
    # environ (thu tu chay test) — xoa de cac test "normal mode"
    # khong bi nhiem che do test.
    monkeypatch.delenv("DIAMONDX10_TEST_MODE", raising=False)
    monkeypatch.setattr(decisions, "LOG", tmp_path / "decisions-log.csv")
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")
    monkeypatch.setattr(killswitch, "KILL_SWITCH_FILE",
                        tmp_path / "kill-switch.json")
    monkeypatch.setattr(audit, "AUDIT_LOG", tmp_path / "audit-log.jsonl")
    monkeypatch.setattr(killswitch, "is_engaged", lambda *a, **k: False)


def _capture(sent):
    def send(text, reply_markup=None):
        sent.append({"text": text, "reply_markup": reply_markup})
        return True
    return send


# ---------------- resolve_live_capital / active_live_desks ----------------

def test_active_desks_from_config():
    assert active_live_desks(_cfg(("xauusd",))) == ["xauusd"]
    assert active_live_desks(_cfg(("xauusd", "forex"))) == ["xauusd",
                                                            "forex"]


def test_active_desks_fallback_all_fund_desks_when_missing():
    cfg = _cfg()
    del cfg["capital"]["active_desks"]
    assert active_live_desks(cfg) == ["forex", "xauusd", "crypto",
                                      "us_securities"]


def test_resolve_live_capital_single_active_desk_gets_full_balance():
    """Muc 75 (dinh chinh): balance 2.000 + chi 1 desk active (xauusd)
    -> desk vang = 2.000 (khong chia 4)."""
    total, caps = resolve_live_capital(_cfg(("xauusd",)),
                                       FakeMT5Balance(2000.0).account_info())
    assert total == pytest.approx(2000.0)
    assert caps == {"xauusd": pytest.approx(2000.0)}


def test_resolve_live_capital_two_active_desks_split_evenly():
    """Cong thuc tong quat: 2 desk active -> moi desk 1.000."""
    total, caps = resolve_live_capital(_cfg(("xauusd", "forex")),
                                       FakeMT5Balance(2000.0).account_info())
    assert total == pytest.approx(2000.0)
    assert caps == {"xauusd": pytest.approx(1000.0),
                    "forex": pytest.approx(1000.0)}


def test_resolve_live_capital_unreadable_balance_returns_none():
    total, caps = resolve_live_capital(
        _cfg(), FakeMT5NoBalance().account_info())
    assert (total, caps) == (None, None)


def test_resolve_live_capital_flag_off_uses_simulation_capital():
    cfg = _cfg()
    cfg["capital"]["use_demo_balance"] = False
    total, caps = resolve_live_capital(cfg,
                                       FakeMT5Balance(2000.0).account_info())
    assert total == pytest.approx(10000.0)
    assert caps == {d: pytest.approx(2500.0) for d in DESKS}


def test_position_size_matches_200_usd_risk():
    """XAUUSD risk 10% tren von desk 2.000 = 200 USD — size khop
    risk.position_size_lots (ATR ~1, SL 1,5x ATR)."""
    entry, sl = 103.0, 101.5
    lots = position_size_lots(2000.0, 10.0, entry, sl, contract_size=100)
    # Lam tron XUONG buoc 0,01 lot (200 / 150 = 1,333... -> 1,33);
    # rui ro thuc te 1,33 x 100 x 1,5 = 199,50 USD <= 200 USD.
    assert lots == pytest.approx(1.33)
    assert lots * 100 * abs(entry - sl) <= 200.0


# ---------------- run_live_cycle voi von demo ----------------

def test_live_cycle_demo_balance_2000_risk_200(monkeypatch, tmp_path):
    """(a) balance 2.000 + 1 desk active -> khuyen nghi XAUUSD risk 200 USD."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    mt5 = FakeMT5Balance(2000.0)
    feed = FakeLiveFeed(trend_bars(), latest=103.0, mt5=mt5)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    summary = run_live_cycle(
        cfg, "xauusd", symbols=["XAUUSD"], feed_factory=lambda s: feed,
        recommend_only=True, pending_store=store,
        raw_post_state_path=tmp_path / "ta-raw-post-state.json")
    assert summary["n_recommended"] == 1
    result = summary["results"][0]
    assert result["status"] == "RECOMMENDED"
    assert result["action"] == "BUY"
    assert result["risk_usd"] == pytest.approx(200.0)  # 2.000 x 10%
    assert mt5.sent_orders == []  # recommend-only: khong dat lenh that


def test_live_cycle_unreadable_balance_holds_no_recommendation(
        monkeypatch, tmp_path):
    """(b) khong doc duoc balance -> GIU ca chu ky: khong khuyen nghi,
    loi ghi ro 'so du', khong tao pending order."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    mt5 = FakeMT5NoBalance()
    feed = FakeLiveFeed(trend_bars(), latest=103.0, mt5=mt5)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    summary = run_live_cycle(
        cfg, "xauusd", symbols=["XAUUSD"], feed_factory=lambda s: feed,
        recommend_only=True, pending_store=store,
        raw_post_state_path=tmp_path / "ta-raw-post-state.json")
    assert summary["results"] == []
    assert summary["n_recommended"] == 0
    assert summary["errors"]
    assert "so du" in summary["errors"][0]["error"]
    assert store.pending_test_order() is None
    assert list(store._orders.values()) == []


# ---------------- guard re-anchor ----------------

def test_guard_reanchored_from_10000_to_2000(monkeypatch, tmp_path):
    """State cu neo tren von mo phong 10.000 -> giai von demo 2.000
    thi xay lai guard moi (fund_capital 2.000, duong cong [2.000])."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    old_guard = DrawdownGuard(10000, DESKS, max_drawdown_pct=10.0,
                              desk_warning_pct=5.0)
    save_equity_state({"guard": old_guard.to_state(), "positions": []})
    guard, positions = load_guard_and_positions(
        cfg, fund_total=2000.0, desk_capitals={"xauusd": 2000.0})
    assert guard.fund_capital == pytest.approx(2000.0)
    assert guard.fund_curve == [pytest.approx(2000.0)]
    assert positions == []


# ---------------- format_signal_alert danh dau lenh thu ----------------

def test_format_signal_alert_marks_test_order_only():
    base = {"symbol": "XAUUSD", "action": "BUY", "status": "RECOMMENDED",
            "price": 103.0, "sl": 101.5, "tp": 106.0, "volume": 0.01,
            "risk_usd": 15.0, "manager": "Yumi", "time": "2026-12-03T00:00:00Z"}
    test_text = tg_format_alert(dict(base, test=True), "xauusd",
                                manager="Yumi", recommended=True,
                                pending_id="abcd1234", lang="en", test=True)
    assert "TEST ORDER" in test_text
    normal_text = tg_format_alert(base, "xauusd", manager="Yumi",
                                  recommended=True, pending_id="abcd1234",
                                  lang="en")
    assert "TEST ORDER" not in normal_text


# ---------------- che do TEST (muc 76) ----------------

def test_test_mode_sends_one_test_order_on_flat_bars(monkeypatch, tmp_path):
    """(c) nen ngang (HOLD, khong tin hieu) + test mode -> dung 1 lenh
    thu test=True, tin Telegram ghi TEST ORDER kem ban phim."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    mt5 = FakeMT5Balance(2000.0)
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    sent = []
    summary = run_live_cycle(
        cfg, "xauusd", symbols=["XAUUSD"], feed_factory=lambda s: feed,
        telegram=_capture(sent), recommend_only=True, pending_store=store,
        test_mode=True,
        raw_post_state_path=tmp_path / "ta-raw-post-state.json")
    # Chu ky thuong: khong tin hieu -> khong khuyen nghi thuong.
    assert summary["n_recommended"] == 0
    test_result = summary["test_recommendation"]
    assert test_result is not None
    assert test_result["status"] == "RECOMMENDED"
    assert test_result["test"] is True
    assert test_result["volume"] == pytest.approx(0.01)
    assert test_result["action"] == "BUY"  # HOLD -> mac dinh BUY
    pending = store.get(test_result["pending_id"])
    assert pending is not None and pending["test"] is True
    assert store.pending_test_order() is not None
    assert len(sent) == 2  # khuyen nghi thu + tin TA tho (muc 105)
    assert "TEST ORDER" in sent[0]["text"]
    assert sent[0]["reply_markup"] is not None
    assert "TA M15" in sent[1]["text"]
    assert "Tín hiệu: HOLD" in sent[1]["text"]
    callbacks = [b["callback_data"]
                 for row in sent[0]["reply_markup"]["inline_keyboard"]
                 for b in row]
    assert f"ord:{test_result['pending_id']}" in callbacks


def test_normal_mode_sends_no_test_order_on_flat_bars(monkeypatch, tmp_path):
    """(c) cung nen ngang, normal mode -> khong co lenh thu, khong tin."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    mt5 = FakeMT5Balance(2000.0)
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    sent = []
    summary = run_live_cycle(
        cfg, "xauusd", symbols=["XAUUSD"], feed_factory=lambda s: feed,
        telegram=_capture(sent), recommend_only=True, pending_store=store,
        raw_post_state_path=tmp_path / "ta-raw-post-state.json")
    assert summary["test_recommendation"] is None
    assert summary["n_recommended"] == 0
    assert store.pending_test_order() is None
    # Normal mode: khong lenh thu — chi 1 tin TA tho Format B (muc 105).
    assert len(sent) == 1
    assert "TA M15" in sent[0]["text"]
    assert "Tín hiệu: HOLD" in sent[0]["text"]


def test_test_mode_direction_follows_ta_sell(monkeypatch, tmp_path):
    """Huong lenh thu theo tin hieu TA hien tai: nen giam -> SELL."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    mt5 = FakeMT5Balance(2000.0)
    feed = FakeLiveFeed(trend_bars(pattern=(-0.2, -0.2, 0.25)),
                        latest=103.0, mt5=mt5)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    result = send_test_recommendation(
        cfg, feed_factory=lambda s: feed, pending_store=store)
    assert result is not None
    assert result["action"] == "SELL"
    assert result["test"] is True


def test_live_loop_test_mode_sends_test_order_only_once(monkeypatch, tmp_path):
    """Test mode gui lenh thu duy nhat 1 lan luc khoi dong vong lap —
    2 chu ky van chi co 1 lenh thu dang cho."""
    _patch_all(monkeypatch, tmp_path)
    cfg = _cfg()
    mt5 = FakeMT5Balance(2000.0)
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    sent = []
    summaries = run_live_loop(
        cfg, "xauusd", symbols=["XAUUSD"], feed_factory=lambda s: feed,
        telegram=_capture(sent), recommend_only=True, pending_store=store,
        test_mode=True, max_cycles=2, sleep_fn=lambda s: None,
        raw_post_state_path=tmp_path / "ta-raw-post-state.json")
    assert len(summaries) == 2
    assert summaries[0]["test_recommendation"] is not None
    assert summaries[1]["test_recommendation"] is None
    test_orders = [o for o in store._orders.values() if o.get("test")]
    assert len(test_orders) == 1
    # Lenh thu chi 1 lan; tin TA tho 1–2 lan tuy 2 chu ky co cung
    # stamp (chay lien nhau trong cung 1 phut -> chong trung) hay
    # lech sang phut sau (stamp moi -> gui them).
    test_order_msgs = [s for s in sent if "TEST ORDER" in s["text"]]
    raw_posts = [s for s in sent if "TA M15" in s["text"]]
    assert len(test_order_msgs) == 1
    assert 1 <= len(raw_posts) <= 2


# ---------------- listener dat lenh thu ----------------

def test_listener_places_test_pending_order(monkeypatch, tmp_path):
    """(d) lenh thu di qua cung path dat lenh cua listener: dat xong,
    ticket 777001, store danh dau placed."""
    _patch_all(monkeypatch, tmp_path)
    cfg = {"language": "en",
           "telegram": {"enabled": True, "chat_id": "1234567890",
                        "max_entry_deviation_pct": 1.0},
           "mt5": {"demo_only": True}}
    mt5 = FakeMT5Balance(2000.0)
    store = PendingOrderStore(tmp_path / "pending-orders.json")
    pid = store.create({"desk": "xauusd", "manager": "Yumi",
                        "symbol": "XAUUSD", "action": "BUY", "entry": 103.2,
                        "sl": 101.7, "tp": 106.2, "volume": 0.01,
                        "risk_usd": 15.0, "test": True}, ttl_min=15)
    ks_path = tmp_path / "kill-switch.json"
    result = place_pending_order(cfg, mt5, store, pid,
                                 kill_switch_path=ks_path,
                                 price_fn=lambda symbol: 103.2)
    assert result["ok"] is True
    assert result["kind"] == "placed"
    assert result["ticket"] == 777001
    assert store.get(pid)["status"] == "placed"
    assert store.get(pid)["test"] is True
    assert len(mt5.sent_orders) == 1
