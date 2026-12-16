"""Test quan ly danh muc vi the mo (muc 99 — portfolio_review.py).

Bao: ma tran quyet dinh thuan (TA flip / FA manh nguoc / watch lo /
watch tuoi / hold), PendingCloseStore (TTL, single-use, pending theo
ticket), state edge-trigger va run_portfolio_review end-to-end voi
MT5 gia. Khong goi Telegram that, khong dong vao decisions/ that.
"""
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.portfolio_review import (
    DEFAULT_CLOSE_PATH,
    PendingCloseStore,
    load_review_state,
    normalize_position,
    portfolio_cfg,
    read_open_positions,
    review_position,
    run_portfolio_review,
    save_review_state,
)

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def _cfg(**portfolio_overrides):
    cfg = {"synthesis": {"fa_high_confidence": 0.6,
                         "verdict_max_age_hours": 24},
           "portfolio": {"enabled": True, "close_on_ta_flip": True,
                         "close_on_fa_strong_opposite": True,
                         "watch_loss_r": 0.5, "watch_age_frac": 0.75,
                         "telegram_ttl_min": 15}}
    cfg["telegram"] = {"zenith_signal_only": False}
    cfg["portfolio"].update(portfolio_overrides)
    return cfg


def _pos(**overrides):
    # XAUUSD long: entry 4000, SL 3990 (10 USD), 0.45 lot, contract
    # 100 -> rui ro ke hoach = 10 * 0.45 * 100 = 450 USD = 1R.
    pos = {"ticket": 555001, "symbol": "XAUUSD", "side": "BUY",
           "volume": 0.45, "entry": 4000.0, "current": 3995.0,
           "sl": 3990.0, "tp": 4020.0, "profit": 0.0,
           "opened_epoch": NOW.timestamp() - 3600}
    pos.update(overrides)
    return pos


def _review(pos, ta="HOLD", fa=None, cfg=None, **kwargs):
    kwargs.setdefault("max_hold_bars", 144)
    kwargs.setdefault("bar_minutes", 15)
    kwargs.setdefault("contract_size", 100)
    return review_position(pos, ta, fa, cfg or _cfg(), NOW, **kwargs)


# ---------------- ma tran quyet dinh ----------------

def test_ta_flip_closes_long():
    result = _review(_pos(), ta="SELL")
    assert result["action"] == "close"
    assert any("TA signal flipped to SELL" in r for r in result["reasons"])


def test_ta_flip_closes_short():
    result = _review(_pos(side="SELL"), ta="BUY")
    assert result["action"] == "close"
    assert any("TA signal flipped to BUY" in r for r in result["reasons"])


def test_ta_same_side_holds():
    result = _review(_pos(), ta="BUY")
    assert result["action"] == "hold"
    assert result["reasons"] == []


def test_ta_hold_signal_never_closes():
    assert _review(_pos(), ta="HOLD")["action"] == "hold"
    assert _review(_pos(), ta=None)["action"] == "hold"


def test_ta_flip_disabled_by_config():
    result = _review(_pos(), ta="SELL", cfg=_cfg(close_on_ta_flip=False))
    assert result["action"] == "hold"


def test_fa_strong_opposite_closes_long():
    fa = {"direction": "sell", "confidence": 0.7}
    result = _review(_pos(), fa=fa)
    assert result["action"] == "close"
    assert any("FA verdict sell" in r for r in result["reasons"])


def test_fa_at_threshold_closes_short():
    fa = {"direction": "buy", "confidence": 0.6}
    result = _review(_pos(side="SELL"), fa=fa)
    assert result["action"] == "close"


def test_fa_weak_opposite_does_not_close():
    fa = {"direction": "sell", "confidence": 0.59}
    assert _review(_pos(), fa=fa)["action"] == "hold"


def test_fa_same_direction_does_not_close():
    fa = {"direction": "buy", "confidence": 0.9}
    assert _review(_pos(), fa=fa)["action"] == "hold"


def test_fa_neutral_does_not_close():
    fa = {"direction": "neutral", "confidence": 0.9}
    assert _review(_pos(), fa=fa)["action"] == "hold"


