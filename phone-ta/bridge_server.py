#!/usr/bin/env python
"""DX10 MT5 bridge server (Phase A — hardened whitelist service).

Runs under the WINDOWS Python inside the Wine prefix (next to MT5).
Serves a whitelisted rpyc service on 127.0.0.1:18812: ONLY the 15
MetaTrader5 functions the DiamondX10 engine uses (Phase D added
terminal_info for the listener AutoTrading gate), plus the two
phone-TA helpers (dx_account / dx_rates). Times stay RAW
server-wall epochs on the wire; clients convert (engine adapter
and phone_ta.py each own their server->UTC conversion). Every
call requires a
shared-secret authenticate() first; there is no eval / module access
(the old classic SlaveService is gone — it gave any local app full
code execution next to an order-capable MT5 session).

Secret resolution order (fail closed — no secret, no server):
  1. env DX10_BRIDGE_SECRET
  2. bridge_secret.txt next to this script (written by run.sh /
     install_bridge.sh from phone-ta/config.json)
  3. config.json next to this script or its parent (bridge_secret)

All MT5 results are materialized to plain dicts/lists server-side;
no rpyc netrefs leak to clients. MT5 calls are serialized with one
lock (single terminal, several client processes).
"""
import hmac
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import rpyc
from rpyc.utils.server import ThreadedServer

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 18812


def _blog(msg):
    try:
        with open(os.path.join(os.path.dirname(
                os.path.abspath(__file__)), "bridge.log"),
                "a", encoding="utf-8") as f:
            f.write(f"{datetime.now(timezone.utc).isoformat()} {msg}\n")
    except Exception:
        pass

# Constants the engine reads via getattr(mt5, NAME, fallback).
CONSTANT_NAMES = (
    "TIMEFRAME_M1", "TIMEFRAME_M5", "TIMEFRAME_M15", "TIMEFRAME_M30",
    "TIMEFRAME_H1", "TIMEFRAME_H4", "TIMEFRAME_D1", "TIMEFRAME_W1",
    "TIMEFRAME_MN1",
    "TRADE_ACTION_DEAL", "TRADE_ACTION_PENDING", "TRADE_ACTION_SLTP",
    "TRADE_ACTION_MODIFY", "TRADE_ACTION_REMOVE",
    "ORDER_TYPE_BUY", "ORDER_TYPE_SELL", "ORDER_TYPE_BUY_LIMIT",
    "ORDER_TYPE_SELL_LIMIT", "ORDER_TYPE_BUY_STOP", "ORDER_TYPE_SELL_STOP",
    "ORDER_TIME_GTC", "ORDER_TIME_DAY", "ORDER_TIME_SPECIFIED",
    "ORDER_FILLING_FOK", "ORDER_FILLING_IOC", "ORDER_FILLING_RETURN",
    "TRADE_RETCODE_DONE", "TRADE_RETCODE_DONE_PARTIAL",
    "TRADE_RETCODE_PLACED",
    "ACCOUNT_TRADE_MODE_DEMO", "ACCOUNT_TRADE_MODE_CONTEST",
    "ACCOUNT_TRADE_MODE_REAL",
    "POSITION_TYPE_BUY", "POSITION_TYPE_SELL",
)

_RATE_FIELDS = ("time", "open", "high", "low", "close",
                "tick_volume", "spread", "real_volume")

# Fields materialized for MT5 namedtuple results. MT5 results carry
# _asdict(); we keep only primitive values so rpyc sends by value.
_PRIMITIVES = (int, float, str, bool)


def _materialize_dict(obj):
    """MT5 result object -> plain dict of primitives (or None)."""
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
        if isinstance(value, _PRIMITIVES):
            out[str(key)] = value
        elif value is None:
            out[str(key)] = None
    return out


def _materialize(obj):
    """MT5 result object -> JSON string (or None).

    A JSON string crosses rpyc by value in one transfer; a dict
    crosses by reference and costs the client one sync request
    per field (Phase D profile). The adapter json.loads it.
    """
    out = _materialize_dict(obj)
    return None if out is None else json.dumps(out)


