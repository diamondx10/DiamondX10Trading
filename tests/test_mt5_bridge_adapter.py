"""Phase A contract tests: MT5 bridge adapter + hardened whitelist.

A fake MetaTrader5 module sits behind the real rpyc whitelist
service (phone-ta/bridge_server.py); the engine-side adapter
(src/diamondx10/data/mt5_bridge_adapter.py) must present the exact
surface the engine consumes through load_mt5's injection point.
Also covers: auth (wrong secret refused), whitelist (no eval /
module access), unauthenticated calls refused, order_send request
round-trip, positions materialization into normalize_position,
MT5Feed + execution.place_demo_order end-to-end over the bridge,
load_mt5 env selection, and phone_ta parity on the new client.
"""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "phone-ta"))

import bridge_server  # noqa: E402
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter  # noqa: E402
from diamondx10.data.mt5_feed import MT5Feed, _rate_to_bar, load_mt5  # noqa: E402
from diamondx10.portfolio_review import normalize_position  # noqa: E402

SECRET = "test-bridge-secret"


class FakeMT5:
    TIMEFRAME_M1 = 1
    TIMEFRAME_M5 = 5
    TIMEFRAME_M15 = 15
    TIMEFRAME_M30 = 30
    TIMEFRAME_H1 = 16385
    TIMEFRAME_H4 = 16388
    TIMEFRAME_D1 = 16408
    TIMEFRAME_W1 = 32769
    TIMEFRAME_MN1 = 49153
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    TRADE_RETCODE_DONE = 10009
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 2

    def __init__(self):
        self.sent = []
        self.checked = []
        self._err = (0, "ok")
        self.shutdown_calls = 0

    def initialize(self, path=None, **kwargs):
        return True

    def terminal_info(self):
        return SimpleNamespace(connected=True, trade_allowed=True)

    def login(self, login, password=None, server=None):
        return int(login) == 123

    def shutdown(self):
        self.shutdown_calls += 1

    def last_error(self):
        return self._err

    def account_info(self):
        return SimpleNamespace(login=123, server="FTMO-Server",
                               balance=10000.0, equity=10010.0,
                               trade_mode=2, currency="USD")

    def symbol_info(self, name):
        if name != "XAUUSD":
            return None
        return SimpleNamespace(name=name, digits=2, point=0.01,
                               trade_contract_size=100.0)

    def symbol_select(self, name, enable=True):
        return name == "XAUUSD"

    def symbol_info_tick(self, name):
        return SimpleNamespace(bid=3800.5, ask=3800.8, time=1700000000)

    def copy_rates_from_pos(self, sym, tf, pos, n):
        base = 1700000000
        step = {15: 900, 16385: 3600, 16408: 86400}[tf]
        return [(base + i * step, 100.0 + i, 101.0 + i, 99.0 + i,
                 100.5 + i, 10, 2, 0) for i in range(n)]

    def copy_rates_range(self, sym, tf, dfrom, dto):
        import calendar
        start = calendar.timegm(dfrom.timetuple())
        end = calendar.timegm(dto.timetuple())
        step = {15: 900, 16385: 3600, 16408: 86400}[tf]
        out = []
        t = start - (start % step)
        while t < end:
            out.append((t, 100.0, 101.0, 99.0, 100.5, 5, 2, 0))
            t += step
        return out

    def order_check(self, req):
        self.checked.append(dict(req))
        return SimpleNamespace(retcode=0, comment="ok", margin=12.5)

    def order_send(self, req):
        self.sent.append(dict(req))
        return SimpleNamespace(retcode=10009, order=777, deal=888,
                               comment="done",
                               price=req.get("price", 0),
                               volume=req.get("volume", 0))

    def positions_get(self, symbol=None, group=None, ticket=None):
        return (SimpleNamespace(
            ticket=555, identifier=555, type=0, symbol="XAUUSD",
            price_open=3790.0, price_current=3800.5, volume=0.02,
            sl=3780.0, tp=3820.0, profit=21.0, time=1699990000,
            magic=20261126),)

    def history_deals_get(self, *args, **kwargs):
        return (SimpleNamespace(ticket=1, profit=10.0, swap=-0.5,
                                commission=-0.3),)


