"""Test tang tham do PROBE-MR (muc 110, v127).

- Tin hieu hoi quy: RSI cuc tri + lech SMA20 theo ATR + loc ADX
  thap; TP ve duong trung binh.
- Lot co dinh 0.01: khong theo von, bo qua cong PTCB.
- Cong tham do: 1 vi the/symbol, tran 4 lenh/ngay, cooldown
  60 phut, blackout su kien.
- Von: desk tham do khong chia von cua desk chinh.
Dung MT5 + feed gia, khong can terminal that.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions
from diamondx10.config import load_config

EXAMPLE = str(Path(__file__).resolve().parents[1] / "config.example.yaml")


def load_example():
    return load_config(EXAMPLE)
from diamondx10.live import (process_symbol, resolve_live_capital,
                             _fixed_lot_for, _probe_guard)
from diamondx10.risk import DrawdownGuard
from diamondx10.strategies import build_strategy
from diamondx10.strategies.registry import validate_strategy_params

DESKS = {"forex": 1000, "xauusd": 10000, "crypto": 2500,
         "us_securities": 2500}


@pytest.fixture
def tmp_decisions(monkeypatch, tmp_path):
    log_path = tmp_path / "decisions-log.csv"
    state_path = tmp_path / "equity-state.json"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    return log_path, state_path


def make_guard():
    return DrawdownGuard(10000, DESKS, max_drawdown_pct=10.0,
                         desk_warning_pct=5.0)


def mr_drop_bars(n_flat=45, drop=0.0015, n_drop=7, start=1.1000):
    """Gia di ngang roi rot manh — RSI cuc thap, lech duoi SMA20."""
    closes = []
    c = start
    for i in range(n_flat):
        c = start + (0.0004 if i % 2 else -0.0004)
        closes.append(round(c, 5))
    for _ in range(n_drop):
        c -= drop
        closes.append(round(c, 5))
    # Bar time trong khung gio thuc: 2026-12-15 14:00 SGT = 06:00 UTC
    t0 = int(datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc).timestamp())
    return [{"time": t0 - (len(closes) - 1 - i) * 900,
             "open": cl, "high": cl + 0.0006, "low": cl - 0.0006,
             "close": cl} for i, cl in enumerate(closes)]


def mr_spike_bars():
    bars = mr_drop_bars()
    for b in bars:
        b["close"] = round(2 * 1.1000 - b["close"], 5)
        b["open"] = b["close"]
        b["high"] = b["close"] + 0.0006
        b["low"] = b["close"] - 0.0006
    return bars


class FakeMT5Probe:
    TIMEFRAME_M15 = 15
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 1

    def __init__(self, positions=(), deals=()):
        self.sent_orders = []
        self._positions = list(positions)
        self._deals = list(deals)

    def initialize(self, path=None):
        return True

    def login(self, login, password=None, server=None):
        return True

    def last_error(self):
        return (0, "ok")

    def account_info(self):
        return SimpleNamespace(login=987654321, server="FTMO-Server",
                               balance=10000.0, currency="USD",
                               trade_mode=1)

    def symbol_info(self, symbol):
        return SimpleNamespace(name=symbol)

    def symbol_select(self, symbol, enable=True):
        return True

    def symbol_info_tick(self, symbol):
        import time as _time
        return SimpleNamespace(time=int(_time.time()), bid=1.095,
                               ask=1.0952)

    def positions_get(self, symbol=None, ticket=None):
        return [p for p in self._positions
                if symbol is None or p.symbol == symbol]

    def history_deals_get(self, date_from, date_to):
        return list(self._deals)

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(request)
        return SimpleNamespace(retcode=10009, order=777002, comment="Done")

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


NOW = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)


def _call(cfg, mt5, feed, symbol="AUDUSD", **kwargs):
    kwargs.setdefault("now", NOW)
    return process_symbol(
        cfg, "forex", symbol, feed=feed, mt5=mt5,
        account=mt5.account_info(), server="FTMO-Server",
        manager="Yuling Pan", guard=make_guard(), positions=[],
        per_symbol_cap=1000.0, **kwargs)


# --- tin hieu hoi quy ---

def test_mr_signal_buy_on_extreme_drop():
    strat = build_strategy("forex", symbol="AUDUSD", cfg=load_example())
    action, reason, levels = strat.signal(mr_drop_bars())
    assert action == "BUY", reason
    assert levels["tp"] > levels["entry"] > levels["sl"]


def test_mr_signal_sell_on_extreme_spike():
    strat = build_strategy("forex", symbol="AUDUSD", cfg=load_example())
    action, reason, levels = strat.signal(mr_spike_bars())
    assert action == "SELL", reason
    assert levels["tp"] < levels["entry"] < levels["sl"]


def test_mr_adx_max_gate_holds():
    cfg = load_example()
    cfg["strategy"]["per_symbol"]["AUDUSD"] = dict(
        cfg["strategy"]["per_symbol"]["AUDUSD"], mr_adx_max=1)
    strat = build_strategy("forex", symbol="AUDUSD", cfg=cfg)
    action, reason, _ = strat.signal(mr_drop_bars())
    assert action == "HOLD"
    assert "mr_adx_max" in reason


def test_mr_tp_mean_wrong_side_returns_none():
    strat = build_strategy("forex", symbol="AUDUSD", cfg=load_example())
    action, _, levels = strat.signal(mr_drop_bars())
    assert action == "BUY"
    # Gia live da vuot duong trung binh: khong vao lenh nua.
    assert strat.levels_for_entry("BUY", levels["tp"] + 0.01,
                                  levels["atr"]) is None


def test_mr_params_validate():
    validate_strategy_params({"signal_mode": "mean_reversion",
                              "tp_mode": "mean", "mr_rsi_thr": 30})
    with pytest.raises(ValueError):
        validate_strategy_params({"signal_mode": "sideways"})
    with pytest.raises(ValueError):
        validate_strategy_params({"mr_dev_k": 99})


# --- lot co dinh + bo qua cong PTCB ---

def _verdict_store(tmp_path, direction, confidence, hours_ago=1):
    from diamondx10.synthesis import save_verdict
    created = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    store = tmp_path / "verdicts.json"
    save_verdict({"desk": "forex", "symbol": "AUDUSD",
                  "analyst": "Yuling Pan", "direction": direction,
                  "confidence": confidence, "drivers": ["test"],
                  "risks": [], "note": "test",
                  "created_utc": created.strftime(
                      "%Y-%m-%dT%H:%M:%SZ")},
                 store_path=store)
    return store


def test_probe_fixed_lot_and_fa_gate(tmp_decisions, tmp_path):
    cfg = load_example()
    cfg["mt5"]["broker"] = "ftmo"
    cfg["mt5"]["profiles"] = {"ftmo": {"allow_non_demo": True}}
    assert _fixed_lot_for(cfg, "AUDUSD") == 0.01
    assert _fixed_lot_for(cfg, "XAUUSD") is None
    mt5 = FakeMT5Probe()
    bars = mr_drop_bars()
    feed = FakeFeed(bars, latest=bars[-1]["close"], mt5=mt5)
    # Rule 112: verdict tuoi cung huong -> qua cong, lot co dinh
    store = _verdict_store(tmp_path, "buy", 0.65)
    result = _call(cfg, mt5, feed, verdict_store=store)
    assert result["status"] == "TRADED", result
    assert result["volume"] == 0.01
    assert len(mt5.sent_orders) == 1
    assert mt5.sent_orders[0]["volume"] == 0.01


def test_probe_fa_gate_pending_without_verdict(tmp_decisions):
    cfg = load_example()
    cfg["mt5"]["broker"] = "ftmo"
    cfg["mt5"]["profiles"] = {"ftmo": {"allow_non_demo": True}}
    mt5 = FakeMT5Probe()
    bars = mr_drop_bars()
    feed = FakeFeed(bars, latest=bars[-1]["close"], mt5=mt5)
    result = _call(cfg, mt5, feed)
    assert result["status"] == "BLOCKED-PROBE-FA-PENDING", result
    assert len(mt5.sent_orders) == 0


def test_probe_fa_gate_blocks_strong_conflict(tmp_decisions, tmp_path):
    cfg = load_example()
    cfg["mt5"]["broker"] = "ftmo"
    cfg["mt5"]["profiles"] = {"ftmo": {"allow_non_demo": True}}
    mt5 = FakeMT5Probe()
    bars = mr_drop_bars()
    feed = FakeFeed(bars, latest=bars[-1]["close"], mt5=mt5)
    store = _verdict_store(tmp_path, "sell", 0.85)
    result = _call(cfg, mt5, feed, verdict_store=store)
    assert result["status"] == "BLOCKED-PROBE-FA-CONFLICT", result
    assert len(mt5.sent_orders) == 0


# --- cong tham do ---

def test_probe_guard_open_position(tmp_decisions):
    cfg = load_example()
    pos = SimpleNamespace(symbol="AUDUSD", ticket=1)
    mt5 = FakeMT5Probe(positions=[pos])
    blocked = _probe_guard(cfg, mt5, "AUDUSD", NOW)
    assert blocked[0] == "BLOCKED-PROBE-OPEN"


def test_probe_guard_daily_cap():
    cfg = load_example()
    deals = [SimpleNamespace(symbol="AUDUSD", entry=0,
                             time=int(NOW.timestamp()) - 7200 - i * 60)
             for i in range(4)]
    mt5 = FakeMT5Probe(deals=deals)
    blocked = _probe_guard(cfg, mt5, "AUDUSD", NOW)
    assert blocked[0] == "BLOCKED-PROBE-DAILY-CAP"


def test_probe_guard_cooldown():
    cfg = load_example()
    deals = [SimpleNamespace(symbol="AUDUSD", entry=1,
                             time=int(NOW.timestamp()) - 600)]
    mt5 = FakeMT5Probe(deals=deals)
    blocked = _probe_guard(cfg, mt5, "AUDUSD", NOW)
    assert blocked[0] == "BLOCKED-PROBE-COOLDOWN"


def test_probe_guard_event_blackout(tmp_path):
    cfg = load_example()
    ev_file = tmp_path / "events-probe.json"
    ev_file.write_text(json.dumps([{
        "event": "US CPI", "currency": "USD", "impact": "medium",
        "epoch_utc": int(NOW.timestamp()) + 600}]), encoding="utf-8")
    cfg["risk"]["probe"]["event_blackout_file"] = str(ev_file)
    mt5 = FakeMT5Probe()
    blocked = _probe_guard(cfg, mt5, "AUDUSD", NOW)
    assert blocked[0] == "BLOCKED-PROBE-EVENT"
    # Su kien EUR khong chan AUDUSD.
    ev_file.write_text(json.dumps([{
        "event": "ECB", "currency": "EUR", "impact": "medium",
        "epoch_utc": int(NOW.timestamp()) + 600}]), encoding="utf-8")
    assert _probe_guard(cfg, mt5, "AUDUSD", NOW) is None


def test_probe_guard_daily_loss_cap():
    # Phu chot 2026-12-16: lo gop tang tham do cham -10 USD
    # trong ngay thi dung vao lenh probe moi.
    cfg = load_example()
    old = int(NOW.timestamp()) - 7200
    deals = [
        SimpleNamespace(symbol="EURUSD", entry=1, time=old,
                        profit=-6.0, swap=0.0, commission=-0.06),
        SimpleNamespace(symbol="AUDUSD", entry=1, time=old,
                        profit=-5.0, swap=0.0, commission=-0.06),
    ]
    mt5 = FakeMT5Probe(deals=deals)
    blocked = _probe_guard(cfg, mt5, "AUDUSD", NOW)
    assert blocked[0] == "BLOCKED-PROBE-LOSS-CAP"
    # Duoi tran: van qua cong.
    deals[1].profit = -2.0
    assert _probe_guard(cfg, mt5, "AUDUSD", NOW) is None


def test_probe_guard_intraday_flat():
    # TP/SL phan giai trong ngay: lenh AUDUSD (giu toi da 24
    # nen = 6h) luc 01:30 SGT se vuot moc phang 05:45 SGT.
    cfg = load_example()
    mt5 = FakeMT5Probe()
    late = datetime(2026, 12, 15, 17, 30, tzinfo=timezone.utc)
    blocked = _probe_guard(cfg, mt5, "AUDUSD", late)
    assert blocked[0] == "BLOCKED-PROBE-INTRADAY"
    # EURUSD giu toi da 12 nen = 3h -> thoat 04:30 SGT, qua cong.
    assert _probe_guard(cfg, mt5, "EURUSD", late) is None
    # Ban ngay (14:00 SGT) ca hai deu qua cong.
    assert _probe_guard(cfg, mt5, "AUDUSD", NOW) is None


def test_probe_open_position_blocks_cycle(tmp_decisions):
    cfg = load_example()
    pos = SimpleNamespace(symbol="AUDUSD", ticket=1)
    mt5 = FakeMT5Probe(positions=[pos])
    bars = mr_drop_bars()
    feed = FakeFeed(bars, latest=bars[-1]["close"], mt5=mt5)
    result = _call(cfg, mt5, feed)
    assert result["status"] == "BLOCKED-PROBE-OPEN"
    assert mt5.sent_orders == []


# --- von: desk tham do khong chia von ---

def test_probe_desk_does_not_split_capital():
    cfg = load_example()
    account = SimpleNamespace(balance=10000.0)
    total, caps = resolve_live_capital(cfg, account)
    assert total == 10000.0
    assert caps["xauusd"] == 10000.0
    assert caps["forex"] == 1000.0