def test_fa_opposite_disabled_by_config():
    fa = {"direction": "sell", "confidence": 0.95}
    result = _review(_pos(), fa=fa,
                     cfg=_cfg(close_on_fa_strong_opposite=False))
    assert result["action"] == "hold"


def test_watch_loss_at_threshold():
    # -225 USD tren rui ro ke hoach 450 USD = dung -0.5R.
    result = _review(_pos(profit=-225.0))
    assert result["action"] == "watch"
    assert result["pnl_r"] == -0.5
    assert any("watch level" in r for r in result["reasons"])


def test_watch_loss_beyond_threshold():
    result = _review(_pos(profit=-450.0))
    assert result["action"] == "watch"
    assert result["pnl_r"] == -1.0


def test_small_loss_holds():
    result = _review(_pos(profit=-100.0))
    assert result["action"] == "hold"
    assert result["pnl_r"] is not None and result["pnl_r"] > -0.5


def test_no_watch_without_sl():
    # Khong co SL thi khong tinh duoc R — khong bao gio doan watch lo.
    result = _review(_pos(profit=-99999.0, sl=0.0))
    assert result["pnl_r"] is None
    assert result["action"] == "hold"


def test_watch_age_beyond_threshold():
    # max hold 144 nen M15 = 36 gio; 75% = 27 gio. Mo cach day 30 gio.
    old = NOW.timestamp() - 30 * 3600
    result = _review(_pos(opened_epoch=old))
    assert result["action"] == "watch"
    assert result["age_frac"] is not None
    assert result["age_frac"] >= 0.75
    assert any("max hold" in r for r in result["reasons"])


def test_young_position_holds():
    young = NOW.timestamp() - 10 * 3600  # 10/36 gio ~ 28%
    result = _review(_pos(opened_epoch=young))
    assert result["action"] == "hold"


def test_close_beats_watch_and_keeps_both_reasons():
    result = _review(_pos(profit=-450.0), ta="SELL")
    assert result["action"] == "close"
    assert len(result["reasons"]) == 2


def test_hedged_positions_judged_independently():
    long_result = _review(_pos(ticket=1), ta="SELL")
    short_result = _review(_pos(ticket=2, side="SELL"), ta="SELL")
    assert long_result["action"] == "close"
    assert short_result["action"] == "hold"


def test_quiet_hold():
    result = _review(_pos(profit=120.0))
    assert result["action"] == "hold"
    assert result["reasons"] == []


def test_portfolio_cfg_defaults_when_block_missing():
    resolved = portfolio_cfg({})
    assert resolved == {"enabled": True, "close_on_ta_flip": True,
                        "close_on_fa_strong_opposite": True,
                        "watch_loss_r": 0.5, "watch_age_frac": 0.75,
                        "telegram_ttl_min": 15,
                        "daily_loss_escalate_usd": 350.0,
                        "daily_loss_close_all_usd": 425.0,
                        "contradiction_cycles": 2}


# ---------------- chuan hoa + doc vi the ----------------

def test_normalize_position_from_mt5_namespace():
    raw = SimpleNamespace(ticket=42, symbol="XAUUSDm", type=1,
                          volume=0.1, price_open=4000.0,
                          price_current=3990.0, sl=4010.0, tp=3950.0,
                          profit=-50.0, time=1765000000)
    pos = normalize_position(raw)
    assert pos["ticket"] == 42
    assert pos["side"] == "SELL"
    assert pos["opened_epoch"] == 1765000000.0


def test_normalize_position_rejects_garbage():
    assert normalize_position({"ticket": "x"}) is None
    assert normalize_position(SimpleNamespace(ticket=1, type=9)) is None


class _FakeMT5Positions:
    def __init__(self, positions):
        self._positions = list(positions)

    def positions_get(self, symbol=None, ticket=None):
        out = list(self._positions)
        if ticket is not None:
            out = [p for p in out if p.ticket == ticket]
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out


def _raw_pos(ticket=555001, ptype=0, symbol="XAUUSD", profit=0.0,
             opened=None):
    return SimpleNamespace(
        ticket=ticket, symbol=symbol, type=ptype, volume=0.45,
        price_open=4000.0, price_current=3995.0, sl=3990.0, tp=4020.0,
        profit=profit, time=int(opened if opened is not None
                                else NOW.timestamp() - 3600))