def _materialize_rates(rates):
    """copy_rates_* result -> tuple of rate tuples (or None).

    Tuples of primitives cross rpyc by value (brine) in one
    transfer; a list of dicts crosses by reference and costs the
    client one sync request per field (Phase D profile: a
    3,400-bar fetch took seconds). Field order: time, open, high,
    low, close, tick_volume, spread, real_volume — the adapter
    rebuilds rate objects client-side.
    """
    if rates is None:
        return None
    out = []
    for row in rates:
        try:
            out.append((
                int(row[0]), float(row[1]), float(row[2]),
                float(row[3]), float(row[4]),
                float(row[5]) if len(row) > 5 else 0.0,
                int(row[6]) if len(row) > 6 else 0,
                float(row[7]) if len(row) > 7 else 0.0,
            ))
        except (TypeError, IndexError, ValueError):
            out.append((
                int(row.time), float(row.open), float(row.high),
                float(row.low), float(row.close),
                float(getattr(row, "tick_volume", 0.0) or 0.0),
                int(getattr(row, "spread", 0) or 0),
                float(getattr(row, "real_volume", 0.0) or 0.0),
            ))
    return tuple(out)


def _sanitize_request(request):
    """Order request -> plain dict of primitives (MT5 wire shape).

    The request may arrive as an rpyc netref: iterate keys and use
    getitem (attribute access like .items() is blocked by the
    server protocol config).
    """
    if not isinstance(request, dict):
        raise ValueError("order request must be a dict")
    out = {}
    for key in list(request):
        value = request[key]
        if isinstance(value, bool) or isinstance(value, (int, float, str)):
            out[str(key)] = value
        else:
            raise ValueError(
                f"order request field {key!r} is not a primitive: "
                f"{type(value).__name__}")
    return out


def _epoch_to_naive(epoch):
    """Server-wall epoch seconds -> naive datetime (MT5 range args)."""
    return datetime.fromtimestamp(int(epoch), tz=timezone.utc).replace(
        tzinfo=None)