@pytest.fixture()
def bridge():
    fake = FakeMT5()
    server = bridge_server.make_server(mt5_module=fake, secret=SECRET,
                                       port=0)
    thread = threading.Thread(target=server.start, daemon=True)
    thread.start()
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            import socket
            with socket.create_connection(("127.0.0.1", server.port),
                                          timeout=0.2):
                break
        except OSError:
            time.sleep(0.05)
    yield fake, server.port
    server.close()


@pytest.fixture()
def adapter(bridge):
    _fake, port = bridge
    ad = MT5BridgeAdapter(port=port, secret=SECRET)
    yield ad
    ad.shutdown()


# ------------------------------------------------------------- auth
def test_wrong_secret_refused(bridge):
    _fake, port = bridge
    bad = MT5BridgeAdapter(port=port, secret="wrong-secret")
    with pytest.raises(ConnectionError):
        bad.initialize()


def test_unauthenticated_calls_refused(bridge):
    import rpyc
    _fake, port = bridge
    conn = rpyc.connect("127.0.0.1", port,
                        config={"allow_pickle": False})
    try:
        with pytest.raises(PermissionError):
            conn.root.copy_rates_from_pos("XAUUSD", 15, 0, 3)
        with pytest.raises(PermissionError):
            conn.root.order_send({"action": 1})
        assert conn.root.authenticate("nope") is False
        with pytest.raises(PermissionError):
            conn.root.account_info()
    finally:
        conn.close()


def test_whitelist_no_eval_or_module_access(bridge):
    import rpyc
    _fake, port = bridge
    conn = rpyc.connect("127.0.0.1", port,
                        config={"allow_pickle": False})
    try:
        assert conn.root.authenticate(SECRET) is True
        with pytest.raises(AttributeError):
            conn.root.eval("1+1")
        with pytest.raises(AttributeError):
            conn.root.modules
        with pytest.raises(AttributeError):
            conn.root.execute("import os")
    finally:
        conn.close()


def test_bridge_refuses_to_serve_without_secret(monkeypatch):
    monkeypatch.delenv("DX10_BRIDGE_SECRET", raising=False)
    monkeypatch.setattr(bridge_server, "_load_secret", lambda: "")
    with pytest.raises(SystemExit):
        bridge_server.make_server(mt5_module=FakeMT5(), secret="")


# --------------------------------------------------------- contract
def test_adapter_constants_from_bridge(adapter):
    assert adapter.TIMEFRAME_M15 == 15
    assert adapter.TIMEFRAME_H1 == 16385
    assert adapter.TRADE_RETCODE_DONE == 10009
    assert adapter.TRADE_ACTION_DEAL == 1


def test_adapter_account_and_symbol(adapter):
    acct = adapter.account_info()
    assert acct.login == 123
    assert acct.server == "FTMO-Server"
    assert acct.balance == 10000.0
    assert acct.trade_mode == 2
    assert adapter.symbol_info("XAUUSD").name == "XAUUSD"
    assert adapter.symbol_info("NOPE") is None
    assert adapter.symbol_select("XAUUSD", True) is True
    tick = adapter.symbol_info_tick("XAUUSD")
    assert tick.bid == 3800.5 and tick.ask == 3800.8


def test_adapter_login_and_last_error(adapter, bridge):
    fake, _port = bridge
    assert adapter.login(123, password="x", server="FTMO-Server")
    assert not adapter.login(999, password="x", server="FTMO-Server")
    fake._err = (4301, "fake failure")
    assert adapter.last_error() == (4301, "fake failure")


def test_adapter_rates_feed_rate_to_bar(adapter):
    rates = adapter.copy_rates_from_pos("XAUUSD", adapter.TIMEFRAME_M15,
                                        0, 3)
    assert len(rates) == 3
    bar = _rate_to_bar(rates[0], include_volume=True)
    # Phase D: fake serves server-wall epoch 1700000000 (Nov, EET
    # UTC+2); the adapter returns true UTC 1699992800.
    assert bar == {"time": 1699992800, "open": 100.0, "high": 101.0,
                   "low": 99.0, "close": 100.5, "volume": 10.0}


