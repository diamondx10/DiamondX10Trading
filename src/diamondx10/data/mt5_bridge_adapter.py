"""MT5BridgeAdapter — MetaTrader5-shaped client over the phone bridge.

Phase A of Android live parity: the engine talks to MT5 through one
injection point (load_mt5 in mt5_feed.py). On Windows that is the
native MetaTrader5 package; on Android (Termux) it is this adapter,
which forwards the same 14 functions over rpyc to the hardened
whitelist bridge (phone-ta/bridge_server.py) running next to the
Wine MT5 terminal.

Contract with the engine (mirrors the native package):
- Results are plain local objects (SimpleNamespace) materialized
  bridge-side; engine code reads them via getattr/_field/_rate_to_bar
  exactly as with native results.
- copy_rates_* returns a list of rate objects, or None on failure
  (native returns None + last_error()).
- order_send/order_check take a plain dict of primitives and return
  a result object or None.
- initialize(path=...) accepts and ignores the path (the bridge
  terminal is already chosen).
- shutdown() closes THIS process's bridge connection only; it never
  shuts the shared terminal down (other node processes keep working).
- Times are TRUE UTC epochs (Phase D): MT5 server-wall epochs
  convert server->UTC on every result (rates, tick, positions,
  deals) and range requests convert UTC->server, via
  data.server_time.ServerTimeConverter — identical semantics
  to the Windows native path (UtcNormalizingMT5) and to the
  Dukascopy-validated backtest. The bridge itself stays raw:
  conversion lives here, phone_ta.py converts its own dx_rates.

Retry policy: read-only calls reconnect once after a dropped
connection; order_send NEVER retries (a lost reply after execution
must not double-send) — it raises ConnectionError instead.
"""
import calendar
import json
import os
import threading
import time as _time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from .server_time import ServerTimeConverter

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 18812

# Native MT5 constant values, used until the bridge reports its own
# (the bridge-side values win after connect — identical in practice).
_FALLBACK_CONSTANTS = {
    "TIMEFRAME_M1": 1, "TIMEFRAME_M5": 5, "TIMEFRAME_M15": 15,
    "TIMEFRAME_M30": 30, "TIMEFRAME_H1": 16385, "TIMEFRAME_H4": 16388,
    "TIMEFRAME_D1": 16408, "TIMEFRAME_W1": 32769, "TIMEFRAME_MN1": 49153,
    "TRADE_ACTION_DEAL": 1, "TRADE_ACTION_PENDING": 5,
    "TRADE_ACTION_SLTP": 6, "TRADE_ACTION_MODIFY": 7,
    "TRADE_ACTION_REMOVE": 8,
    "ORDER_TYPE_BUY": 0, "ORDER_TYPE_SELL": 1,
    "ORDER_TYPE_BUY_LIMIT": 2, "ORDER_TYPE_SELL_LIMIT": 3,
    "ORDER_TYPE_BUY_STOP": 4, "ORDER_TYPE_SELL_STOP": 5,
    "ORDER_TIME_GTC": 0, "ORDER_TIME_DAY": 1, "ORDER_TIME_SPECIFIED": 2,
    "ORDER_FILLING_FOK": 0, "ORDER_FILLING_IOC": 1,
    "ORDER_FILLING_RETURN": 2,
    "TRADE_RETCODE_DONE": 10009, "TRADE_RETCODE_DONE_PARTIAL": 10010,
    "TRADE_RETCODE_PLACED": 10008,
    "ACCOUNT_TRADE_MODE_DEMO": 0, "ACCOUNT_TRADE_MODE_CONTEST": 1,
    "ACCOUNT_TRADE_MODE_REAL": 2,
    "POSITION_TYPE_BUY": 0, "POSITION_TYPE_SELL": 1,
}

# Calls safe to retry once after a reconnect (no broker side effect).
_RETRYABLE = frozenset({
    "initialize", "login", "last_error", "account_info", "symbol_info",
    "symbol_select", "symbol_info_tick", "copy_rates_from_pos",
    "copy_rates_range", "order_check", "positions_get",
    "history_deals_get", "constants", "terminal_info",
})