def make_service_class(mt5_module, secret, ea_files_dir=None):
    """Build the whitelisted rpyc service class bound to an MT5 module.

    mt5_module: the real MetaTrader5 package (or a fake in tests).
    secret: shared secret every connection must present first.
    ea_files_dir: MQL5/Files directory of the DX10Exec EA
    file-command fallback (None = resolve from terminal_info
    data_path at call time; tests pass a tmp dir).
    """
    if not secret:
        raise ValueError("bridge secret must not be empty")
    lock = threading.Lock()
    # 2026-12-15 Task 013: bridge.log showed two initialize
    # retry loops interleaved (attempt 1/3, 2/3 ... from two
    # callers at once -- the phone_ta TA loop and test-mt5).
    # _call serializes single MT5 calls, but the retry loop
    # released the lock between attempts, so two callers
    # alternated attempts against the same IPC pipe. A
    # dedicated init lock holds the whole retry loop, and a
    # shared initialized flag lets later callers return at
    # once instead of re-running attempts.
    init_lock = threading.Lock()
    init_state = {"initialized": False}

    class MT5BridgeService(rpyc.Service):
        _mt5 = mt5_module
        _secret = str(secret)
        _lock = lock
        _init_lock = init_lock
        _init_state = init_state
        _ea_files_dir = ea_files_dir

        # --- DX10Exec EA file-command fallback -------------------
        # The Python trade API returns -2 for order_check/
        # order_send under the FEX emulation stack (2026-12-16,
        # all pip versions/marshalling ruled out). The EA
        # executes natively in MQL5: bridge writes dx10_cmd.json
        # into MQL5/Files, EA answers dx10_result.json.
        def _ea_dir(self):
            if self._ea_files_dir:
                return self._ea_files_dir
            try:
                ti = self._call("terminal_info")
                base = getattr(ti, "data_path", "") or ""
            except Exception:  # noqa: BLE001
                base = ""
            if base:
                import os as _os
                return _os.path.join(base, "MQL5", "Files")
            return r"C:\Program Files\MetaTrader 5\MQL5\Files"

        def _ea_alive(self, ea_dir):
            import os as _os
            import time as _time
            try:
                mtime = _os.path.getmtime(
                    _os.path.join(ea_dir, "dx10_alive.txt"))
            except OSError:
                return False
            return (_time.time() - mtime) < 30

        def _ea_call(self, kind, request, timeout_s=25.0):
            """Run one EA command; return result dict or None."""
            import os as _os
            import time as _time
            import uuid as _uuid
            ea_dir = self._ea_dir()
            if not self._ea_alive(ea_dir):
                return None
            cmd_id = _uuid.uuid4().hex
            cmd = {
                "id": cmd_id, "kind": kind,
                "symbol": str(request.get("symbol") or ""),
                "volume": float(request.get("volume") or 0.0),
                "type": int(request.get("type") or 0),
                "price": float(request.get("price") or 0.0),
                "sl": float(request.get("sl") or 0.0),
                "tp": float(request.get("tp") or 0.0),
                "deviation": int(request.get("deviation") or 10),
                "magic": int(request.get("magic") or 0),
                "comment": str(request.get("comment") or ""),
                "position": int(request.get("position") or 0),
            }
            tmp = _os.path.join(ea_dir, "dx10_cmd.tmp")
            dst = _os.path.join(ea_dir, "dx10_cmd.json")
            res_path = _os.path.join(ea_dir, "dx10_result.json")
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(cmd))
                _os.replace(tmp, dst)
            except OSError:
                return None
            deadline = _time.time() + timeout_s
            while _time.time() < deadline:
                try:
                    with open(res_path, encoding="utf-8") as fh:
                        result = json.loads(fh.read())
                    if result.get("id") == cmd_id:
                        return result
                except (OSError, ValueError):
                    pass
                _time.sleep(0.2)
            return None

        def on_connect(self, conn):
            self._authed = False

        def _require_auth(self):
            if not getattr(self, "_authed", False):
                raise PermissionError(
                    "MT5 bridge: not authenticated (call authenticate "
                    "with the bridge secret first)")

        def _call(self, name, *args, **kwargs):
            self._require_auth()
            with self._lock:
                return getattr(self._mt5, name)(*args, **kwargs)

        # --- auth + constants -------------------------------------
        def exposed_authenticate(self, secret):
            ok = hmac.compare_digest(str(secret or ""), self._secret)
            self._authed = bool(ok)
            return bool(ok)

        def exposed_constants(self):
            self._require_auth()
            out = {}
            for name in CONSTANT_NAMES:
                value = getattr(self._mt5, name, None)
                if isinstance(value, int):
                    out[name] = int(value)
            return json.dumps(out)

        # --- the 14 engine functions ------------------------------
        def exposed_initialize(self, path=None):
            # Client-side paths are meaningless in the prefix;
            # always initialize against the bridge terminal.
            # Bare initialize() cannot find a /portable terminal
            # (no registry entry): real failure 2026-12-14,
            # (-10003, 'IPC initialize failed, MetaTrader 5 x64
            # not found'). Passing the path lets the MT5 package
            # launch the terminal itself when it is not running.
            # The terminal runs /portable from its install
            # dir: initialize must say so (portable=True) or
            # the package's IPC discovery looks in the AppData
            # data path and the handshake hangs until timeout
            # (2026-12-15: warm terminal, compiled, bridge
            # listening, initialize still timed out at 180s).
            # Generous timeout: FEX IPC is slow. 2026-12-15
            # 02:41 round: cold terminal launch + MQL compile
            # outlived the old 180s MT5 timeout and the client's
            # 300s rpyc sync timeout ("result expired"), and
            # bridge.log showed only the start line. Now: a
            # heartbeat thread logging every 30s while the call
            # blocks (so a hang is visible in bridge.log, not
            # silent), and exceptions logged instead of
            # swallowed by the rpyc layer.
            # 2026-12-15 Task 010: the portable attempt failed
            # after 104s with (-10003, "Pipe server didn't
            # answer in 60 sec") because the terminal was
            # still cold-starting (journal start segment came
            # ~2 min after the attempt began); the old bare
            # fallback then wasted 384s (-10005) and made the
            # journal log "terminal process already started"
            # twice. The package's internal pipe wait is 60s,
            # so one long call cannot outwait a cold start:
            # retry the portable attempt (3 x 180s, 20s
            # apart) so a later attempt lands after the
            # terminal is up and authorized. No bare attempt:
            # it cannot address a /portable terminal.
            with self._init_lock:
                if self._init_state["initialized"]:
                    try:
                        info = self._call("terminal_info")
                    except Exception:  # noqa: BLE001
                        info = None
                    if info is not None:
                        _blog("initialize: already initialized, "
                              "returning True")
                        return True
                    self._init_state["initialized"] = False
                stop = threading.Event()
                started = time.monotonic()

                def _heartbeat():
                    while not stop.wait(30):
                        _blog("initialize: still running "
                              f"{time.monotonic() - started:.0f}s")

                threading.Thread(target=_heartbeat,
                                 daemon=True).start()
                try:
                    for attempt in (1, 2, 3):
                        _blog(f"initialize: portable attempt "
                              f"{attempt}/3 start")
                        ok = self._call(
                            "initialize",
                            r"C:\Program Files\MetaTrader 5"
                            r"\terminal64.exe",
                            timeout=180000, portable=True)
                        _blog(f"initialize: portable attempt "
                              f"{attempt}/3 -> {ok} "
                              f"elapsed="
                              f"{time.monotonic() - started:.0f}s "
                              f"last_error={self._mt5.last_error()}")
                        if ok:
                            self._init_state["initialized"] = True
                            return True
                        if attempt < 3:
                            time.sleep(20)
                    return False
                except Exception as exc:  # noqa: BLE001 — log + reraise
                    _blog(f"initialize: raised {type(exc).__name__}: "
                          f"{exc} elapsed="
                          f"{time.monotonic() - started:.0f}s")
                    raise
                finally:
                    stop.set()

        def exposed_login(self, login, password="", server=""):
            ok = bool(self._call(
                "login", int(login), password=str(password or ""),
                server=str(server or "")))
            _blog(f"login {login}@{server} -> {ok} "
                  f"last_error={self._mt5.last_error()}")
            return ok

        def exposed_shutdown(self):
            self._call("shutdown")
            self._init_state["initialized"] = False
            return None

        def exposed_last_error(self):
            # Tuple, not list: lists cross rpyc by reference and
            # formatting the netref client-side hits the blocked
            # __format__ dunder (real failure 2026-12-14 masked
            # the true initialize error).
            err = self._call("last_error")
            try:
                return (int(err[0]), str(err[1]))
            except (TypeError, IndexError, ValueError):
                return (0, str(err))

        def exposed_account_info(self):
            return _materialize(self._call("account_info"))

        def exposed_symbol_info(self, name):
            return _materialize(self._call("symbol_info", str(name)))

        def exposed_symbol_select(self, name, enable=True):
            return bool(self._call("symbol_select", str(name),
                                   bool(enable)))

        def exposed_symbols_get(self):
            # (name, visible) pairs only: full SymbolInfo tuples
            # for every symbol are heavy over rpyc (Task 122fix2).
            syms = self._call("symbols_get")
            if not syms:
                return ()
            return tuple((str(s.name), bool(s.visible))
                         for s in syms)

        def exposed_symbol_info_tick(self, name):
            return _materialize(self._call("symbol_info_tick", str(name)))

        def exposed_terminal_info(self):
            return _materialize(self._call("terminal_info"))

        def exposed_copy_rates_from_pos(self, symbol, timeframe,
                                        start_pos, count):
            rates = self._call("copy_rates_from_pos", str(symbol),
                               int(timeframe), int(start_pos), int(count))
            return _materialize_rates(rates)

        def exposed_copy_rates_range(self, symbol, timeframe,
                                     date_from, date_to):
            rates = self._call("copy_rates_range", str(symbol),
                               int(timeframe), _epoch_to_naive(date_from),
                               _epoch_to_naive(date_to))
            return _materialize_rates(rates)

        def exposed_order_check(self, request):
            # Request may arrive as a JSON string (adapter sends
            # JSON since v139): json.loads builds a plain local
            # dict inside this process, so no rpyc-marshalled
            # object ever reaches MT5. Dict input stays accepted
            # for older adapters.
            if isinstance(request, str):
                request = json.loads(request)
            req = _sanitize_request(request)
            result = self._call("order_check", req)
            if result is not None:
                return _materialize(result)
            # Python trade API unusable (-2): DX10Exec EA path.
            ea = self._ea_call("check", req)
            return None if ea is None else json.dumps(ea)

        def exposed_order_send(self, request):
            if isinstance(request, str):
                request = json.loads(request)
            req = _sanitize_request(request)
            result = self._call("order_send", req)
            if result is not None:
                return _materialize(result)
            kind = "close" if int(req.get("position") or 0) \
                else "send"
            ea = self._ea_call(kind, req)
            return None if ea is None else json.dumps(ea)

        def exposed_diag_order_check(self, symbol="EURUSD"):
            """Diagnostic (Task 036): run order_check variants
            with dicts built locally in this process — same
            wineserver session as the working bridge — and
            return a JSON report. order_send is only called
            with volume=0/price=0 (guaranteed reject)."""
            symbol = str(symbol)
            report = {}
            try:
                import numpy as _np
                report["numpy"] = _np.__version__
            except Exception as exc:  # noqa: BLE001
                report["numpy"] = f"import failed: {exc}"
            report["mt5_version"] = str(
                getattr(self._mt5, "__version__", "?"))
            tick = self._call("symbol_info_tick", symbol)
            price = float(getattr(tick, "bid", 0.0) or 0.0)
            base = {
                "action": 1, "symbol": symbol, "volume": 0.01,
                "type": 1, "price": price, "deviation": 10,
                "magic": 20261216, "comment": "dx10 diag",
                "type_time": 0, "type_filling": 1,
            }

            def run(label, fn, req):
                result = self._call(fn, _sanitize_request(req))
                report[label] = {
                    "result": _materialize_dict(result),
                    "last_error": str(self._call("last_error")),
                }

            run("A_engine_shaped", "order_check",
                dict(base, sl=0.0, tp=0.0))
            run("B_minimal", "order_check", {
                "action": 1, "symbol": symbol, "volume": 0.01,
                "type": 1, "price": price})
            run("D_order_send_zero", "order_send",
                dict(base, volume=0.0, price=0.0, sl=0.0, tp=0.0))
            ea_dir = self._ea_dir()
            report["ea_dir"] = ea_dir
            report["ea_alive"] = self._ea_alive(ea_dir)
            try:
                import os as _os
                import time as _time
                report["ea_alive_age_s"] = round(
                    _time.time() - _os.path.getmtime(
                        _os.path.join(ea_dir, "dx10_alive.txt")), 1)
            except OSError as exc:
                report["ea_alive_age_s"] = f"err: {exc}"
            if report["ea_alive"]:
                report["ea_check"] = self._ea_call(
                    "check", dict(base, sl=0.0, tp=0.0))
            ti = self._call("terminal_info")
            report["trade_allowed"] = bool(
                getattr(ti, "trade_allowed", False))
            return json.dumps(report)

        def exposed_positions_get(self, symbol=None, group=None,
                                  ticket=None):
            kwargs = {}
            if symbol is not None:
                kwargs["symbol"] = str(symbol)
            if group is not None:
                kwargs["group"] = str(group)
            if ticket is not None:
                kwargs["ticket"] = int(ticket)
            positions = self._call("positions_get", **kwargs)
            if positions is None:
                return None
            return json.dumps(
                [_materialize_dict(p) for p in positions])

        def exposed_history_deals_get(self, date_from=None, date_to=None,
                                      group=None, ticket=None,
                                      position=None):
            if position is not None:
                deals = self._call("history_deals_get",
                                   position=int(position))
            elif ticket is not None:
                deals = self._call("history_deals_get", ticket=int(ticket))
            else:
                kwargs = {}
                if group is not None:
                    kwargs["group"] = str(group)
                deals = self._call(
                    "history_deals_get",
                    _epoch_to_naive(date_from or 0),
                    _epoch_to_naive(date_to or 0), **kwargs)
            if deals is None:
                return None
            return json.dumps([_materialize_dict(d) for d in deals])

        # --- phone-TA helpers (same shapes phone_ta.py already uses)
        def exposed_dx_account(self):
            self._require_auth()
            with self._lock:
                acct = self._mt5.account_info()
            if acct is None:
                return None
            return (int(acct.login), str(acct.server),
                    float(acct.balance), float(acct.equity))

        def exposed_dx_rates(self, symbol, timeframe, count):
            self._require_auth()
            with self._lock:
                rates = self._mt5.copy_rates_from_pos(
                    str(symbol), int(timeframe), 0, int(count))
            if rates is None:
                return None
            # Tuples cross rpyc by value in one transfer (lists
            # would cost a sync request per element client-side).
            out = []
            for row in rates:
                try:
                    out.append((int(row[0]), float(row[1]),
                                float(row[2]), float(row[3]),
                                float(row[4])))
                except (TypeError, IndexError, ValueError):
                    out.append((int(row.time), float(row.open),
                                float(row.high), float(row.low),
                                float(row.close)))
            return tuple(out)

    return MT5BridgeService