def test_adapter_order_send_round_trip(adapter, bridge):
    fake, _port = bridge
    request = {"action": 1, "symbol": "XAUUSD", "volume": 0.01,
               "type": 0, "price": 3800.5, "sl": 3790.0, "tp": 3820.0,
               "deviation": 20, "magic": 20261126, "comment": "t",
               "type_time": 0, "type_filling": 1, "position": 555}
    result = adapter.order_send(request)
    assert result.retcode == 10009
    assert result.order == 777
    assert fake.sent[-1] == request
    assert isinstance(fake.sent[-1]["position"], int)
    check = adapter.order_check(request)
    assert check.retcode == 0
    assert fake.checked[-1]["symbol"] == "XAUUSD"


def test_adapter_order_send_rejects_non_primitive(adapter):
    with pytest.raises(ValueError):
        adapter.order_send({"action": 1, "nested": {"a": 1}})


def test_bridge_diag_order_check(adapter, bridge):
    import json as _json
    # Task 036 diagnostic: variants run with dicts built
    # locally inside the bridge process; order_send variant
    # uses volume=0/price=0 (never fills on a real terminal).
    fake, _port = bridge
    raw = adapter._call("diag_order_check", "EURUSD")
    report = _json.loads(raw)
    assert report["A_engine_shaped"]["result"]["retcode"] == 0
    assert report["B_minimal"]["result"]["retcode"] == 0
    assert report["D_order_send_zero"]["result"]["retcode"] == 10009
    assert fake.sent[-1]["volume"] == 0.0
    assert fake.sent[-1]["price"] == 0.0
    assert report["ea_alive"] is False


class FakeMT5TradeBroken(FakeMT5):
    """Python trade API returns None (the -2 failure mode)."""

    def order_check(self, req):
        return None

    def order_send(self, req):
        return None

    def last_error(self):
        return (-2, "Unnamed arguments not allowed")


def test_ea_fallback_when_python_trade_api_broken(tmp_path):
    # DX10Exec EA path: bridge writes dx10_cmd.json, a fake EA
    # thread answers dx10_result.json. order_check/order_send
    # must return the EA result when the Python API gives None.
    import json as _json
    import os as _os
    ea_dir = tmp_path / "Files"
    ea_dir.mkdir()
    (ea_dir / "dx10_alive.txt").write_text("1", encoding="utf-8")
    seen = []

    def fake_ea():
        cmd_path = ea_dir / "dx10_cmd.json"
        deadline = time.time() + 20
        while time.time() < deadline:
            if cmd_path.exists():
                try:
                    cmd = _json.loads(
                        cmd_path.read_text(encoding="utf-8"))
                except ValueError:
                    time.sleep(0.05)
                    continue
                if seen and seen[-1] == cmd["id"]:
                    time.sleep(0.05)
                    continue
                seen.append(cmd["id"])
                result = {"id": cmd["id"], "retcode": 0,
                          "deal": 0, "order": 0,
                          "volume": cmd["volume"],
                          "price": cmd["price"], "margin": 12.5,
                          "margin_free": 9987.5,
                          "balance": 10000.0, "equity": 10000.0,
                          "comment": "ea ok"}
                if cmd["kind"] == "send":
                    result.update(retcode=10009, deal=888,
                                  order=777)
                (ea_dir / "dx10_result.json").write_text(
                    _json.dumps(result), encoding="utf-8")
            time.sleep(0.05)

    ea_thread = threading.Thread(target=fake_ea, daemon=True)
    ea_thread.start()
    fake = FakeMT5TradeBroken()
    server = bridge_server.make_server(
        mt5_module=fake, secret=SECRET, port=0,
        ea_files_dir=str(ea_dir))
    thread = threading.Thread(target=server.start, daemon=True)
    thread.start()
    ad = MT5BridgeAdapter(port=server.port, secret=SECRET)
    try:
        assert ad.initialize()
        request = {"action": 1, "symbol": "EURUSD", "volume": 0.01,
                   "type": 1, "price": 1.0765, "sl": 0.0, "tp": 0.0,
                   "deviation": 10, "magic": 20261216,
                   "comment": "t", "type_time": 0,
                   "type_filling": 1}
        check = ad.order_check(request)
        assert check.retcode == 0
        assert check.margin == 12.5
        sent = ad.order_send(request)
        assert sent.retcode == 10009
        assert sent.deal == 888
    finally:
        ad.shutdown()
        server.close()