def test_read_open_positions_filters_symbol():
    mt5 = _FakeMT5Positions([_raw_pos(), _raw_pos(ticket=9,
                                                  symbol="EURUSD")])
    out = read_open_positions(mt5, "XAUUSD")
    assert [p["ticket"] for p in out] == [555001]


def test_read_open_positions_noop_without_mt5():
    assert read_open_positions(None, "XAUUSD") == []
    assert read_open_positions(object(), "XAUUSD") == []


def test_read_open_positions_swallows_errors():
    class Boom:
        def positions_get(self, **kwargs):
            raise RuntimeError("mt5 loi")
    assert read_open_positions(Boom(), "XAUUSD") == []


# ---------------- PendingCloseStore ----------------

def _close_record(**overrides):
    record = {"desk": "xauusd", "manager": "Yuling Pan",
              "symbol": "XAUUSD", "ticket": 555001, "side": "BUY",
              "entry": 4000.0, "sl": 3990.0, "tp": 4020.0,
              "volume": 0.45,
              "reasons": ["TA signal flipped to SELL against this "
                          "BUY position"]}
    record.update(overrides)
    return record


def test_close_store_default_path():
    assert DEFAULT_CLOSE_PATH.name == "pending-closes.json"
    assert DEFAULT_CLOSE_PATH.parent.name == "decisions"


def test_close_store_create_and_get(tmp_path):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    close_id = store.create(_close_record())
    assert re.fullmatch(r"[0-9a-f]{8}", close_id)
    record = store.get(close_id)
    assert record["ticket"] == 555001
    assert record["side"] == "BUY"
    assert record["status"] == "pending"
    created = datetime.fromisoformat(record["created_utc"])
    expires = datetime.fromisoformat(record["expires_utc"])
    assert timedelta(minutes=14, seconds=59) < expires - created < \
        timedelta(minutes=15, seconds=1)


def test_close_store_resolve_not_found(tmp_path):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    record, err = store.resolve("deadbeef")
    assert record is None
    assert err == "khong tim thay khuyen nghi dong"


def test_close_store_single_use(tmp_path):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    close_id = store.create(_close_record())
    record, err = store.resolve(close_id)
    assert err is None and record["status"] == "pending"
    assert store.mark_used(close_id, "closed", close_price=3995.0,
                           pnl=-30.5)
    record2, err2 = store.resolve(close_id)
    assert record2 is None
    assert err2 == "khuyen nghi dong da duoc xu ly"
    stored = store.get(close_id)
    assert stored["status"] == "closed"
    assert stored["close_price"] == 3995.0
    assert stored["pnl"] == -30.5


def test_close_store_resolve_expired(tmp_path):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    close_id = store.create(_close_record(), ttl_min=15)
    later = datetime.now(timezone.utc) + timedelta(minutes=16)
    record, err = store.resolve(close_id, now=later)
    assert record is None
    assert err == "khuyen nghi dong da het han"
    assert store.get(close_id)["status"] == "expired"


def test_close_store_pending_for_ticket(tmp_path):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    assert store.pending_for_ticket(555001) is None
    close_id = store.create(_close_record())
    assert store.pending_for_ticket(555001)["id"] == close_id
    assert store.pending_for_ticket(999999) is None
    store.mark_used(close_id, "kept")
    assert store.pending_for_ticket(555001) is None


def test_close_store_pending_for_ticket_skips_expired(tmp_path):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    store.create(_close_record(), ttl_min=-1)  # het han ngay
    assert store.pending_for_ticket(555001) is None


# ---------------- state edge-trigger ----------------

def test_review_state_round_trip(tmp_path):
    path = tmp_path / "portfolio-review-state.json"
    assert load_review_state(path) == {}
    save_review_state({"555001": {"watching": True}}, path)
    assert load_review_state(path) == {"555001": {"watching": True}}


# ---------------- run_portfolio_review end-to-end ----------------

class _Send:
    def __init__(self):
        self.calls = []

    def __call__(self, text, reply_markup=None):
        self.calls.append((text, reply_markup))
        return True


