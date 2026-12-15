"""Phase B VM E2E: Android launcher observe mode over a fake bridge.

Real rpyc whitelist bridge (phone-ta/bridge_server.py) + fake MT5
behind it + real MT5BridgeAdapter + real MT5Feed + real live
cycle, configured by the launcher's own config generation.
Three cycles on synthetic bars: HOLD (flat), BUY (XA-AW1 trend),
BUY + open-position review. Asserts: zero order_send reaches the
bridge, would-be actions are logged, no Telegram recommendation
is sent, and the TA record is written (live engine = TA writer).
Plus rule-104 observe evaluation on a Friday flat window.
"""
import csv
import shutil
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "phone-ta"))

import bridge_server  # noqa: E402
import live_android  # noqa: E402
from diamondx10 import audit as audit_mod  # noqa: E402
from diamondx10 import decisions, killswitch, ta_sync  # noqa: E402
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter  # noqa: E402
from diamondx10.live import run_live_cycle  # noqa: E402
from diamondx10.long_break_flat import run_long_break_flat  # noqa: E402

SECRET = "e2e-fixture-secret"
END1 = int(datetime(2026, 12, 14, 5, 0, tzinfo=timezone.utc).timestamp())
END2 = END1 + 900


def _series(n, step_s, end, base, pattern, wick=0.15):
    closes, c = [], base
    for i in range(n):
        c += pattern[i % len(pattern)]
        closes.append(c)
    bars = []
    for i, cl in enumerate(closes):
        t = end - (n - 1 - i) * step_s
        op = cl - pattern[i % len(pattern)]
        bars.append((t, op, max(op, cl) + wick, min(op, cl) - wick,
                     cl, 10, 2, 0))
    return bars


class ScriptedMT5:
    """Fake MT5 behind the bridge; phase drives bars/positions."""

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
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1

    def __init__(self):
        self.phase = 0
        self.sent = []
        self.checked = []
        self._err = (0, "ok")
        self._flat = _series(400, 900, END1 - 900, 3800.0, (0.3, -0.3),
                             wick=1.5)
        self._trend = _series(500, 900, END2, 3600.0, (1.6, 1.6, -2.0))
        self._h1 = _series(300, 3600, END2, 3400.0, (6.0, 6.0, -7.0))
        self._d1 = _series(80, 86400, END2, 3200.0, (18.0, 18.0, -20.0))

    def _bars(self, tf):
        if tf == 15:
            if self.phase == 0:
                return self._flat
            end = END1 if self.phase == 1 else END2
            return [b for b in self._trend if b[0] <= end]
        if tf == 16385:
            return self._h1
        return self._d1

    def initialize(self, *args, **kwargs):
        return True

    def login(self, login, password=None, server=None):
        return int(login) == 987654321

    def shutdown(self):
        pass

    def last_error(self):
        return self._err

    def account_info(self):
        return SimpleNamespace(login=987654321, server="FTMO-Server",
                               balance=10000.0, equity=10000.0,
                               trade_mode=2, currency="USD")

    def symbol_info(self, name):
        if name != "XAUUSD":
            return None
        return SimpleNamespace(name=name, digits=2, point=0.01,
                               trade_contract_size=100.0)

    def symbol_select(self, name, enable=True):
        return name == "XAUUSD"

    def symbol_info_tick(self, name):
        bars = self._bars(15)
        close = bars[-1][4]
        return SimpleNamespace(bid=close, ask=close + 0.3,
                               time=int(time.time()) - 30)

    def copy_rates_from_pos(self, sym, tf, pos, n):
        bars = self._bars(tf)
        return bars[-n:] if n else bars

    def copy_rates_range(self, sym, tf, dfrom, dto):
        import calendar
        start = calendar.timegm(dfrom.timetuple())
        end = calendar.timegm(dto.timetuple())
        return [b for b in self._bars(tf) if start <= b[0] <= end]

    def order_check(self, req):
        self.checked.append(dict(req))
        return SimpleNamespace(retcode=0, comment="ok", margin=25.0)

    def order_send(self, req):
        self.sent.append(dict(req))
        return SimpleNamespace(retcode=10009, order=777, deal=888,
                               comment="done",
                               price=req.get("price", 0),
                               volume=req.get("volume", 0))

    def positions_get(self, symbol=None, group=None, ticket=None):
        if self.phase < 2:
            return ()
        bars = self._bars(15)
        close = bars[-1][4]
        return (SimpleNamespace(
            ticket=555, identifier=555, type=0, symbol="XAUUSD",
            price_open=3745.0, price_current=close, volume=0.02,
            sl=3735.0, tp=3785.0,
            profit=round((close - 3745.0) * 100 * 0.02, 2),
            time=END2 - 60 * 900, magic=20261126),)

    def history_deals_get(self, *args, **kwargs):
        return ()


@pytest.fixture
def bridge():
    fake = ScriptedMT5()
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


