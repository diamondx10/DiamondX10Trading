"""MT5 server-time <-> true UTC conversion (Phase D parity).

MT5 rate/tick/position/deal times are SERVER-WALL epochs: the
epoch seconds of the broker server's wall clock read as if UTC.
FTMO (and Exness) servers run EET (UTC+2) / EEST (UTC+3) with EU
DST (last Sunday of March 01:00 UTC -> last Sunday of October
01:00 UTC). The Dukascopy-validated hunt/backtest semantics use
TRUE UTC bar times (the XA-AW1 awake-window gate was verified
against true UTC instants), so every MT5 result crossing into
the engine is converted server->UTC here, and every range
request is converted UTC->server. One convention everywhere:
live feed (native + bridge), history.db backfill, backtest.

Conversion rule: EET/EEST two-pass (mirrors phone_ta.py
_mt5_server_to_utc). A ServerTimeConverter additionally
calibrates against a fresh tick when one is available: if the
detected whole-hour offset differs from the rule offset (a
broker not on EET/EEST), the detected offset wins as a FIXED
offset and the mismatch is recorded (offset_source) so callers
can log it loudly. With no fresh tick the rule applies.
"""
import calendar
from datetime import datetime, timedelta, timezone
from functools import lru_cache

# Sanity bound for tick calibration: a tick whose raw server
# epoch is within this many seconds of (now + rule offset) is
# "fresh" and can calibrate the offset.
_FRESH_TICK_SECONDS = 900


@lru_cache(maxsize=64)
def _last_sunday(year, month):
    d = datetime(year, month, 28, tzinfo=timezone.utc)
    while d.month == month:
        d += timedelta(days=1)
    d -= timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


@lru_cache(maxsize=64)
def _dst_bounds(year):
    """(EEST start, EEST end) UTC datetimes for `year`."""
    return (_last_sunday(year, 3).replace(hour=1),
            _last_sunday(year, 10).replace(hour=1))


def server_offset_hours(utc_dt):
    """FTMO server offset: EET +2, EEST +3 (EU DST bounds)."""
    if utc_dt.tzinfo is None:
        utc_dt = utc_dt.replace(tzinfo=timezone.utc)
    start, end = _dst_bounds(utc_dt.year)
    return 3 if start <= utc_dt < end else 2


@lru_cache(maxsize=4096)
def _offset_at_day(day_number):
    """EET/EEST offset for a UTC day (epoch // 86400).

    Offset changes only at 01:00 UTC on two Sundays a year; a
    day-bucket cache makes per-rate conversion arithmetic-only
    (a live cycle converts ~3,800 rate times). The two boundary
    days are handled exactly: the cache key includes the hour
    bucket on those days via _offset_at_epoch below.
    """
    dt = datetime.fromtimestamp(day_number * 86400, tz=timezone.utc)
    start, end = _dst_bounds(dt.year)
    # Day containing a boundary: fall through to exact check by
    # returning a sentinel handled in _offset_at_epoch.
    if dt.date() in (start.date(), end.date()):
        return -1
    return 3 if start <= dt < end else 2