_TIME_FIELDS = ("time", "time_update")
_MSC_FIELDS = ("time_msc", "time_update_msc")


def _to_epoch(value):
    """datetime/int -> epoch seconds (server-wall epoch convention).

    Aware datetimes convert via timestamp(); naive datetimes are
    taken as server wall time (calendar.timegm), matching how the
    native package interprets naive range arguments.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return int(value.timestamp())
        return int(calendar.timegm(value.timetuple()))
    return int(value)


def _plain(data):
    """rpyc netref containers -> plain local dict/list/primitives.

    rpyc hands back dict/list proxies (netrefs) instead of
    by-value copies; walking them field-by-field costs one sync
    request per field. The bridge therefore sends bulk data as
    tuples (rates) and result objects as JSON strings — both
    cross by value in one transfer. The explicit walk remains
    for older bridges returning netref dicts/lists.
    """
    if isinstance(data, str) and data[:1] in ("{", "["):
        try:
            parsed = json.loads(data)
        except ValueError:
            return data
        if isinstance(parsed, (dict, list)):
            return parsed
        return data
    if data is None or isinstance(data, (int, float, str, bool)):
        return data
    if isinstance(data, dict):
        # Also covers rpyc dict netrefs: iterate keys + getitem
        # (attribute access like .items() is blocked server-side).
        return {str(k): _plain(data[k]) for k in list(data)}
    if isinstance(data, (list, tuple)):
        return [_plain(v) for v in data]
    # Other netref proxy: mapping-like if it iterates str keys.
    try:
        keys = list(data)
    except TypeError:
        return data
    if keys and all(isinstance(k, str) for k in keys):
        return {str(k): _plain(data[k]) for k in keys}
    return [_plain(v) for v in keys]


def _ns(data):
    """Bridge dict -> SimpleNamespace; None passes through."""
    data = _plain(data)
    if data is None:
        return None
    return SimpleNamespace(**data)


def _ns_list(data):
    data = _plain(data)
    if data is None:
        return None
    return [SimpleNamespace(**item) for item in data]


def _sanitize_request(request):
    if not isinstance(request, dict):
        raise ValueError("order request must be a dict")
    out = {}
    for key, value in request.items():
        if isinstance(value, bool) or isinstance(value, (int, float, str)):
            out[str(key)] = value
        else:
            raise ValueError(
                f"order request field {key!r} is not a primitive: "
                f"{type(value).__name__}")
    return out


class MT5BridgeAdapter:
    """MetaTrader5-shaped adapter backed by the phone rpyc bridge."""

    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, secret="",
                 connect_fn=None, converter=None, now_fn=None):
        self.host = str(host)
        self.port = int(port)
        self._secret = str(secret or "")
        self._connect_fn = connect_fn  # test seam: () -> rpyc conn
        self._conn = None
        self._lock = threading.Lock()
        self.time_converter = converter or ServerTimeConverter()
        self._now_fn = now_fn or _time.time
        for name, value in _FALLBACK_CONSTANTS.items():
            setattr(self, name, value)

    # --- Phase D time conversion (server-wall <-> true UTC) -----
    def _convert_times(self, obj):
        if obj is None:
            return None
        for name in _TIME_FIELDS:
            value = getattr(obj, name, None)
            if isinstance(value, (int, float)) and value:
                setattr(obj, name,
                        self.time_converter.server_to_utc(int(value)))
        for name in _MSC_FIELDS:
            value = getattr(obj, name, None)
            if isinstance(value, (int, float)) and value:
                utc_s = self.time_converter.server_to_utc(
                    int(value) // 1000)
                setattr(obj, name, utc_s * 1000 + int(value) % 1000)
        return obj

    def _convert_rates(self, rates):
        if rates is None:
            return None
        if not rates:
            return []
        converted = self.time_converter.convert_rate_times(
            [int(r.time) for r in rates])
        for rate, utc_time in zip(rates, converted):
            rate.time = utc_time
        return rates

    def _to_server_epoch(self, value):
        utc_epoch = _to_epoch(value)
        if utc_epoch is None:
            return None
        return self.time_converter.utc_to_server(utc_epoch)

    # --- connection ------------------------------------------------
    def _connect(self):
        if self._connect_fn is not None:
            conn = self._connect_fn()
        else:
            import rpyc
            conn = rpyc.connect(self.host, self.port,
                                config={"allow_pickle": False,
                                     # Bridge initialize can block
                                     # ~600s on a cold FEX terminal
                                     # (2026-12-15); 300s expired
                                     # first ("result expired").
                                     "sync_request_timeout": 900})
        root = conn.root
        if not root.authenticate(self._secret):
            try:
                conn.close()
            except Exception:  # noqa: BLE001 — auth failure path
                pass
            raise ConnectionError(
                "MT5 bridge: authentication failed (bridge_secret "
                "mismatch — check phone-ta/config.json bridge_secret "
                "matches the bridge)")
        self._conn = conn
        try:
            for name, value in _plain(root.constants()).items():
                setattr(self, str(name), int(value))
        except Exception:  # noqa: BLE001 — fallback constants suffice
            pass
        return conn

    def _ensure_conn(self):
        if self._conn is None:
            self._connect()
        return self._conn

    def _drop_conn(self):
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001 — dropping a dead conn
                pass

    def _call(self, name, *args, **kwargs):
        with self._lock:
            try:
                return getattr(self._ensure_conn().root, name)(
                    *args, **kwargs)
            except (EOFError, ConnectionError, OSError) as exc:
                self._drop_conn()
                if name not in _RETRYABLE:
                    raise ConnectionError(
                        f"MT5 bridge connection lost during {name} "
                        f"({exc}); not retried (order safety)") from exc
                return getattr(self._ensure_conn().root, name)(
                    *args, **kwargs)

    # --- the 14 engine functions -----------------------------------
    def initialize(self, path=None, **_kwargs):
        return bool(self._call("initialize", path))

    def login(self, login, password=None, server=None, **_kwargs):
        return bool(self._call("login", int(login),
                               str(password or ""), str(server or "")))

    def shutdown(self):
        with self._lock:
            self._drop_conn()
        return None

    def last_error(self):
        err = _plain(self._call("last_error"))
        try:
            return (int(err[0]), str(err[1]))
        except (TypeError, IndexError, ValueError):
            return (0, str(err))

    def account_info(self):
        return _ns(self._call("account_info"))

    def symbol_info(self, name):
        return _ns(self._call("symbol_info", str(name)))

    def symbol_select(self, name, enable=True):
        return bool(self._call("symbol_select", str(name), bool(enable)))

    def symbols_get(self):
        # Bridge returns (name, visible) pairs (Task 122fix2);
        # older bridges have no symbols_get and raise.
        raw = self._call("symbols_get")
        if raw is None:
            return None
        out = []
        for item in raw:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                out.append(SimpleNamespace(name=str(item[0]),
                                           visible=bool(item[1])))
            else:
                out.append(SimpleNamespace(
                    name=str(getattr(item, "name", item)),
                    visible=bool(getattr(item, "visible", False))))
        return out

    def symbol_info_tick(self, name):
        tick = _ns(self._call("symbol_info_tick", str(name)))
        if tick is not None:
            self.time_converter.calibrate(
                getattr(tick, "time", None), self._now_fn())
        return self._convert_times(tick)

    def terminal_info(self):
        return _ns(self._call("terminal_info"))

    def _rates_result(self, raw):
        """Bridge rates -> rate namespaces.

        Current bridge returns a tuple of tuples (by-value brine
        transfer; field order time/open/high/low/close/
        tick_volume/spread/real_volume). Older bridges returned a
        list of dicts (netref walk) — still accepted.
        """
        if raw is None:
            return None
        if isinstance(raw, tuple):
            return [SimpleNamespace(
                time=int(r[0]), open=float(r[1]), high=float(r[2]),
                low=float(r[3]), close=float(r[4]),
                tick_volume=float(r[5]) if len(r) > 5 else 0.0,
                spread=int(r[6]) if len(r) > 6 else 0,
                real_volume=float(r[7]) if len(r) > 7 else 0.0)
                for r in raw]
        return _ns_list(raw)

    def copy_rates_from_pos(self, symbol, timeframe, start_pos, count):
        return self._convert_rates(self._rates_result(self._call(
            "copy_rates_from_pos", str(symbol), int(timeframe),
            int(start_pos), int(count))))

    def copy_rates_range(self, symbol, timeframe, date_from, date_to):
        return self._convert_rates(self._rates_result(self._call(
            "copy_rates_range", str(symbol), int(timeframe),
            self._to_server_epoch(date_from),
            self._to_server_epoch(date_to))))

    def _convert_request(self, request):
        # Engine never sets expiration (market deals); convert
        # defensively so a UTC epoch can never reach MT5 raw.
        if isinstance(request, dict) and request.get("expiration"):
            request = dict(request)
            request["expiration"] = self.time_converter.utc_to_server(
                _to_epoch(request["expiration"]))
        return request

    def order_check(self, request):
        # Send the request as a JSON string (v139): the bridge
        # json.loads it into a plain local dict, so no
        # rpyc-marshalled dict object reaches MT5 (suspected
        # cause of last_error -2 'Unnamed arguments not
        # allowed' on order_check/order_send).
        return _ns(self._call(
            "order_check",
            json.dumps(_sanitize_request(
                self._convert_request(request)))))

    def order_send(self, request):
        return _ns(self._call(
            "order_send",
            json.dumps(_sanitize_request(
                self._convert_request(request)))))

    def positions_get(self, symbol=None, group=None, ticket=None):
        positions = _ns_list(self._call(
            "positions_get",
            None if symbol is None else str(symbol),
            None if group is None else str(group),
            None if ticket is None else int(ticket)))
        if positions is None:
            return None
        return [self._convert_times(p) for p in positions]

    def history_deals_get(self, date_from=None, date_to=None,
                          group=None, ticket=None, position=None):
        deals = _ns_list(self._call(
            "history_deals_get", self._to_server_epoch(date_from),
            self._to_server_epoch(date_to),
            None if group is None else str(group),
            None if ticket is None else int(ticket),
            None if position is None else int(position)))
        if deals is None:
            return None
        return [self._convert_times(d) for d in deals]


def _phone_config_secret():
    """bridge_secret from phone-ta/config.json (repo-relative)."""
    candidates = []
    env_path = os.environ.get("DX10_PHONE_CONFIG")
    if env_path:
        candidates.append(Path(env_path))
    repo_root = Path(__file__).resolve().parents[3]
    candidates.append(repo_root / "phone-ta" / "config.json")
    for cand in candidates:
        try:
            cfg = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        secret = str(cfg.get("bridge_secret") or "").strip()
        if secret:
            return secret
    return ""


def build_bridge_adapter_from_env():
    """Adapter from DX10_BRIDGE_HOST/PORT/SECRET env (Termux launcher)."""
    secret = (os.environ.get("DX10_BRIDGE_SECRET") or "").strip()
    if not secret:
        secret = _phone_config_secret()
    if not secret:
        raise ImportError(
            "DX10_MT5_BRIDGE is set but no bridge secret found "
            "(env DX10_BRIDGE_SECRET or bridge_secret in "
            "phone-ta/config.json). Run phone run.sh once to generate "
            "the secret, then retry.")
    return MT5BridgeAdapter(
        host=os.environ.get("DX10_BRIDGE_HOST", DEFAULT_HOST),
        port=int(os.environ.get("DX10_BRIDGE_PORT", DEFAULT_PORT)),
        secret=secret)
