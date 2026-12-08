"""Test muc 104 (v73) — tat toan cuong buc truoc quang nghi dai.

Phuong an C cua audit FTMO intraday len live theo lenh Phu
2026-12-08: trong cua so close_lead_minutes phut truoc khi 1 quang
nghi thi truong > 2 gio bat dau (dong cua Thu Sau / le My dong som /
toi truoc ngay nghi ca ngay), live dong TOAN BO vi the mo cua
symbol duoc bat — TU DONG, khong nut bam — ghi log LONG-BREAK-FLAT
+ tin Telegram thong tin cung duong WATCH muc 99. Quang nghi ngay
1 gio (17:00-18:00 ET) khong bao gio kich hoat.

Dung MT5 gia + send gia nhu test_listener_close.py. Khong goi
Telegram that, khong dong vao decisions/ that (LOG tro vao tmp_path).
"""
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, live, long_break_flat
from diamondx10.config import load_config
from diamondx10.long_break_flat import (
    flat_break_at,
    long_break_cfg,
    run_long_break_flat,
)

ET = ZoneInfo("America/New_York")
REPO_ROOT = Path(__file__).resolve().parents[1]


def _et(year, month, day, hh, mm):
    return datetime(year, month, day, hh, mm, tzinfo=ET)


def _cfg(**overrides):
    block = {
        "enabled": True,
        "break_threshold_hours": 2,
        "close_lead_minutes": 15,
        "holiday_dates_et": ["2026-12-25", "2027-01-01",
                             "2027-04-02", "2027-12-24"],
        "early_close_et": {"2026-12-24": "13:45",
                           "2027-01-18": "14:30"},
        "per_symbol": {"XAUUSD": {"enabled": True}},
    }
    block.update(overrides)
    return {"mt5": {"demo_only": True}, "long_break_flat": block}


def _raw_pos(ticket=555001, ptype=0, profit=-100.0):
    return SimpleNamespace(
        ticket=ticket, symbol="XAUUSD", type=ptype, volume=0.45,
        price_open=4000.0, price_current=3995.0, sl=3990.0,
        tp=4020.0, profit=profit, time=1765000000)


class FakeMT5:
    """MT5 gia cho luong dong vi the: tai khoan demo FTMO-Demo."""

    TRADE_RETCODE_DONE = 10009
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1

    def __init__(self, positions=None, order_send_retcode=10009):
        self._positions = list(positions or [])
        self._retcode = order_send_retcode
        self.sent_orders = []

    def account_info(self):
        return SimpleNamespace(trade_mode=0, server="FTMO-Demo",
                               demo=True)

    def positions_get(self, symbol=None, ticket=None):
        out = list(self._positions)
        if ticket is not None:
            out = [p for p in out if p.ticket == ticket]
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=3995.0, ask=3995.3)

    def order_send(self, request):
        self.sent_orders.append(request)
        comment = "Done" if self._retcode == 10009 else "Market closed"
        return SimpleNamespace(retcode=self._retcode, order=888001,
                               comment=comment)

    def history_deals_get(self, position=None):
        return [SimpleNamespace(profit=-30.5, swap=0.0, commission=0.0)]

    def last_error(self):
        return (0, "ok")


class _Send:
    def __init__(self):
        self.calls = []

    def __call__(self, text, reply_markup=None):
        self.calls.append((text, reply_markup))
        return True


def _run(mt5, now, cfg=None, send=None, symbol="XAUUSD"):
    return run_long_break_flat(
        cfg or _cfg(), "xauusd", symbol, mt5=mt5, manager="Yuling Pan",
        now=now, send=send, account_info=mt5.account_info(),
        server="FTMO-Demo")


# ------------------------------------------------------- config ship
def test_shipped_config_enables_xauusd_only():
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    pcfg = long_break_cfg(cfg, "XAUUSD")
    assert pcfg["enabled"] is True
    assert pcfg["break_threshold_hours"] == 2.0
    assert pcfg["close_lead_minutes"] == 15.0
    assert {d.isoformat() for d in pcfg["holiday_dates_et"]} >= {
        "2026-12-25", "2027-01-01", "2027-04-02", "2027-12-24"}
    early = {d.isoformat(): t.strftime("%H:%M")
             for d, t in pcfg["early_close_et"].items()}
    assert early["2026-12-24"] == "13:45"
    assert early["2027-01-18"] == "14:30"
    assert early["2027-11-25"] == "14:30"
    # Symbol khong liet ke trong per_symbol -> tat (opt-in).
    assert long_break_cfg(cfg, "EURUSD")["enabled"] is False
    assert long_break_cfg(cfg, "BTCUSD")["enabled"] is False


def test_missing_block_is_off():
    assert long_break_cfg({}, "XAUUSD")["enabled"] is False
    assert long_break_cfg({"long_break_flat": {"enabled": True}},
                          "XAUUSD")["enabled"] is False


# ------------------------------------------------------- cua so phang
def test_friday_window_triggers():
    pcfg = long_break_cfg(_cfg(), "XAUUSD")
    brk = flat_break_at(_et(2026, 12, 11, 16, 50), pcfg)  # Thu Sau
    assert brk is not None
    assert brk["kind"] == "weekend"
    assert brk["break_hours"] > 2
    # Bien cua so: 16:45 vao, 16:44 chua, 17:00 da qua moc dong cua.
    assert flat_break_at(_et(2026, 12, 11, 16, 45), pcfg) is not None
    assert flat_break_at(_et(2026, 12, 11, 16, 44), pcfg) is None
    assert flat_break_at(_et(2026, 12, 11, 17, 0), pcfg) is None


