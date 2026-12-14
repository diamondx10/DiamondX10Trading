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
- Bar times pass through raw (server-wall epoch), identical to the
  Windows feed convention, so both nodes compute identical signals.

Retry policy: read-only calls reconnect once after a dropped
connection; order_send NEVER retries (a lost reply after execution
must not double-send) — it raises ConnectionError instead.
"""
import calendar
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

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
    "history_deals_get", "constants",
})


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

    rpyc may hand back dict/list proxies (netrefs) instead of
    by-value copies; dict(proxy) does not work on them, so walk the
    structure explicitly. Primitives pass through unchanged.
    """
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
                 connect_fn=None):
        self.host = str(host)
        self.port = int(port)
        self._secret = str(secret or "")
        self._connect_fn = connect_fn  # test seam: () -> rpyc conn
        self._conn = None
        self._lock = threading.Lock()
        for name, value in _FALLBACK_CONSTANTS.items():
            setattr(self, name, value)

    # --- connection ------------------------------------------------
    def _connect(self):
        if self._connect_fn is not None:
            conn = self._connect_fn()
        else:
            import rpyc
            conn = rpyc.connect(self.host, self.port,
                                config={"allow_pickle": False})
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

    def symbol_info_tick(self, name):
        return _ns(self._call("symbol_info_tick", str(name)))

    def copy_rates_from_pos(self, symbol, timeframe, start_pos, count):
        return _ns_list(self._call("copy_rates_from_pos", str(symbol),
                                   int(timeframe), int(start_pos),
                                   int(count)))

    def copy_rates_range(self, symbol, timeframe, date_from, date_to):
        return _ns_list(self._call("copy_rates_range", str(symbol),
                                   int(timeframe), _to_epoch(date_from),
                                   _to_epoch(date_to)))

    def order_check(self, request):
        return _ns(self._call("order_check",
                              _sanitize_request(request)))

    def order_send(self, request):
        return _ns(self._call("order_send", _sanitize_request(request)))

    def positions_get(self, symbol=None, group=None, ticket=None):
        return _ns_list(self._call(
            "positions_get",
            None if symbol is None else str(symbol),
            None if group is None else str(group),
            None if ticket is None else int(ticket)))

    def history_deals_get(self, date_from=None, date_to=None,
                          group=None, ticket=None, position=None):
        return _ns_list(self._call(
            "history_deals_get", _to_epoch(date_from), _to_epoch(date_to),
            None if group is None else str(group),
            None if ticket is None else int(ticket),
            None if position is None else int(position)))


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
