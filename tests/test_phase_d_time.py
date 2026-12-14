"""Phase D server-time parity tests.

MT5 bar/tick/position/deal times are server-wall epochs (FTMO
EET/EEST); the engine works in true UTC (Dukascopy-validated
backtest semantics). These tests pin the conversion at both MT5
seams (native UtcNormalizingMT5 + bridge adapter), the tick
calibration, the fall-back repeated hour, and the awake-gate
consequence: server-epoch bars through the tz gate diverge from
true-UTC bars at the sleep-window boundaries (audit §1), the
converted path does not.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from diamondx10.data.mt5_feed import MT5Feed, load_mt5  # noqa: E402
from diamondx10.data.mt5_time_wrapper import UtcNormalizingMT5  # noqa: E402
from diamondx10.data.server_time import (  # noqa: E402
    ServerTimeConverter, server_epoch_to_utc_epoch,
    server_offset_hours, utc_epoch_to_server_epoch)


def _epoch(y, m, d, h=0, mi=0):
    return int(datetime(y, m, d, h, mi,
                        tzinfo=timezone.utc).timestamp())


# ----------------------------------------------------------- rule
def test_offset_rule_winter_summer():
    assert server_offset_hours(datetime(2026, 1, 15,
                                        tzinfo=timezone.utc)) == 2
    assert server_offset_hours(datetime(2026, 7, 15,
                                        tzinfo=timezone.utc)) == 3


def test_roundtrip_both_directions():
    for utc in (_epoch(2026, 1, 15, 12), _epoch(2026, 7, 15, 12),
                _epoch(2026, 3, 29, 0, 30), _epoch(2026, 3, 29, 1, 30),
                _epoch(2026, 10, 25, 1, 30), _epoch(2026, 10, 25, 2, 30),
                _epoch(2024, 2, 29, 23, 45)):
        server = utc_epoch_to_server_epoch(utc)
        assert server_epoch_to_utc_epoch(server) == utc


def test_fall_back_ambiguous_single_epoch_resolves_second_pass():
    # UTC 00:30 on fall-back Sunday is wall 03:30 (first pass);
    # a single epoch cannot distinguish the passes and resolves
    # to the second pass (01:30 UTC). Bar SERIES use sequence
    # conversion (next test) and stay exact; single timestamps
    # (tick/position open) inside that one Sunday hour carry a
    # <=1h ambiguity — gold is closed then, documented in
    # server_time.py.
    server = utc_epoch_to_server_epoch(_epoch(2026, 10, 25, 0, 30))
    assert server == _epoch(2026, 10, 25, 3, 30)
    assert server_epoch_to_utc_epoch(server) == \
        _epoch(2026, 10, 25, 1, 30)


def test_spring_forward_gap():
    # EU spring 2026-03-29 01:00 UTC: wall 03:00 -> 04:00.
    # UTC 00:45 -> wall 02:45 (+2); UTC 01:00 -> wall 04:00 (+3).
    assert utc_epoch_to_server_epoch(_epoch(2026, 3, 29, 0, 45)) == \
        _epoch(2026, 3, 29, 2, 45)
    assert utc_epoch_to_server_epoch(_epoch(2026, 3, 29, 1, 0)) == \
        _epoch(2026, 3, 29, 4, 0)
    assert server_epoch_to_utc_epoch(_epoch(2026, 3, 29, 4, 0)) == \
        _epoch(2026, 3, 29, 1, 0)


def test_fall_back_repeated_hour_monotonic():
    # EU fall 2026-10-25 01:00 UTC: wall 04:00 -> 03:00; the wall
    # hour 03:00-03:59 repeats. A bar series across it must stay
    # monotonic and on the 900s grid after conversion.
    conv = ServerTimeConverter()
    server_times = [_epoch(2026, 10, 25, 2, 30), _epoch(2026, 10, 25, 2, 45),
                    _epoch(2026, 10, 25, 3, 0), _epoch(2026, 10, 25, 3, 15),
                    _epoch(2026, 10, 25, 3, 30), _epoch(2026, 10, 25, 3, 45),
                    _epoch(2026, 10, 25, 3, 0), _epoch(2026, 10, 25, 3, 15),
                    _epoch(2026, 10, 25, 3, 30), _epoch(2026, 10, 25, 3, 45),
                    _epoch(2026, 10, 25, 4, 0)]
    utc_times = conv.convert_rate_times(server_times)
    assert utc_times == sorted(utc_times)
    assert all(b - a == 900 for a, b in zip(utc_times, utc_times[1:]))
    assert utc_times[0] == _epoch(2026, 10, 24, 23, 30)
    assert utc_times[-1] == _epoch(2026, 10, 25, 2, 0)


# ----------------------------------------------------- calibration
def test_calibrate_rule_confirmed_by_fresh_tick():
    conv = ServerTimeConverter()
    now = _epoch(2026, 12, 14, 10, 0)
    raw_tick = now + 2 * 3600 + 30  # EET server wall, 30s old
    assert conv.calibrate(raw_tick, now) is True
    assert conv.offset_source == "rule-eet-eest"
    assert conv.server_to_utc(raw_tick) == now + 30


def test_calibrate_detects_non_eet_broker():
    conv = ServerTimeConverter()
    now = _epoch(2026, 12, 14, 10, 0)
    raw_tick = now + 60  # UTC+0 broker
    assert conv.calibrate(raw_tick, now) is True
    assert conv.offset_source == "detected-fixed"
    assert conv.fixed_offset_hours == 0
    assert conv.server_to_utc(now + 7200) == now + 7200
    assert conv.utc_to_server(now) == now


def test_calibrate_stale_tick_keeps_rule():
    conv = ServerTimeConverter()
    now = _epoch(2026, 12, 14, 10, 0)
    raw_tick = now - 3 * 86400  # weekend-stale tick
    assert conv.calibrate(raw_tick, now) is False
    assert conv.calibrated is False
    assert conv.server_to_utc(now + 7200) == now


# ------------------------------------------------ native wrapper
class FakeNativeMT5:
    TIMEFRAME_M15 = 15
    TRADE_RETCODE_DONE = 10009
    TRADE_ACTION_DEAL = 1

    def __init__(self):
        self.range_calls = []
        self.sent = []

    def initialize(self, *a, **k):
        return True

    def shutdown(self):
        return True

    def last_error(self):
        return (0, "ok")

    def account_info(self):
        return SimpleNamespace(login=123, server="FTMO-Server",
                               balance=10000.0, trade_mode=0)

    def terminal_info(self):
        return SimpleNamespace(trade_allowed=True, connected=True)

    def symbol_info(self, name):
        return SimpleNamespace(name=name, point=0.01, digits=2)

    def symbol_select(self, name, enable):
        return True

    def symbol_info_tick(self, name):
        # Server-wall epoch: 2026-12-14 12:00 wall = 10:00 UTC.
        return SimpleNamespace(
            bid=3800.5, ask=3800.8, last=3800.6, volume=1.0,
            time=_epoch(2026, 12, 14, 12, 0),
            time_msc=_epoch(2026, 12, 14, 12, 0) * 1000 + 250)

    def copy_rates_from_pos(self, symbol, tf, start, count):
        base = _epoch(2026, 12, 14, 12, 0)  # server wall
        return [SimpleNamespace(
            time=base + i * 900, open=100.0 + i, high=101.0 + i,
            low=99.0 + i, close=100.5 + i, tick_volume=10.0,
            spread=2, real_volume=0.0) for i in range(count)]

    def copy_rates_range(self, symbol, tf, dfrom, dto):
        self.range_calls.append((dfrom, dto))
        return self.copy_rates_from_pos(symbol, tf, 0, 2)

    def positions_get(self, *a, **k):
        return (SimpleNamespace(
            ticket=555, symbol="XAUUSD", type=0, volume=0.02,
            price_open=3790.0, sl=3780.0, tp=3820.0, profit=21.0,
            time=_epoch(2026, 12, 14, 11, 0), magic=20261126),)

    def history_deals_get(self, *a, **k):
        self.range_calls.append(a)
        return (SimpleNamespace(
            ticket=9001, order=555, position_id=555, symbol="XAUUSD",
            type=1, entry=1, volume=0.02, price=3795.0, profit=10.0,
            swap=0.0, commission=-0.3,
            time=_epoch(2026, 12, 14, 11, 30)),)

    def order_send(self, request):
        self.sent.append(request)
        return SimpleNamespace(retcode=10009, order=777, deal=888,
                               price=3800.5, volume=0.01, comment="Done")

    def order_check(self, request):
        return SimpleNamespace(retcode=0)


@pytest.fixture
def wrapped():
    fake = FakeNativeMT5()
    now = _epoch(2026, 12, 14, 10, 0) + 30
    return UtcNormalizingMT5(fake, now_fn=lambda: now), fake


def test_wrapper_converts_rates_tick_positions_deals(wrapped):
    mt5, _fake = wrapped
    rates = mt5.copy_rates_from_pos("XAUUSD", 15, 0, 3)
    assert [r.time for r in rates] == [
        _epoch(2026, 12, 14, 10, 0), _epoch(2026, 12, 14, 10, 15),
        _epoch(2026, 12, 14, 10, 30)]
    tick = mt5.symbol_info_tick("XAUUSD")
    assert tick.time == _epoch(2026, 12, 14, 10, 0)
    assert tick.time_msc == _epoch(2026, 12, 14, 10, 0) * 1000 + 250
    assert mt5.time_converter.calibrated is True
    pos = mt5.positions_get()[0]
    assert pos.time == _epoch(2026, 12, 14, 9, 0)
    deal = mt5.history_deals_get(0, _epoch(2026, 12, 14, 10, 0))[0]
    assert deal.time == _epoch(2026, 12, 14, 9, 30)


def test_wrapper_range_args_become_server_wall(wrapped):
    mt5, fake = wrapped
    mt5.copy_rates_range("XAUUSD", 15,
                         datetime(2026, 12, 14, 8, 0,
                                  tzinfo=timezone.utc),
                         datetime(2026, 12, 14, 10, 0,
                                  tzinfo=timezone.utc))
    dfrom, dto = fake.range_calls[-1]
    assert (dfrom.hour, dto.hour) == (10, 12)  # +2h EET wall
    assert dfrom.tzinfo is None and dto.tzinfo is None
    mt5.history_deals_get(0, _epoch(2026, 12, 14, 10, 0))
    args = fake.range_calls[-1]
    assert args[1].hour == 12


def test_wrapper_passthrough_and_constants(wrapped):
    mt5, fake = wrapped
    assert mt5.TIMEFRAME_M15 == 15
    assert mt5.terminal_info().trade_allowed is True
    assert mt5.account_info().login == 123
    result = mt5.order_send({"action": 1, "symbol": "XAUUSD",
                             "expiration": _epoch(2026, 12, 14, 10, 0)})
    assert result.retcode == 10009
    assert fake.sent[-1]["expiration"] == _epoch(2026, 12, 14, 12, 0)


def test_load_mt5_wraps_native_only(monkeypatch):
    fake = FakeNativeMT5()
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    monkeypatch.delenv("DX10_MT5_BRIDGE", raising=False)
    loaded = load_mt5()
    assert isinstance(loaded, UtcNormalizingMT5)
    assert load_mt5(fake) is fake  # injected test module unwrapped


# ------------------------------------------------- feed invariant
class _FeedFake(FakeNativeMT5):
    def __init__(self, tick_time):
        super().__init__()
        self._tick_time = tick_time

    def symbol_info_tick(self, name):
        return SimpleNamespace(bid=3800.5, ask=3800.8,
                               time=self._tick_time)


def test_feed_rejects_future_tick_after_conversion():
    import time as time_mod

    fake = _FeedFake(int(time_mod.time()) + 10000)
    with pytest.raises(ConnectionError, match="tuong lai"):
        MT5Feed("XAUUSD", mt5_module=fake)


def test_feed_accepts_stale_tick():
    import time as time_mod

    fake = _FeedFake(int(time_mod.time()) - 3 * 86400)
    feed = MT5Feed("XAUUSD", mt5_module=fake)
    assert feed.symbol == "XAUUSD"


# ------------------------------------------- awake-gate consequence
def test_awake_gate_legacy_server_epochs_diverge():
    """Audit §1 quantified at the gate: raw server-epoch bar times
    let sleep-window entries through and block awake ones; the
    converted (true UTC) times match the hunt gate exactly."""
    from diamondx10.config import load_config
    from diamondx10.strategies import build_strategy
    from diamondx10.strategies.soft_rules import apply_soft_rules

    # Live config explicitly: the snapshot's local config.yaml is
    # a stale pre-AW1 copy and must not drive this assertion.
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    strat = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    awake_rules = [r for r in strat.soft_rules
                   if "awake" in r["name"]]
    assert len(awake_rules) == 2

    def gate_passes(bar_time_epoch):
        ctx = {"bar_time": bar_time_epoch, "symbol": "XAUUSD"}
        action, _scale, _applied, block_reason = apply_soft_rules(
            awake_rules, "BUY", ctx)
        return action == "BUY" and block_reason is None

    # True UTC instants at the awake boundaries (winter).
    cases = {
        # 03:45 UTC = 11:45 SGT (sleep) -> gate must BLOCK
        _epoch(2026, 12, 14, 3, 45): False,
        # 04:15 UTC = 12:15 SGT (awake start) -> PASS
        _epoch(2026, 12, 14, 4, 15): True,
        # 15:45 UTC = 23:45 SGT / 10:45 ET -> PASS
        _epoch(2026, 12, 14, 15, 45): True,
        # 16:15 UTC = 00:15 SGT / 11:15 ET -> PASS (ET < 12:00)
        _epoch(2026, 12, 14, 16, 15): True,
        # 17:15 UTC = 01:15 SGT / 12:15 ET (sleep) -> BLOCK
        _epoch(2026, 12, 14, 17, 15): False,
    }
    legacy_divergences = 0
    for utc_epoch, expected in cases.items():
        assert gate_passes(utc_epoch) is expected, utc_epoch
        server_epoch = utc_epoch_to_server_epoch(utc_epoch)
        if gate_passes(server_epoch) is not expected:
            legacy_divergences += 1
    # Legacy (raw server epochs into the gate) diverges on the
    # boundary cases: sleep entries pass, awake entries block.
    assert legacy_divergences >= 2