def test_daily_break_never_triggers():
    pcfg = long_break_cfg(_cfg(), "XAUUSD")
    # 16:50 ET cac ngay thuong: chi co quang nghi ngay 1 gio phia truoc.
    assert flat_break_at(_et(2026, 12, 9, 16, 50), pcfg) is None   # Thu Tu
    assert flat_break_at(_et(2026, 12, 10, 16, 50), pcfg) is None  # Thu Nam
    assert flat_break_at(_et(2026, 12, 14, 16, 50), pcfg) is None  # Thu Hai
    assert flat_break_at(_et(2026, 12, 11, 12, 0), pcfg) is None   # Thu Sau, ngoai cua so


def test_holiday_early_close_triggers():
    pcfg = long_break_cfg(_cfg(), "XAUUSD")
    brk = flat_break_at(_et(2026, 12, 24, 13, 35), pcfg)  # dem Giangsinh
    assert brk is not None
    assert brk["kind"] == "holiday_early_close"
    assert brk["break_hours"] > 2
    assert flat_break_at(_et(2026, 12, 24, 13, 20), pcfg) is None
    # MLK Day 2027 (Thu Hai) dong som 14:30 ET.
    brk = flat_break_at(_et(2027, 1, 18, 14, 20), pcfg)
    assert brk is not None and brk["kind"] == "holiday_early_close"


def test_closure_eve_triggers():
    pcfg = long_break_cfg(_cfg(), "XAUUSD")
    # Toi Thu 31/12/2026 truoc ngay nghi ca ngay 1/1/2027.
    brk = flat_break_at(_et(2026, 12, 31, 16, 50), pcfg)
    assert brk is not None
    assert brk["kind"] == "holiday_closure_eve"
    # Toi Thu 1/4/2027 truoc Good Friday 2/4/2027.
    brk = flat_break_at(_et(2027, 4, 1, 16, 50), pcfg)
    assert brk is not None
    assert brk["kind"] == "holiday_closure_eve"


# ------------------------------------------------------- dong vi the
def test_friday_flat_closes_all_and_logs(tmp_path, monkeypatch):
    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    mt5 = FakeMT5([_raw_pos(555001), _raw_pos(555002, ptype=1)])
    send = _Send()
    outcomes = _run(mt5, _et(2026, 12, 11, 16, 50), send=send)
    assert [o["status"] for o in outcomes] == ["CLOSED", "CLOSED"]
    assert len(mt5.sent_orders) == 2
    for req in mt5.sent_orders:
        assert req["comment"] == "DiamondX10 CLOSE (rule 104)"
    assert {r["position"] for r in mt5.sent_orders} == {555001, 555002}
    text = log_path.read_text(encoding="utf-8")
    assert text.count("LONG-BREAK-FLAT") == 2
    assert "CLOSE" in text
    # Tin thong tin: 1 tin, khong nut, co ca 2 ticket.
    assert len(send.calls) == 1
    notice, markup = send.calls[0]
    assert markup is None
    assert "LONG-BREAK FLAT" in notice
    assert "#555001" in notice and "#555002" in notice


def test_outside_window_no_close():
    mt5 = FakeMT5([_raw_pos()])
    send = _Send()
    outcomes = _run(mt5, _et(2026, 12, 9, 16, 50), send=send)  # Thu Tu
    assert outcomes == []
    assert mt5.sent_orders == []
    assert send.calls == []


def test_no_positions_no_notice():
    mt5 = FakeMT5([])
    send = _Send()
    outcomes = _run(mt5, _et(2026, 12, 11, 16, 50), send=send)
    assert outcomes == []
    assert send.calls == []


def test_disabled_symbol_no_close():
    mt5 = FakeMT5([_raw_pos()])
    outcomes = _run(mt5, _et(2026, 12, 11, 16, 50), symbol="EURUSD")
    assert outcomes == []
    assert mt5.sent_orders == []


def test_close_failure_logged_and_never_raises(tmp_path, monkeypatch):
    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    mt5 = FakeMT5([_raw_pos()], order_send_retcode=10008)
    send = _Send()
    outcomes = _run(mt5, _et(2026, 12, 11, 16, 50), send=send)
    assert [o["status"] for o in outcomes] == ["FAILED"]
    assert "retcode=10008" in outcomes[0]["error"]
    text = log_path.read_text(encoding="utf-8")
    assert "LONG-BREAK-FLAT-FAILED" in text
    assert len(send.calls) == 1
    assert "FAILED to close" in send.calls[0][0]


def test_live_glue_closes_in_friday_window(tmp_path, monkeypatch):
    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    mt5 = FakeMT5([_raw_pos()])
    send = _Send()
    outcomes = live._run_long_break_flat(
        _cfg(), "xauusd", "XAUUSD", feed=None, mt5=mt5,
        account=mt5.account_info(), server="FTMO-Demo",
        manager="Yuling Pan", telegram=send,
        now=_et(2026, 12, 11, 16, 50))
    assert [o["status"] for o in outcomes] == ["CLOSED"]
    assert len(mt5.sent_orders) == 1
    assert len(send.calls) == 1