def _load_secret():
    """Shared secret: env, bridge_secret.txt, then config.json."""
    env_secret = (os.environ.get("DX10_BRIDGE_SECRET") or "").strip()
    if env_secret:
        return env_secret
    here = Path(__file__).resolve().parent
    secret_file = here / "bridge_secret.txt"
    try:
        text = secret_file.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        pass
    for cand in (here / "config.json", here.parent / "config.json"):
        try:
            cfg = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        secret = str(cfg.get("bridge_secret") or "").strip()
        if secret:
            return secret
    return ""


def serve(mt5_module=None, secret=None, host=BRIDGE_HOST,
          port=BRIDGE_PORT):
    """Start the bridge server (blocking). Returns the server object
    only in tests that run start() in a thread via make_server()."""
    server = make_server(mt5_module=mt5_module, secret=secret,
                         host=host, port=port)
    print(f"DX10 MT5 bridge (whitelist) listening on {host}:{port}",
          flush=True)
    server.start()
    return server


def make_server(mt5_module=None, secret=None, host=BRIDGE_HOST,
                port=BRIDGE_PORT, ea_files_dir=None):
    if mt5_module is None:
        import MetaTrader5 as mt5_module  # noqa: N813 — bridge-side only
    secret = secret if secret is not None else _load_secret()
    if not secret:
        raise SystemExit(
            "MT5 bridge: no bridge secret found (env DX10_BRIDGE_SECRET, "
            "bridge_secret.txt, or bridge_secret in config.json). "
            "Refusing to serve an unauthenticated order-capable bridge.")
    service = make_service_class(mt5_module, secret,
                                 ea_files_dir=ea_files_dir)
    return ThreadedServer(
        service, hostname=host, port=int(port), reuse_addr=True,
        protocol_config={"allow_pickle": False,
                         "allow_public_attrs": False,
                         "allow_all_attrs": False,
                         "allow_setattr": False,
                         "allow_delattr": False})


if __name__ == "__main__":
    serve(port=int(os.environ.get("DX10_BRIDGE_PORT", BRIDGE_PORT)))