@pytest.fixture
def node(tmp_path, monkeypatch, bridge):
    """Launcher-generated config + observe env + tmp state paths."""
    fake, port = bridge
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy(REPO_ROOT / "config.example.yaml",
                root / "config.example.yaml")
    shutil.copy(REPO_ROOT / "quickstart.py", root / "quickstart.py")
    phone_cfg = {
        "mt5_login": "987654321",
        "mt5_password": "e2e-fixture-password",
        "mt5_server": "FTMO-Server",
        "telegram_bot_token": "e2e-fixture-token",
        "telegram_chat_id": "1234567890",
        "bridge_secret": SECRET,
        "github_token": "",
        "mt5_bridge_host": "127.0.0.1",
        "mt5_bridge_port": port,
    }
    qs = live_android._load_quickstart(root)
    cfg = live_android.generate_config(phone_cfg, repo_root=root,
                                       quickstart_mod=qs)
    env = live_android.build_child_env(phone_cfg, cfg, base_env={})
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("DX10_ARM_ORDERS", raising=False)
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)

    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")
    monkeypatch.setattr(killswitch, "KILL_SWITCH_FILE",
                        tmp_path / "kill-switch.json")
    monkeypatch.setattr(audit_mod, "AUDIT_LOG",
                        tmp_path / "audit-log.jsonl")
    ta_dir = tmp_path / "ta-sync"
    monkeypatch.setattr(ta_sync, "local_mirror_dir", lambda: ta_dir)

    adapter = MT5BridgeAdapter(port=port, secret=SECRET)
    ok, info, err = live_android.health_check(phone_cfg, cfg,
                                              adapter=adapter)
    assert ok, err
    assert info["via_flag"] is True  # FTMO allow_non_demo parity
    return {"fake": fake, "cfg": cfg, "adapter": adapter,
            "log_path": log_path, "ta_dir": ta_dir, "tmp": tmp_path}


def _log_rows(log_path):
    if not log_path.exists():
        return []
    with open(log_path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _actions(log_path):
    return [r["action"] for r in _log_rows(log_path)]


def _cycle(node, now, sends):
    def fake_telegram(text, reply_markup=None):
        sends.append((text, reply_markup))
        return True

    return run_live_cycle(
        node["cfg"], "xauusd", symbols=["XAUUSD"],
        mt5_module=node["adapter"], telegram=fake_telegram,
        volume=0.02, now=now, recommend_only=True,
        verdict_store=str(node["tmp"] / "fundamental-verdicts.json"),
        review_state_path=str(node["tmp"] / "review-state.json"),
        raw_post_state_path=str(node["tmp"] / "raw-post-state.json"))


def test_observe_e2e_three_cycles(node):
    fake = node["fake"]
    sends = []

    # Cycle 1 (flat): HOLD, no would-be order.
    fake.phase = 0
    s1 = _cycle(node, datetime(2026, 12, 14, 4, 50,
                               tzinfo=timezone.utc), sends)
    assert s1["results"][0]["status"] == "HELD"
    assert s1["n_observe"] == 0

    # Cycle 2 (XA-AW1 trend): BUY -> would-be pending, logged.
    fake.phase = 1
    s2 = _cycle(node, datetime(2026, 12, 14, 5, 5,
                               tzinfo=timezone.utc), sends)
    r2 = s2["results"][0]
    assert r2["status"] == "OBSERVE-RECOMMENDED", r2
    assert r2["action"] == "BUY"
    assert r2["would_be"]["volume"] == pytest.approx(0.02)
    assert s2["n_observe"] == 1
    assert s2["n_recommended"] == 0

    # Cycle 3 (trend + open position aged 60/72 bars): review WATCH.
    fake.phase = 2
    s3 = _cycle(node, datetime(2026, 12, 14, 5, 20,
                               tzinfo=timezone.utc), sends)
    assert s3["results"][0]["status"] == "OBSERVE-RECOMMENDED", \
        s3["results"][0]

    # Hard safety assertions across all cycles.
    assert fake.sent == [], "order_send must never reach the bridge"
    # The only Telegram sends allowed in observe are Format B raw
    # TA posts (the live engine is the TA writer): no keyboard, no
    # recommendation text, nothing tappable.
    assert all(markup is None for _t, markup in sends)
    assert sends, "Format B raw TA posts expected in observe"
    for text, _markup in sends:
        assert "TA M15" in text
        assert "Place order" not in text
        assert "pending" not in text.lower()
    actions = _actions(node["log_path"])
    assert actions.count("OBSERVE-WOULD-RECOMMEND") == 2
    assert "OBSERVE-ALERT-SUPPRESSED" in actions
    reviews = [r for r in _log_rows(node["log_path"])
               if r["action"] == "PORTFOLIO-REVIEW"]
    assert reviews and "WATCH" in reviews[-1]["reason"]
    assert "OBSERVE-WOULD-CLOSE-EARLY" not in actions
    # TA record written by the live engine (TA writer role).
    latest = node["ta_dir"] / "xauusd-latest.json"
    assert latest.exists()
    import json
    record = json.loads(latest.read_text(encoding="utf-8"))
    assert record["ta_signal"] == "BUY"
    # Observe: decision mirrors the observe status and no pending
    # order exists for anyone to tap.
    assert record["decision"] == "OBSERVE-RECOMMENDED"
    assert record["pending_order_id"] is None


def test_rule104_observe_evaluation_logged_not_executed(node):
    fake = node["fake"]
    fake.phase = 2
    sends = []

    def fake_send(text, reply_markup=None):
        sends.append(text)
        return True

    # Friday 2026-12-18 16:50 ET (21:50 UTC, EST): inside the
    # rule-104 flat window before the weekend break.
    now = datetime(2026, 12, 18, 21, 50, tzinfo=timezone.utc)
    outcomes = run_long_break_flat(
        node["cfg"], "xauusd", "XAUUSD", mt5=node["adapter"],
        manager="Yuling Pan", now=now, send=None,
        account_info=node["adapter"].account_info(),
        server="FTMO-Server")
    assert len(outcomes) == 1
    assert outcomes[0]["status"] == "OBSERVE-CLOSED"
    assert fake.sent == []
    actions = _actions(node["log_path"])
    assert "OBSERVE-WOULD-CLOSE" in actions
    assert "LONG-BREAK-FLAT-OBSERVE" in actions
    assert sends == []
