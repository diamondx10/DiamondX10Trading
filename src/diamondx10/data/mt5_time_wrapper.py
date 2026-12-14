"""UtcNormalizingMT5 — server-wall epochs -> true UTC at the MT5 seam.

Phase D parity: the engine (signals, awake-window gate, D1
dating, review ages, market-closed tick check) works in TRUE
UTC epochs, matching the Dukascopy-validated backtest. Native
MetaTrader5 results carry server-wall epochs, so load_mt5 wraps
the native module in this proxy: range requests convert
UTC->server, result times (rates, tick, positions, deals)
convert server->UTC via data.server_time.ServerTimeConverter.
The bridge adapter applies the same conversions internally, so
both nodes present identical time semantics to the engine.

Everything not time-bearing delegates untouched via __getattr__
(constants, account_info, symbol_info, order paths, ...).
Injected test modules bypass load_mt5 and stay unwrapped.
"""
import time as _time
from datetime import datetime, timezone
from types import SimpleNamespace

from .server_time import ServerTimeConverter, to_utc_epoch

_TIME_FIELDS = ("time", "time_update")
_MSC_FIELDS = ("time_msc", "time_update_msc")


def _materialize(obj):
    """MT5 result -> SimpleNamespace of primitives (or None)."""
    if obj is None:
        return None
    if hasattr(obj, "_asdict"):
        raw = dict(obj._asdict())
    elif isinstance(obj, dict):
        raw = dict(obj)
    else:
        raw = {name: getattr(obj, name)
               for name in dir(obj) if not name.startswith("_")}
    out = {}
    for key, value in raw.items():
        if isinstance(value, (int, float, str, bool)) or value is None:
            out[str(key)] = value
    return SimpleNamespace(**out)


def _rate_row(rate):
    """One MT5 rate (numpy row / tuple / object) -> plain dict."""
    try:
        return {"time": int(rate["time"]), "open": float(rate["open"]),
                "high": float(rate["high"]), "low": float(rate["low"]),
                "close": float(rate["close"]),
                "tick_volume": float(rate.get("tick_volume") or 0.0),
                "spread": int(rate.get("spread") or 0),
                "real_volume": float(rate.get("real_volume") or 0.0)}
    except (TypeError, KeyError, IndexError, AttributeError):
        pass
    try:
        return {"time": int(rate.time), "open": float(rate.open),
                "high": float(rate.high), "low": float(rate.low),
                "close": float(rate.close),
                "tick_volume": float(getattr(rate, "tick_volume", 0.0)
                                     or 0.0),
                "spread": int(getattr(rate, "spread", 0) or 0),
                "real_volume": float(getattr(rate, "real_volume", 0.0)
                                     or 0.0)}
    except AttributeError:
        pass
    return {"time": int(rate[0]), "open": float(rate[1]),
            "high": float(rate[2]), "low": float(rate[3]),
            "close": float(rate[4]),
            "tick_volume": float(rate[5]) if len(rate) > 5 else 0.0,
            "spread": int(rate[6]) if len(rate) > 6 else 0,
            "real_volume": float(rate[7]) if len(rate) > 7 else 0.0}


class UtcNormalizingMT5:
    """MT5-shaped proxy presenting true-UTC times to the engine."""

    def __init__(self, mt5_module, converter=None, now_fn=None):
        object.__setattr__(self, "_mt5", mt5_module)
        object.__setattr__(self, "_converter",
                           converter or ServerTimeConverter())
        object.__setattr__(self, "_now_fn", now_fn or _time.time)

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_mt5"), name)

    @property
    def time_converter(self):
        return object.__getattribute__(self, "_converter")

    # --- helpers ---------------------------------------------------
    def _server_naive(self, value):
        """UTC epoch/datetime -> naive server-wall datetime (MT5 arg)."""
        utc_epoch = to_utc_epoch(value)
        if utc_epoch is None:
            return None
        server_epoch = self._converter.utc_to_server(utc_epoch)
        return datetime.fromtimestamp(server_epoch,
                                      tz=timezone.utc).replace(
                                          tzinfo=None)

    def _convert_rates(self, rates):
        if rates is None:
            return None
        rows = [_rate_row(r) for r in rates]
        if not rows:
            return []
        converted = self._converter.convert_rate_times(
            [r["time"] for r in rows])
        out = []
        for row, utc_time in zip(rows, converted):
            row = dict(row)
            row["time"] = utc_time
            out.append(SimpleNamespace(**row))
        return out

    def _convert_times(self, obj):
        if obj is None:
            return None
        for name in _TIME_FIELDS:
            value = getattr(obj, name, None)
            if isinstance(value, (int, float)) and value:
                setattr(obj, name, self._converter.server_to_utc(
                    int(value)))
        for name in _MSC_FIELDS:
            value = getattr(obj, name, None)
            if isinstance(value, (int, float)) and value:
                utc_s = self._converter.server_to_utc(int(value) // 1000)
                setattr(obj, name, utc_s * 1000 + int(value) % 1000)
        return obj

    def _calibrate_from_tick(self, raw_tick):
        raw_time = getattr(raw_tick, "time", None) \
            if raw_tick is not None else None
        if raw_time is not None:
            self._converter.calibrate(raw_time, self._now_fn())

    # --- converted surface -----------------------------------------
    def copy_rates_from_pos(self, symbol, timeframe, start_pos, count):
        return self._convert_rates(
            self._mt5.copy_rates_from_pos(symbol, timeframe,
                                          start_pos, count))

    def copy_rates_range(self, symbol, timeframe, date_from, date_to):
        return self._convert_rates(self._mt5.copy_rates_range(
            symbol, timeframe, self._server_naive(date_from),
            self._server_naive(date_to)))

    def symbol_info_tick(self, name):
        raw = self._mt5.symbol_info_tick(name)
        if raw is None:
            return None
        self._calibrate_from_tick(raw)
        return self._convert_times(_materialize(raw))

    def positions_get(self, *args, **kwargs):
        positions = self._mt5.positions_get(*args, **kwargs)
        if positions is None:
            return None
        return [self._convert_times(_materialize(p)) for p in positions]

    def history_deals_get(self, *args, **kwargs):
        args = list(args)
        for i in range(min(2, len(args))):
            if args[i] is not None:
                args[i] = self._server_naive(args[i])
        deals = self._mt5.history_deals_get(*args, **kwargs)
        if deals is None:
            return None
        return [self._convert_times(_materialize(d)) for d in deals]

    def order_send(self, request):
        return self._mt5.order_send(self._convert_request(request))

    def order_check(self, request):
        return self._mt5.order_check(self._convert_request(request))

    def _convert_request(self, request):
        # The engine never sets expiration (market deals only);
        # convert defensively so a future pending-order path
        # cannot silently send a UTC epoch as server time.
        if isinstance(request, dict) and request.get("expiration"):
            request = dict(request)
            request["expiration"] = self._converter.utc_to_server(
                to_utc_epoch(request["expiration"]))
        return request
