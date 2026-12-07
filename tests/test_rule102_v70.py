"""Test muc 102 (v70) — dong log tin hieu live gon, khong dump dict.

Nguyen nhan: `generate_signals` nhung toan bo list `patterns` (moi mau
hinh tren 60 bar) vao dict tin hieu, va `live.py` + `__main__.py` in
NGUYEN dict do qua `tprint("term.live.signal", ...)` moi chu ky M15 —
log day dac chi tiet pattern. Fix: `signals.format_signal_line` chi
lay action + reason + tom tat ngan tu `pattern_summary`; 2 diem in
dung template cu `term.live.signal` voi chuoi da format.
Dung MT5 gia + feed gia, khong can terminal that, khong co lenh that.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions
from diamondx10.config import load_config
from diamondx10.live import process_symbol
from diamondx10.risk import DrawdownGuard
from diamondx10.signals import format_signal_line


def _pat(name, direction, strength=0.8):
    return {"name": name, "direction": direction, "strength": strength,
            "bar_index": 0, "time": 0,
            "detail": "doji: gia mo va gia dong gan bang nhau"}


def _sig(action="HOLD", reason="ADX 18.0 < 35", patterns=None,
         score=None):
    if patterns is None:
        # Cuong do chon de diem tong hop = -0.12 (dung vi du muc 102):
        # tang 5 x 0.4 = 2.0, giam 3 x 0.848 = 2.544 ->
        # (2.0 - 2.544) / 4.544 = -0.1197 -> -0.12.
        patterns = [_pat("hammer", "bullish", 0.4) for _ in range(5)]
        patterns += [_pat("shooting_star", "bearish", 0.848)
                     for _ in range(3)]
    if score is None:
        score = -0.12
    return {"desk": "xauusd", "strategy": "default", "action": action,
            "reason": reason, "levels": None, "size_scale": 1.0,
            "regime": "sideways", "patterns": patterns,
            "pattern_score": score, "context": {}, "htf_trend": None}


# --- format_signal_line: don vi --------------------------------------

def test_format_hold_with_patterns_is_one_short_line():
    line = format_signal_line(_sig())
    assert line == ("HOLD — ADX 18.0 < 35 | patterns: 5 mau hinh tang, "
                    "3 mau hinh giam (score -0.12)")
    assert "\n" not in line


def test_format_line_has_no_dict_repr_or_pattern_details():
    line = format_signal_line(_sig())
    assert "{" not in line and "}" not in line
    assert "'patterns'" not in line
    assert "bar_index" not in line
    assert "detail" not in line
    # Chi tiet pattern (mo ta tieng Viet khong dau trong patterns.py)
    # KHONG duoc lot vao dong log.
    assert "doji: gia mo va gia dong gan bang nhau" not in line
    assert "hammer" not in line
    assert "shooting_star" not in line


def test_format_empty_patterns():
    line = format_signal_line(
        _sig(patterns=[], score=0.0))
    assert line == ("HOLD — ADX 18.0 < 35 | patterns: khong co mau hinh "
                    "(score +0.00)")


def test_format_buy_case():
    line = format_signal_line(
        _sig(action="BUY", reason="RSI 59, SMA5 > SMA20",
             patterns=[_pat("bullish_engulfing", "bullish", 1.0)],
             score=1.0))
    assert line == ("BUY — RSI 59, SMA5 > SMA20 | patterns: "
                    "1 mau hinh tang (score +1.00)")


def test_format_missing_keys_never_raises():
    assert format_signal_line({}) == (
        "? | patterns: khong co mau hinh (score +0.00)")
    assert format_signal_line({"action": "SELL"}) == (
        "SELL | patterns: khong co mau hinh (score +0.00)")
    assert format_signal_line(None) == "None"
    # Pattern la / diem la van tra 1 dong, khong raise (dong log
    # khong duoc lam hong chu ky live).
    bad = _sig(patterns=[{"name": "???"}], score="la")
    line = format_signal_line(bad)
    assert line.startswith("HOLD — ADX 18.0 < 35 | patterns: ")
    assert "{" not in line


# --- Hoi quy: dong log live khong con dump dict -----------------------

class _FakeMT5:
    TIMEFRAME_M15 = 15
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 1

    def __init__(self):
        self.sent_orders = []

    def initialize(self, path=None):
        return True

    def login(self, login, password=None, server=None):
        return True

    def last_error(self):
        return (0, "ok")

    def symbol_info(self, symbol):
        return SimpleNamespace(name=symbol)

    def symbol_select(self, symbol, enable):
        return True

    def symbol_info_tick(self, symbol):
        # Khong co `time` -> gate thi truong dong (muc 69) bo qua
        # (fail-open), giong FakeMT5Live mac dinh o test_live.py.
        return SimpleNamespace(bid=103.0, ask=103.1)

    def account_info(self):
        return SimpleNamespace(trade_mode=0, server="Exness-MT5Trial7",
                               demo=True, balance=10000.0)

    def history_deals_get(self, *args, **kwargs):
        return []

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(request)
        return SimpleNamespace(retcode=10009, order=777001,
                               comment="Done")

    def shutdown(self):
        return True


class _FakeFeed:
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


def _flat_bars(n=60, close=103.2):
    return [{"time": 1700000000 + i * 900, "open": close,
             "high": close + 0.5, "low": close - 0.5, "close": close}
            for i in range(n)]


def _signal_lines(out):
    return [ln for ln in out.splitlines()
            if ln.startswith(("Signal:", "Tín hiệu:"))]


def test_live_signal_log_line_has_no_raw_dict(monkeypatch, tmp_path,
                                             capsys):
    """Hoi quy muc 102: chu ky live HOLD in dung 1 dong `Signal:`
    gon — khong dict repr, khong chi tiet pattern."""
    monkeypatch.setattr(decisions, "LOG",
                        tmp_path / "decisions-log.csv")
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")
    cfg = load_config()
    mt5 = _FakeMT5()
    feed = _FakeFeed(_flat_bars(), latest=103.2, mt5=mt5)
    guard = DrawdownGuard(10000, {"forex": 2500, "xauusd": 2500,
                                  "crypto": 2500, "us_securities": 2500},
                          max_drawdown_pct=10.0, desk_warning_pct=5.0)
    result = process_symbol(
        cfg, "forex", "EURUSD", feed=feed, mt5=mt5,
        account=mt5.account_info(), server="Exness-MT5Trial7",
        manager="Yuling Pan", guard=guard, positions=[], volume=0.01,
        per_symbol_cap=2500.0)
    assert result["status"] == "HELD"
    assert result["action"] == "HOLD"
    lines = _signal_lines(capsys.readouterr().out)
    assert len(lines) == 1
    line = lines[0]
    # Tien to dich theo config (Signal: / Tín hiệu:) — chi xet phan
    # sau tien to.
    body = line.split(": ", 1)[1]
    assert body.startswith("HOLD — ")
    assert "| patterns: " in body
    assert "(score " in body
    assert "{" not in line and "}" not in line
    assert "'patterns'" not in line
    assert "bar_index" not in line
    assert "detail" not in line