def _run_review(tmp_path, mt5, ta="HOLD", fa=None, cfg=None, send=None):
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    state_path = tmp_path / "portfolio-review-state.json"
    logs = []
    reviews = run_portfolio_review(
        cfg or _cfg(), "xauusd", "XAUUSD", mt5=mt5, ta_signal=ta,
        fa_verdict=fa, manager="Yuling Pan", now=NOW, close_store=store,
        state_path=state_path, send=send, max_hold_bars=144,
        bar_minutes=15, contract_size=100,
        log_fn=lambda *a, **k: logs.append((a, k)))
    return reviews, store, state_path, logs


def test_run_review_close_creates_pending_and_sends(tmp_path):
    # Muc 100: mau thuan TA lat lan dau chi la contradiction-WATCH;
    # chu ky thu 2 lien tuc moi tao khuyen nghi dong + tin co nut.
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    reviews, store, _state, logs = _run_review(tmp_path, mt5, ta="SELL",
                                               send=send)
    assert reviews[0]["action"] == "watch"
    assert store.pending_for_ticket(555001) is None
    assert len(send.calls) == 1
    text, markup = send.calls[0]
    assert "PORTFOLIO WATCH" in text
    assert markup is None
    reviews, store, _state, logs = _run_review(tmp_path, mt5, ta="SELL",
                                               send=send)
    assert reviews[0]["action"] == "close"
    pending = store.pending_for_ticket(555001)
    assert pending is not None
    assert pending["side"] == "BUY"
    assert pending["kinds"] == ["ta_flip"]
    assert any("persisted 2 consecutive cycles" in r
               for r in pending["reasons"])
    assert len(send.calls) == 2
    text, markup = send.calls[1]
    assert "PORTFOLIO REVIEW" in text
    assert "555001" in text
    buttons = markup["inline_keyboard"][0]
    assert buttons[0]["callback_data"] == f"cls:{pending['id']}"
    assert buttons[1]["callback_data"] == f"keep:{pending['id']}"
    assert any(a[1] == "PORTFOLIO-REVIEW" for a, _k in logs)


def test_run_review_no_duplicate_close_next_cycle(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    _run_review(tmp_path, mt5, ta="SELL", send=send)  # watch (dem 1)
    _run_review(tmp_path, mt5, ta="SELL", send=send)  # close + gui
    reviews, store, _s, _l = _run_review(tmp_path, mt5, ta="SELL",
                                         send=send)
    assert reviews[0]["action"] == "close"
    # 1 watch + 1 close; chu ky close thu 2 khong gui lai, khong
    # tao khuyen nghi trung (lenh cho cu con song).
    assert len(send.calls) == 2
    assert len(store._records) == 1


def test_run_review_renotifies_after_pending_expires(tmp_path):
    send = _Send()
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    store.create(_close_record(), ttl_min=-1)  # da het han
    mt5 = _FakeMT5Positions([_raw_pos()])
    logs = []

    def _cycle():
        run_portfolio_review(
            _cfg(), "xauusd", "XAUUSD", mt5=mt5, ta_signal="SELL",
            manager="Yuling Pan", now=datetime.now(timezone.utc),
            close_store=store, state_path=tmp_path / "state.json",
            send=send, max_hold_bars=144, bar_minutes=15,
            contract_size=100, log_fn=lambda *a, **k: logs.append(a))

    _cycle()  # muc 100: lan dau chi contradiction-watch
    assert store.pending_for_ticket(555001) is None
    _cycle()  # ben vung du 2 chu ky + lenh cho cu het han -> dong moi
    assert len(send.calls) == 2  # 1 watch + 1 close
    assert send.calls[1][1] is not None  # tin close co ban phim
    assert store.pending_for_ticket(555001) is not None


def test_run_review_watch_edge_trigger(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos(profit=-270.0)])  # -0.6R
    reviews, _store, _s, _l = _run_review(tmp_path, mt5, send=send)
    assert reviews[0]["action"] == "watch"
    assert len(send.calls) == 1
    text, markup = send.calls[0]
    assert "PORTFOLIO WATCH" in text
    assert markup is None  # watch khong co nut
    # Chu ky sau van watch -> khong gui lai.
    _run_review(tmp_path, mt5, send=send)
    assert len(send.calls) == 1
    # P/L hoi phuc -> hold (ra watch); lo lai -> gui watch moi.
    mt5_ok = _FakeMT5Positions([_raw_pos(profit=0.0)])
    _run_review(tmp_path, mt5_ok, send=send)
    _run_review(tmp_path, mt5, send=send)
    assert len(send.calls) == 2