def test_adapter_positions_materialize_for_engine(adapter):
    positions = adapter.positions_get(symbol="XAUUSD")
    assert len(positions) == 1
    normalized = normalize_position(positions[0])
    assert normalized["ticket"] == 555
    assert normalized["side"] == "BUY"
    assert normalized["entry"] == 3790.0
    assert normalized["volume"] == 0.02
    # Phase D: server-wall 1699990000 -> true UTC (EET, -2h).
    assert normalized["opened_epoch"] == 1699982800.0
    assert adapter.positions_get()[0].ticket == 555


def test_adapter_history_deals_both_call_shapes(adapter):
    by_position = adapter.history_deals_get(position=555)
    assert by_position[0].profit == 10.0
    by_range = adapter.history_deals_get(0, 1700000000)
    assert by_range[0].commission == -0.3


def test_initialize_retries_portable_until_terminal_ready(bridge,
                                                          monkeypatch):
    # Task 010 (2026-12-15): a cold-starting terminal misses
    # the package's 60s pipe wait; initialize must retry the
    # portable attempt instead of falling back to a bare call.
    fake, _port = bridge
    calls = []

    def flaky_initialize(path=None, **kwargs):
        calls.append((path, kwargs))
        if len(calls) < 3:
            fake._err = (-10003, "Pipe server didn't answer")
            return False
        fake._err = (0, "ok")
        return True

    monkeypatch.setattr(fake, "initialize", flaky_initialize)
    monkeypatch.setattr(bridge_server.time, "sleep",
                        lambda _s: None)
    import rpyc
    conn = rpyc.connect("127.0.0.1", _port,
                        config={"allow_pickle": False})
    try:
        assert conn.root.authenticate(SECRET) is True
        assert conn.root.initialize() is True
    finally:
        conn.close()
    assert len(calls) == 3
    assert all(kwargs.get("portable") is True
               for _path, kwargs in calls)
    assert all(path and path.endswith("terminal64.exe")
               for path, _kwargs in calls)


