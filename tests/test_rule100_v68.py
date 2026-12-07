"""Test muc 100 (v68) — siet review danh muc muc 99.

Hai lop moi trong portfolio_review.run_portfolio_review:
(a) BEN VUNG MAU THUAN: TA lat / FA manh nguoc phai xuat hien
    `contradiction_cycles` (mac dinh 2) chu ky LIEN TUC moi thanh
    de xuat dong; lan dau chi la contradiction-WATCH; dem reset khi
    mau thuan vang mat; TA va FA dem doc lap.
(b) LEO THANG TONG LO NGAY: day_loss = realized hom nay (live
    truyen tu risk.today_pnl_from_log) + tong floating; <= -350 USD
    -> dong vi the yeu nhat; <= -425 USD -> dong tat ca; KHONG qua
    cong ben vung; realized None (mo phong) -> bo qua lang le + log
    ghi ro.
Dung MT5 gia + send gia nhu test_portfolio_review.py. Khong goi
Telegram that, khong dong vao decisions/ that.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, live
from diamondx10.config import load_config
from diamondx10.portfolio_review import (
    PendingCloseStore,
    load_review_state,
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
                         "telegram_ttl_min": 15,
                         "contradiction_cycles": 2,
                         "daily_loss_escalate_usd": 350,
                         "daily_loss_close_all_usd": 425}}
    cfg["portfolio"].update(portfolio_overrides)
    return cfg


def _raw_pos(ticket=555001, ptype=0, profit=0.0, sl=3990.0,
             price_open=4000.0, volume=0.45):
    # Mac dinh: long XAUUSD, rui ro ke hoach = |4000-3990| * 0.45 *
    # 100 = 450 USD = 1R (contract_size=100 o _run ben duoi).
    return SimpleNamespace(
        ticket=ticket, symbol="XAUUSD", type=ptype, volume=volume,
        price_open=price_open, price_current=3995.0, sl=sl, tp=4020.0,
        profit=profit, time=int(NOW.timestamp() - 3600))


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


class _Send:
    def __init__(self):
        self.calls = []

    def __call__(self, text, reply_markup=None):
        self.calls.append((text, reply_markup))
        return True


def _run(tmp_path, mt5, ta="HOLD", fa=None, cfg=None, send=None,
         realized="unset", store=None, state_name="state.json"):
    store = store or PendingCloseStore(
        path=tmp_path / "pending-closes.json")
    logs = []
    kwargs = {}
    if realized != "unset":
        kwargs["realized_today"] = realized
    reviews = run_portfolio_review(
        cfg or _cfg(), "xauusd", "XAUUSD", mt5=mt5, ta_signal=ta,
        fa_verdict=fa, manager="Yuling Pan", now=NOW, close_store=store,
        state_path=tmp_path / state_name, send=send, max_hold_bars=144,
        bar_minutes=15, contract_size=100,
        log_fn=lambda *a, **k: logs.append((a, k)), **kwargs)
    return reviews, store, logs


def _by_ticket(reviews):
    return {r["ticket"]: r for r in reviews}


# ---------------- (a) ben vung mau thuan ----------------

def test_first_contradiction_is_watch_only(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    reviews, store, _logs = _run(tmp_path, mt5, ta="SELL", send=send)
    review = reviews[0]
    assert review["action"] == "watch"
    assert review["close_reasons"] == []
    assert review["contra_counts"] == {"ta_flip": 1}
    assert any("contradiction watch" in r
               for r in review["watch_reasons"])
    assert store.pending_for_ticket(555001) is None
    assert len(send.calls) == 1
    text, markup = send.calls[0]
    assert "PORTFOLIO WATCH" in text
    assert markup is None  # watch khong co nut


def test_second_consecutive_contradiction_closes(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    _run(tmp_path, mt5, ta="SELL", send=send)
    reviews, store, _logs = _run(tmp_path, mt5, ta="SELL", send=send)
    review = reviews[0]
    assert review["action"] == "close"
    assert review["contra_counts"] == {"ta_flip": 2}
    assert any("persisted 2 consecutive cycles" in r
               for r in review["close_reasons"])
    pending = store.pending_for_ticket(555001)
    assert pending is not None
    assert pending["kinds"] == ["ta_flip"]
    assert len(send.calls) == 2
    assert send.calls[1][1] is not None  # tin close co ban phim


def test_contradiction_watch_not_resent_while_counting(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    cfg = _cfg(contradiction_cycles=3)
    _run(tmp_path, mt5, ta="SELL", cfg=cfg, send=send)
    _run(tmp_path, mt5, ta="SELL", cfg=cfg, send=send)
    assert len(send.calls) == 1  # chi canh dau tien gui watch
    reviews, _s, _l = _run(tmp_path, mt5, ta="SELL", cfg=cfg, send=send)
    assert reviews[0]["action"] == "close"
    assert any("persisted 3 consecutive cycles" in r
               for r in reviews[0]["close_reasons"])
    assert len(send.calls) == 2


def test_contradiction_disappears_resets_count(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    _run(tmp_path, mt5, ta="SELL", send=send)          # dem 1 (watch)
    reviews, _s, _l = _run(tmp_path, mt5, ta="HOLD", send=send)
    assert reviews[0]["action"] == "hold"
    assert reviews[0]["contra_counts"] == {}
    reviews, store, _l = _run(tmp_path, mt5, ta="SELL", send=send)
    # Dem lai tu 1 -> van watch, chua dong.
    assert reviews[0]["action"] == "watch"
    assert reviews[0]["contra_counts"] == {"ta_flip": 1}
    assert store.pending_for_ticket(555001) is None


def test_ta_and_fa_kinds_tracked_separately(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    fa = {"direction": "sell", "confidence": 0.8}
    # Chu ky 1: ca TA lat + FA nguoc -> ca hai dem 1 -> watch.
    reviews, _s, _l = _run(tmp_path, mt5, ta="SELL", fa=fa, send=send)
    assert reviews[0]["action"] == "watch"
    assert reviews[0]["contra_counts"] == {"ta_flip": 1,
                                           "fa_opposite": 1}
    # Chu ky 2: chi TA lat (FA het nguoc) -> TA du 2 -> dong voi
    # DUY NHAT loai ta_flip; dem FA reset.
    reviews, store, _l = _run(tmp_path, mt5, ta="SELL", send=send)
    assert reviews[0]["action"] == "close"
    assert reviews[0]["close_kinds"] == ["ta_flip"]
    assert reviews[0]["contra_counts"] == {"ta_flip": 2}
    pending = store.pending_for_ticket(555001)
    assert pending["kinds"] == ["ta_flip"]
    # Chu ky 3: chi FA nguoc (dem FA = 1) trong khi TA het lat ->
    # chua dong them; khuyen nghi cu con song nen khong tao moi.
    reviews, _s, _l = _run(tmp_path, mt5, ta="HOLD", fa=fa, send=send)
    assert reviews[0]["action"] == "watch"
    assert reviews[0]["contra_counts"] == {"fa_opposite": 1}


def test_contradiction_cycles_one_closes_immediately(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos()])
    cfg = _cfg(contradiction_cycles=1)
    reviews, store, _l = _run(tmp_path, mt5, ta="SELL", cfg=cfg,
                              send=send)
    assert reviews[0]["action"] == "close"
    assert store.pending_for_ticket(555001) is not None


def test_new_contradiction_kind_watch_notified_during_hard_watch(
        tmp_path):
    # Vi the dang watch vi lo (hard watch da gui 1 lan); mau thuan
    # MOI xuat hien -> gui watch lan nua (canh theo loai mau thuan).
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos(profit=-270.0)])  # -0.6R
    _run(tmp_path, mt5, send=send)
    assert len(send.calls) == 1
    _run(tmp_path, mt5, send=send)
    assert len(send.calls) == 1  # van watch lo -> khong gui lai
    reviews, _s, _l = _run(tmp_path, mt5, ta="SELL", send=send)
    assert reviews[0]["action"] == "watch"
    assert len(send.calls) == 2  # contradiction-watch moi -> gui


# ---------------- (b) leo thang tong lo ngay ----------------

def test_day_loss_aggregate_mix_no_escalation_below_line(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos(profit=-100.0)])
    reviews, store, _l = _run(tmp_path, mt5, send=send,
                              realized=-150.0)
    review = reviews[0]
    assert review["realized_today"] == -150.0
    assert review["floating_total"] == -100.0
    assert review["day_loss"] == -250.0  # chua cham -350
    assert review["action"] == "hold"
    assert store.pending_for_ticket(555001) is None
    assert send.calls == []


def test_escalation_closes_weakest_only_first_cycle(tmp_path):
    # KHONG qua cong ben vung: dong ngay chu ky dau tien.
    send = _Send()
    weak = _raw_pos(ticket=555001, profit=-270.0)    # -0.6R
    strong = _raw_pos(ticket=555002, profit=-45.0)   # -0.1R
    mt5 = _FakeMT5Positions([weak, strong])
    # realized -100 + floating -315 = -415 <= -350, chua <= -425.
    reviews, store, _l = _run(tmp_path, mt5, send=send,
                              realized=-100.0)
    by = _by_ticket(reviews)
    assert by[555001]["day_loss"] == -415.0
    assert by[555001]["action"] == "close"
    assert by[555001]["close_kinds"] == ["escalation"]
    assert any("escalation line" in r and "-415.00" in r
               for r in by[555001]["close_reasons"])
    assert by[555002]["action"] == "hold"  # -0.1R: khong watch, khong dong
    assert by[555002]["close_kinds"] == []
    assert store.pending_for_ticket(555001) is not None
    assert store.pending_for_ticket(555002) is None
    close_sends = [c for c in send.calls if c[1] is not None]
    assert len(close_sends) == 1


def test_escalation_tie_break_lowest_usd(tmp_path):
    # Cung pnl_r (khong SL -> R khong tinh duoc, ca hai deu None)
    # -> chon floating USD thap nhat.
    a = _raw_pos(ticket=555001, profit=-100.0, sl=0.0)
    b = _raw_pos(ticket=555002, profit=-260.0, sl=0.0)
    mt5 = _FakeMT5Positions([a, b])
    # realized 0 + floating -360 = -360 <= -350.
    reviews, store, _l = _run(tmp_path, mt5, realized=0.0)
    by = _by_ticket(reviews)
    assert by[555002]["close_kinds"] == ["escalation"]
    assert by[555001]["close_kinds"] == []
    assert store.pending_for_ticket(555002) is not None
    assert store.pending_for_ticket(555001) is None


def test_close_all_escalation_hits_every_position(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos(ticket=555001, profit=-30.0),
                             _raw_pos(ticket=555002, profit=-20.0)])
    # realized -400 + floating -50 = -450 <= -425 -> dong tat ca.
    reviews, store, _l = _run(tmp_path, mt5, send=send,
                              realized=-400.0)
    by = _by_ticket(reviews)
    for ticket in (555001, 555002):
        assert by[ticket]["action"] == "close"
        assert by[ticket]["close_kinds"] == ["escalation_all"]
        assert any("close-all line" in r
                   for r in by[ticket]["close_reasons"])
        assert store.pending_for_ticket(ticket) is not None
    assert len([c for c in send.calls if c[1] is not None]) == 2


def test_escalation_exact_thresholds(tmp_path):
    mt5 = _FakeMT5Positions([_raw_pos(profit=0.0)])
    reviews, _s, _l = _run(tmp_path, mt5, realized=-350.0,
                           state_name="s1.json")
    assert reviews[0]["close_kinds"] == ["escalation"]
    reviews, _s, _l = _run(tmp_path, mt5, realized=-425.0,
                           state_name="s2.json")
    assert reviews[0]["close_kinds"] == ["escalation_all"]
    reviews, _s, _l = _run(tmp_path, mt5, realized=-349.99,
                           state_name="s3.json")
    assert reviews[0]["close_kinds"] == []
    assert reviews[0]["action"] == "hold"


def test_escalation_no_spam_and_keep_suppression_by_kinds(tmp_path):
    send = _Send()
    pos = _raw_pos(profit=-50.0)
    mt5 = _FakeMT5Positions([pos])
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    # Chu ky 1: realized -320 + floating -50 = -370 -> escalation.
    _r, store, _l = _run(tmp_path, mt5, send=send, realized=-320.0,
                         store=store)
    assert len(send.calls) == 1
    # Chu ky 2: so lieu doi (day_loss sau hon) nhung lenh cho con
    # song -> khong gui lai, khong tao trung.
    pos.profit = -80.0
    _run(tmp_path, mt5, send=send, realized=-320.0, store=store)
    assert len(send.calls) == 1
    assert len(store._records) == 1
    # Phu bam Keep (mo phong listener): tieu thu + ghi declined.
    pending = store.pending_for_ticket(555001)
    store.mark_used(pending["id"], "kept")
    state_path = tmp_path / "state.json"
    state = load_review_state(state_path)
    state["555001"]["declined_reasons"] = sorted(pending["reasons"])
    save_review_state(state, state_path)
    # Chu ky 3: day_loss thay doi tiep (-390) nhung TAP LOAI khong
    # doi (van escalation) -> chan nhac theo kinds.
    pos.profit = -70.0
    _run(tmp_path, mt5, send=send, realized=-320.0, store=store)
    assert len(send.calls) == 1
    # Chu ky 4: vuot nguong close-all -> tap loai DOI -> nhac lai.
    _run(tmp_path, mt5, send=send, realized=-400.0, store=store)
    assert len(send.calls) == 2
    pending2 = store.pending_for_ticket(555001)
    assert pending2 is not None
    assert pending2["kinds"] == ["escalation_all"]


def test_escalation_skipped_when_realized_unavailable(tmp_path):
    # Che do mo phong/test: realized_today=None -> du floating lo
    # rat sau cung khong leo thang; dong log ghi ro ly do bo qua.
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos(profit=-9999.0)])
    reviews, store, logs = _run(tmp_path, mt5, send=send,
                                realized=None)
    review = reviews[0]
    assert review["day_loss"] is None
    assert review["realized_today"] is None
    assert review["close_kinds"] == []
    assert review["action"] == "watch"  # chi watch lo nhu muc 99
    assert store.pending_for_ticket(555001) is None
    reason = logs[0][0][2]
    assert "escalation skipped" in reason


def test_escalation_combines_with_persisted_contradiction(tmp_path):
    send = _Send()
    mt5 = _FakeMT5Positions([_raw_pos(profit=-50.0)])
    store = PendingCloseStore(path=tmp_path / "pending-closes.json")
    # Chu ky 1: TA lat (dem 1, watch) + chua leo thang.
    _run(tmp_path, mt5, ta="SELL", send=send, realized=0.0,
         store=store)
    # Chu ky 2: TA lat du 2 + tong lo vuot nguong -> ca 2 loai.
    reviews, store, _l = _run(tmp_path, mt5, ta="SELL", send=send,
                              realized=-400.0, store=store)
    review = reviews[0]
    assert review["action"] == "close"
    assert review["close_kinds"] == ["ta_flip", "escalation_all"]
    pending = store.pending_for_ticket(555001)
    assert pending["kinds"] == ["ta_flip", "escalation_all"]


# ---------------- diem dan live: realized tu today_pnl_from_log ----

def test_live_glue_passes_realized_from_log(tmp_path, monkeypatch):
    # live._run_portfolio_review lay realized tu
    # risk.today_pnl_from_log (cung nguon khoa lo ngay) va truyen
    # vao review: -400 thuc hien + -50 tam tinh = -450 -> close-all
    # ngay chu ky dau qua diem dan.
    monkeypatch.setattr(live, "today_pnl_from_log", lambda: -400.0)
    monkeypatch.setattr(decisions, "LOG",
                        tmp_path / "decisions-log.csv")
    cfg = load_config()
    cfg["portfolio"] = {"enabled": True, "close_on_ta_flip": True,
                        "close_on_fa_strong_opposite": True,
                        "watch_loss_r": 0.5, "watch_age_frac": 0.75,
                        "telegram_ttl_min": 15,
                        "contradiction_cycles": 2,
                        "daily_loss_escalate_usd": 350,
                        "daily_loss_close_all_usd": 425}
    pos = SimpleNamespace(
        ticket=888001, symbol="XAUUSD", type=0, volume=0.45,
        price_open=4000.0, price_current=3995.0, sl=3990.0,
        tp=4020.0, profit=-50.0, time=int(NOW.timestamp() - 3600))
    mt5 = _FakeMT5Positions([pos])
    sent = []

    def send(text, reply_markup=None):
        sent.append((text, reply_markup))
        return True

    closes = PendingCloseStore(path=tmp_path / "pending-closes.json")
    result = {"status": "HELD", "action": "HOLD",
              "ta_sync": {"ta_signal": "HOLD"}}
    live._run_portfolio_review(
        cfg, "xauusd", "XAUUSD", feed=None, mt5=mt5, result=result,
        manager="Yuling Pan", telegram=send,
        verdict_store=tmp_path / "no-verdicts.json",
        close_store=closes,
        state_path=tmp_path / "portfolio-review-state.json")
    pending = closes.pending_for_ticket(888001)
    assert pending is not None
    assert pending["kinds"] == ["escalation_all"]
    assert len(sent) == 1
    assert sent[0][1] is not None


def test_live_glue_realized_failure_skips_escalation(
        tmp_path, monkeypatch):
    # today_pnl_from_log loi -> realized None -> review van chay,
    # khong leo thang, khong hong chu ky.
    def _boom():
        raise RuntimeError("log hong")

    monkeypatch.setattr(live, "today_pnl_from_log", _boom)
    monkeypatch.setattr(decisions, "LOG",
                        tmp_path / "decisions-log.csv")
    cfg = load_config()
    cfg["portfolio"] = {"enabled": True, "close_on_ta_flip": True,
                        "close_on_fa_strong_opposite": True,
                        "watch_loss_r": 0.5, "watch_age_frac": 0.75,
                        "telegram_ttl_min": 15}
    pos = SimpleNamespace(
        ticket=888002, symbol="XAUUSD", type=0, volume=0.45,
        price_open=4000.0, price_current=3995.0, sl=3990.0,
        tp=4020.0, profit=-9999.0, time=int(NOW.timestamp() - 3600))
    mt5 = _FakeMT5Positions([pos])
    closes = PendingCloseStore(path=tmp_path / "pending-closes.json")
    result = {"status": "HELD", "action": "HOLD",
              "ta_sync": {"ta_signal": "HOLD"}}
    reviews = live._run_portfolio_review(
        cfg, "xauusd", "XAUUSD", feed=None, mt5=mt5, result=result,
        manager="Yuling Pan", telegram=None,
        verdict_store=tmp_path / "no-verdicts.json",
        close_store=closes,
        state_path=tmp_path / "portfolio-review-state.json")
    assert len(reviews) == 1
    assert reviews[0]["close_kinds"] == []
    assert closes.pending_for_ticket(888002) is None