def _offset_at_epoch(epoch_seconds):
    epoch_seconds = int(epoch_seconds)
    offset = _offset_at_day(epoch_seconds // 86400)
    if offset >= 0:
        return offset
    dt = datetime.fromtimestamp(epoch_seconds, tz=timezone.utc)
    start, end = _dst_bounds(dt.year)
    return 3 if start <= dt < end else 2


def server_epoch_to_utc_epoch(epoch_seconds):
    """Server-wall epoch -> true UTC epoch (two-pass DST)."""
    epoch_seconds = int(epoch_seconds)
    utc = epoch_seconds - _offset_at_epoch(epoch_seconds) * 3600
    return epoch_seconds - _offset_at_epoch(utc) * 3600


def utc_epoch_to_server_epoch(epoch_seconds):
    """True UTC epoch -> server-wall epoch."""
    epoch_seconds = int(epoch_seconds)
    return epoch_seconds + _offset_at_epoch(epoch_seconds) * 3600


def to_utc_epoch(value):
    """datetime/int/float -> true UTC epoch seconds (or None).

    Aware datetimes convert via timestamp(); naive datetimes
    are taken as UTC wall time (the engine convention: naive
    range args are UTC — bars_range makes them aware first).
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return int(value.timestamp())
        return int(calendar.timegm(value.timetuple()))
    return int(value)


class ServerTimeConverter:
    """Stateful converter with tick calibration.

    Default: EET/EEST rule. calibrate(raw_tick_time, now_epoch)
    with a fresh tick detects the broker's whole-hour offset;
    when it disagrees with the rule the detected FIXED offset
    is used for every conversion (offset_source == "detected")
    — correct for non-DST brokers, and a loud signal in logs
    that the broker is not on the expected EET/EEST clock.
    """

    def __init__(self):
        self.fixed_offset_hours = None
        self.offset_source = "rule-eet-eest"
        self.calibrated = False

    def calibrate(self, raw_tick_time, now_epoch):
        """Detect offset from a raw (server-epoch) tick time.

        Returns True when calibration locked an offset (rule
        confirmed or fixed offset adopted). A stale tick (market
        closed) calibrates nothing and returns False.
        """
        if raw_tick_time is None:
            return False
        try:
            raw = float(raw_tick_time)
            now = float(now_epoch)
        except (TypeError, ValueError):
            return False
        rule_now = server_offset_hours(
            datetime.fromtimestamp(now, tz=timezone.utc))
        expected_raw = now + rule_now * 3600
        if abs(raw - expected_raw) <= _FRESH_TICK_SECONDS:
            self.calibrated = True
            return True  # rule confirmed by a fresh tick
        detected = round((raw - now) / 3600.0)
        if abs(raw - (now + detected * 3600)) <= _FRESH_TICK_SECONDS \
                and -12 <= detected <= 14:
            self.fixed_offset_hours = int(detected)
            self.offset_source = "detected-fixed"
            self.calibrated = True
            return True
        return False

    def offset_hours_at(self, utc_epoch):
        if self.fixed_offset_hours is not None:
            return self.fixed_offset_hours
        return server_offset_hours(
            datetime.fromtimestamp(int(utc_epoch), tz=timezone.utc))

    def server_to_utc(self, epoch_seconds):
        epoch_seconds = int(epoch_seconds)
        if self.fixed_offset_hours is not None:
            return epoch_seconds - self.fixed_offset_hours * 3600
        return server_epoch_to_utc_epoch(epoch_seconds)

    def utc_to_server(self, epoch_seconds):
        epoch_seconds = int(epoch_seconds)
        if self.fixed_offset_hours is not None:
            return epoch_seconds + self.fixed_offset_hours * 3600
        return utc_epoch_to_server_epoch(epoch_seconds)

    def convert_rate_times(self, times):
        """Server epochs -> UTC epochs for a sequential bar series.

        Two-pass conversion alone misplaces bars inside the
        fall-back repeated wall hour (03:00-03:59 occurs twice;
        both passes map to the second UTC hour, leaving a 1h gap
        then a repeat). Bars are sequential with a fixed UTC
        step, so resolve each bar against its predecessor: the
        expected UTC step derives from the raw step (repeat:
        raw step negative -> +3600; spring jump: raw step =
        step+3600 -> -3600), and the ±3600 candidate closest to
        prev+expected wins. Gaps > 2h (weekends) trust two-pass
        directly — DST transitions happen Sunday 01:00 UTC while
        gold is closed, so a >2h raw gap never straddles the
        ambiguous hour mid-series.
        """
        out = []
        prev_raw = None
        prev_utc = None
        for t in times:
            raw = int(t)
            utc = self.server_to_utc(raw)
            if prev_raw is not None:
                raw_step = raw - prev_raw
                if raw_step <= 7200:
                    if raw_step <= 0:
                        expected = raw_step + 3600
                    elif raw_step > 3600:
                        expected = raw_step - 3600
                    else:
                        expected = raw_step
                    target = prev_utc + expected
                    utc = min((utc - 3600, utc, utc + 3600),
                              key=lambda c: abs(c - target))
            out.append(utc)
            prev_raw = raw
            prev_utc = utc
        return out