def test_concurrent_initialize_serializes_and_runs_once(bridge,
                                                          monkeypatch):
    # Task 013 (2026-12-15): bridge.log showed two initialize
    # retry loops interleaved (phone_ta TA loop + test-mt5).
    # Concurrent initialize() calls must serialize on the init
    # lock and the second caller must reuse the first success
    # instead of re-running MT5 attempts.
    fake, _port = bridge
    calls = []
    active = {"now": 0, "max": 0}
    guard = threading.Lock()

    def slow_initialize(path=None, **kwargs):
        with guard:
            calls.append((path, kwargs))
            active["now"] += 1
            active["max"] = max(active["max"], active["now"])
        time.sleep(0.2)
        with guard:
            active["now"] -= 1
        return True

    monkeypatch.setattr(fake, "initialize", slow_initialize)
    import rpyc
    results = []

    def call_initialize():
        conn = rpyc.connect("127.0.0.1", _port,
                            config={"allow_pickle": False})
        try:
            assert conn.root.authenticate(SECRET) is True
            results.append(conn.root.initialize())
        finally:
            conn.close()

    threads = [threading.Thread(target=call_initialize)
               for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert results == [True, True]
    assert active["max"] == 1
    assert len(calls) == 1


def test_adapter_shutdown_keeps_terminal(adapter, bridge):
    fake, _port = bridge
    adapter.initialize()
    adapter.shutdown()
    assert fake.shutdown_calls == 0  # terminal shared: never shut down
    # Adapter reconnects cleanly after a local shutdown.
    assert adapter.initialize() is True


# --------------------------------------------------- engine end-to-end
def test_mt5feed_over_bridge(adapter):
    feed = MT5Feed("XAUUSD", mt5_module=adapter)
    bars = feed.bars(5)
    assert len(bars) == 5
    assert bars[-1]["close"] == 104.5
    from datetime import datetime, timezone
    ranged = feed.bars_range(
        "M15", datetime(2024, 1, 1, tzinfo=timezone.utc),
        datetime(2024, 1, 3, tzinfo=timezone.utc))
    assert len(ranged) == 192
    assert ranged[0]["time"] == 1704067200
    assert ranged[0]["volume"] == 5.0


def test_execution_place_and_close_over_bridge(adapter, bridge,
                                               monkeypatch):
    import diamondx10.execution as execution
    monkeypatch.setattr(execution, "log_decision",
                        lambda *a, **k: None)
    cfg = {"mt5": {"demo_only": True, "broker": "ftmo",
                   "profiles": {"ftmo": {"allow_non_demo": True}}}}
    out = execution.place_demo_order(
        adapter, symbol="XAUUSD", action="BUY", volume=0.01,
        price=3800.5, sl=3790.0, tp=3820.0, desk="xauusd",
        manager="Yumi", cfg=cfg, account_info=adapter.account_info(),
        server="FTMO-Server")
    assert out["status"] == "SENT"
    assert out["retcode"] == 10009
    position = normalize_position(adapter.positions_get()[0])
    closed = execution.close_position(
        adapter, symbol="XAUUSD", position=position, desk="xauusd",
        manager="Yumi", cfg=cfg, account_info=adapter.account_info(),
        server="FTMO-Server")
    assert closed["status"] == "CLOSED"
    assert closed["pnl"] == pytest.approx(10.0 - 0.5 - 0.3)


# ------------------------------------------------------- load_mt5 seam
def test_load_mt5_bridge_env_selection(bridge, monkeypatch):
    _fake, port = bridge
    monkeypatch.setenv("DX10_MT5_BRIDGE", "1")
    monkeypatch.setenv("DX10_BRIDGE_SECRET", SECRET)
    monkeypatch.setenv("DX10_BRIDGE_PORT", str(port))
    mt5 = load_mt5()
    assert isinstance(mt5, MT5BridgeAdapter)
    assert mt5.initialize() is True
    mt5.shutdown()


def test_load_mt5_injected_module_wins(monkeypatch):
    monkeypatch.setenv("DX10_MT5_BRIDGE", "1")
    sentinel = object()
    assert load_mt5(sentinel) is sentinel


# ------------------------------------------------------ phone TA parity
def _phone_module():
    import phone_ta
    return phone_ta


def test_phone_ta_fetch_over_whitelist_bridge(bridge):
    phone = _phone_module()
    _fake, port = bridge
    cfg = {"mt5_symbol": "XAUUSD", "mt5_bridge_port": port,
           "bridge_secret": SECRET, "mt5_login": 123,
           "mt5_password": "x", "mt5_server": "FTMO-Server"}
    m15, h1 = phone._fetch_mt5_inner(cfg)
    assert len(m15) == 300 and len(h1) == 1200
    # First M15 bar: server epoch 1700000000 -> UTC via phone logic.
    expected = phone._mt5_server_to_utc(1700000000)
    assert m15[0][0] == expected
    assert m15[0][1:] == (100.0, 101.0, 99.0, 100.5)


def test_phone_ta_wrong_secret_fails_cleanly(bridge):
    phone = _phone_module()
    _fake, port = bridge
    cfg = {"mt5_symbol": "XAUUSD", "mt5_bridge_port": port,
           "bridge_secret": "wrong", "mt5_login": 123,
           "mt5_password": "x", "mt5_server": "FTMO-Server"}
    with pytest.raises(RuntimeError, match="bridge_secret"):
        phone._fetch_mt5_inner(cfg)


def test_phone_ta_missing_secret_fails_cleanly():
    phone = _phone_module()
    with pytest.raises(RuntimeError, match="bridge_secret"):
        phone._fetch_mt5_inner({"mt5_symbol": "XAUUSD"})