def test_run_review_keep_same_reasons_suppresses(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    _run_review(tmp_path, mt5, ta="SELL", send=send)  # watch (dem 1)
    _reviews, store, _s, _l = _run_review(tmp_path, mt5, ta="SELL",
                                          send=send)  # close + gui
    assert len(send.calls) == 2
    # Mo phong listener keep:<id>: tieu thu khuyen nghi dong trong
    # store + ghi declined_reasons vao state review.
    pending = store.pending_for_ticket(555001)
    assert pending is not None
    store.mark_used(pending["id"], "kept")
    state_path = tmp_path / "portfolio-review-state.json"
    state = load_review_state(state_path)
    state["555001"]["declined_reasons"] = sorted(pending["reasons"])
    save_review_state(state, state_path)
    _run_review(tmp_path, mt5, ta="SELL", send=send)
    assert len(send.calls) == 2  # cung tap LOAI ly do -> khong nhac
    # FA manh nguoc xuat hien: dem FA moi 1/2 -> tap loai dong chua
    # doi (chi ta_flip) -> van chan nhac; dem FA du 2 -> tap loai
    # doi -> khuyen nghi moi.
    fa = {"direction": "sell", "confidence": 0.8}
    _run_review(tmp_path, mt5, ta="SELL", fa=fa, send=send)
    assert len(send.calls) == 2
    _run_review(tmp_path, mt5, ta="SELL", fa=fa, send=send)
    assert len(send.calls) == 3


def test_run_review_disabled_and_no_positions(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    reviews, _store, _s, logs = _run_review(
        tmp_path, mt5, ta="SELL", cfg=_cfg(enabled=False), send=send)
    assert reviews == []
    assert send.calls == []
    assert logs == []
    reviews2, _st, _s2, _l2 = _run_review(tmp_path, None, ta="SELL",
                                          send=send)
    assert reviews2 == []


def test_run_review_logs_every_position(tmp_path):
    mt5 = _FakeMT5Positions([_raw_pos(), _raw_pos(ticket=555002,
                                                  ptype=1)])
    reviews, _store, _s, logs = _run_review(tmp_path, mt5, ta="SELL")
    assert len(reviews) == 2
    assert len(logs) == 2
    by_ticket = {r["ticket"]: r["action"] for r in reviews}
    # Muc 100: chu ky dau mau thuan TA lat chi o muc watch.
    assert by_ticket == {555001: "watch", 555002: "hold"}


def test_run_review_watch_suppressed_when_zenith_signal_only(tmp_path):
    # Chi thi 2026-12-16: Zenith chi gui tin hieu hanh dong duoc;
    # WATCH thong tin khong gui (giam sat TA qua Aura).
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    cfg = _cfg()
    cfg["telegram"] = {"zenith_signal_only": True}
    reviews, store, _state, logs = _run_review(
        tmp_path, mt5, ta="SELL", cfg=cfg, send=send)
    assert reviews[0]["action"] == "watch"
    assert send.calls == []
    assert any("ZENITH-SIGNAL-ONLY-SUPPRESSED" in str(a) for a, _k in logs)


def test_run_review_close_still_sends_when_zenith_signal_only(tmp_path):
    # Dong som la tin hieu hanh dong duoc: van gui kem nut.
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    cfg = _cfg()
    cfg["telegram"] = {"zenith_signal_only": True}
    _run_review(tmp_path, mt5, ta="SELL", cfg=cfg, send=send)
    reviews, store, _state, logs = _run_review(
        tmp_path, mt5, ta="SELL", cfg=cfg, send=send)
    assert reviews[0]["action"] == "close"
    assert len(send.calls) == 1
    assert send.calls[0][1] is not None  # co ban phim dong som
