"""Phase B launcher tests: config parity, health gate, watchdog,
mode-switch writer exclusivity."""
import json
import os
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "phone-ta"))

import live_android  # noqa: E402
import node_mode  # noqa: E402
import phone_ta  # noqa: E402
from diamondx10.config import load_config  # noqa: E402

PHONE_CFG = {
    "mt5_login": "987654321",
    "mt5_password": "fixture-password-not-real",
    "mt5_server": "FTMO-Server",
    "telegram_bot_token": "fixture-token-not-real",
    "telegram_chat_id": "1234567890",
    "bridge_secret": "fixture-secret-not-real",
    "github_token": "fixture-github-not-real",
    "mt5_bridge_host": "127.0.0.1",
    "mt5_bridge_port": 18812,
}
SECRETS = [PHONE_CFG["mt5_password"], PHONE_CFG["telegram_bot_token"],
           PHONE_CFG["bridge_secret"], PHONE_CFG["github_token"]]


def _tmp_repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy(REPO_ROOT / "config.example.yaml",
                root / "config.example.yaml")
    shutil.copy(REPO_ROOT / "quickstart.py", root / "quickstart.py")
    return root


# ---------------------------------------------------------- config parity
def test_generate_config_matches_quickstart(tmp_path):
    root = _tmp_repo(tmp_path)
    qs = live_android._load_quickstart(root)
    cfg = live_android.generate_config(dict(PHONE_CFG), repo_root=root,
                                       quickstart_mod=qs)
    generated = (root / "config.yaml").read_text(encoding="utf-8")

    # Same inputs through quickstart._write_config directly.
    (root / "config.yaml").unlink()
    qs.ROOT = root
    qs._write_config(
        "FTMO-Server", 987654321, telegram_enabled=True,
        telegram_chat_id="1234567890", terminal_path=None,
        language=None,
        profiles={"ftmo": {"login": 987654321,
                           "server": "FTMO-Server"}},
        broker_id="ftmo")
    direct = (root / "config.yaml").read_text(encoding="utf-8")
    assert generated == direct

    # Secrets never land in config.yaml; identity fields do.
    for secret in SECRETS:
        assert secret not in generated
    assert cfg["mt5"]["login"] == 987654321
    assert cfg["mt5"]["server"] == "FTMO-Server"
    assert cfg["mt5"]["broker"] == "ftmo"
    assert cfg["mt5"]["profiles"]["ftmo"]["allow_non_demo"] is True
    assert cfg["telegram"]["enabled"] is True
    assert cfg["telegram"]["chat_id"] == "1234567890"
    assert cfg["android_live"]["arm_orders"] is False


def test_generate_config_preserves_existing_profile_flag(tmp_path):
    root = _tmp_repo(tmp_path)
    qs = live_android._load_quickstart(root)
    # Operator previously disabled allow_non_demo for ftmo.
    existing = (root / "config.example.yaml").read_text(
        encoding="utf-8").replace(
            "allow_non_demo: true", "allow_non_demo: false")
    (root / "config.yaml").write_text(existing, encoding="utf-8")
    cfg = live_android.generate_config(dict(PHONE_CFG), repo_root=root,
                                       quickstart_mod=qs)
    assert cfg["mt5"]["profiles"]["ftmo"]["allow_non_demo"] is False


def test_load_phone_config_rejects_missing_and_tightens_perms(tmp_path):
    path = tmp_path / "config.json"
    bad = dict(PHONE_CFG)
    del bad["bridge_secret"]
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(SystemExit, match="bridge_secret"):
        live_android.load_phone_config(path)
    path.write_text(json.dumps(PHONE_CFG), encoding="utf-8")
    os.chmod(path, 0o644)
    cfg = live_android.load_phone_config(path)
    assert cfg["mt5_login"] == "987654321"
    assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_build_child_env_observe_default_and_armed():
    cfg = {"telegram": {"bot_token_env": "DIAMONDX10_TELEGRAM_TOKEN"},
           "android_live": {"arm_orders": False}}
    env = live_android.build_child_env(dict(PHONE_CFG), cfg,
                                       base_env={})
    assert env["DX10_MT5_BRIDGE"] == "1"
    assert env["DX10_OBSERVE"] == "1"
    assert env["MT5_PASSWORD"] == PHONE_CFG["mt5_password"]
    assert env["DIAMONDX10_TELEGRAM_TOKEN"] == \
        PHONE_CFG["telegram_bot_token"]
    assert env["DIAMONDX10_GITHUB_TOKEN"] == PHONE_CFG["github_token"]
    assert "DX10_ARM_ORDERS" not in env  # launcher never sets it

    armed_cfg = {"telegram": {}, "android_live": {"arm_orders": True}}
    env2 = live_android.build_child_env(
        dict(PHONE_CFG), armed_cfg,
        base_env={"DX10_ARM_ORDERS": "1"})
    assert "DX10_OBSERVE" not in env2
    # Config key alone does not arm.
    env3 = live_android.build_child_env(dict(PHONE_CFG), armed_cfg,
                                        base_env={})
    assert env3["DX10_OBSERVE"] == "1"


# ---------------------------------------------------------- health gate
class StubAdapter:
    def __init__(self, account, auth_ok=True, login_ok=True):
        self._account = account
        self._auth_ok = auth_ok
        self._login_ok = login_ok
        self.login_calls = []

    def initialize(self):
        if not self._auth_ok:
            raise ConnectionError("authentication failed")
        return True

    def login(self, login, password=None, server=None):
        self.login_calls.append((login, server))
        return self._login_ok

    def account_info(self):
        return self._account

    def last_error(self):
        return (0, "ok")


def _cfg_ftmo():
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    cfg["mt5"]["broker"] = "ftmo"
    return cfg


def test_health_check_ftmo_non_demo_allowed_via_flag():
    account = SimpleNamespace(login=987654321, server="FTMO-Server",
                              balance=10000.0, trade_mode=2)
    ok, info, err = live_android.health_check(
        dict(PHONE_CFG), _cfg_ftmo(), adapter=StubAdapter(account))
    assert ok, err
    assert info["via_flag"] is True
    assert info["login"] == 987654321


def test_health_check_refuses_when_profile_flag_off():
    cfg = _cfg_ftmo()
    cfg["mt5"]["profiles"]["ftmo"]["allow_non_demo"] = False
    account = SimpleNamespace(login=987654321, server="FTMO-Server",
                              balance=10000.0, trade_mode=2)
    ok, _info, err = live_android.health_check(
        dict(PHONE_CFG), cfg, adapter=StubAdapter(account))
    assert ok is False
    assert "REFUSED" in err


def test_health_check_demo_account_allowed():
    cfg = _cfg_ftmo()
    cfg["mt5"]["broker"] = "exness"
    account = SimpleNamespace(login=987654321, server="Exness-MT5Trial7",
                              balance=5000.0, trade_mode=0)
    phone = dict(PHONE_CFG, mt5_server="Exness-MT5Trial7")
    ok, info, err = live_android.health_check(
        phone, cfg, adapter=StubAdapter(account))
    assert ok, err
    assert info["via_flag"] is False


def test_health_check_auth_failure_refuses():
    account = SimpleNamespace(login=987654321, server="FTMO-Server",
                              balance=10000.0, trade_mode=2)
    ok, _info, err = live_android.health_check(
        dict(PHONE_CFG), _cfg_ftmo(),
        adapter=StubAdapter(account, auth_ok=False))
    assert ok is False
    assert "auth" in err


def test_health_check_login_mismatch_then_login():
    account = SimpleNamespace(login=111, server="FTMO-Server",
                              balance=10000.0, trade_mode=2)
    stub = StubAdapter(account)
    ok, _info, _err = live_android.health_check(
        dict(PHONE_CFG), _cfg_ftmo(), adapter=stub)
    assert stub.login_calls == [(987654321, "FTMO-Server")]
    # account still reports the old login -> gate uses account as-is
    # (FTMO profile allows it); login was attempted exactly once.
    assert ok is True


# ---------------------------------------------------------- components
def test_components_observe_drops_listener_armed_keeps():
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    qs = live_android._load_quickstart()
    observe_names = [n for n, _a in live_android.components_for(
        cfg, armed=False, quickstart_mod=qs)]
    assert "listener" not in observe_names
    assert "verdict-watch" in observe_names
    assert any(n.startswith("live-") for n in observe_names)
    armed_names = [n for n, _a in live_android.components_for(
        cfg, armed=True, quickstart_mod=qs)]
    assert "listener" in armed_names
    # Identical argv to Windows headless for shared components.
    win = dict(qs._headless_components(cfg))
    for name, argv in live_android.components_for(
            cfg, armed=True, quickstart_mod=qs):
        assert win[name] == argv


# ---------------------------------------------------------- watchdog
class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class FakeProc:
    def __init__(self, clock, die_after_polls=None):
        self._clock = clock
        self._die_after = die_after_polls
        self._polls = 0
        self.stdout = iter(())
        self.terminated = False

    def poll(self):
        self._polls += 1
        if self._die_after is not None and self._polls > self._die_after:
            return 1
        return None

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0


def test_watchdog_restarts_with_backoff_and_alerts(tmp_path,
                                                   monkeypatch):
    monkeypatch.setattr(node_mode, "MODE_FILE",
                        tmp_path / "android-node-mode.json")
    clock = FakeClock()
    procs = []

    def popen(argv, cwd=None, env=None, stdout=None, stderr=None,
              text=None, bufsize=None):
        proc = FakeProc(clock, die_after_polls=0)  # dies immediately
        procs.append(proc)
        return proc

    def sleep(seconds):
        clock.advance(seconds)

    alerts = []
    sup = live_android.Supervisor(
        [("live-xauusd", ["python", "-m", "diamondx10", "live"])],
        env={}, popen_fn=popen, sleep_fn=sleep, clock_fn=clock,
        health_fn=lambda: (True, ""), revive_fn=lambda: True,
        alert_fn=alerts.append,
        log_path=tmp_path / "android-live.log", poll_s=1.0)
    sup.run(max_runtime_s=200)
    # Initial start + restarts after 5s, 15s, 45s backoffs.
    assert len(procs) >= 4
    assert alerts, "restart-loop alert must fire"
    assert "restart loop" in alerts[0]
    log_text = (tmp_path / "android-live.log").read_text(
        encoding="utf-8")
    assert "restart in 5s" in log_text
    assert "restart in 15s" in log_text
    assert "restart in 45s" in log_text


def test_watchdog_health_gate_holds_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(node_mode, "MODE_FILE",
                        tmp_path / "android-node-mode.json")
    clock = FakeClock()
    health = {"ok": False}
    procs = []
    revives = []

    def popen(argv, cwd=None, env=None, stdout=None, stderr=None,
              text=None, bufsize=None):
        proc = FakeProc(clock)
        procs.append(proc)
        return proc

    def sleep(seconds):
        clock.advance(seconds)
        if clock.now > 1100:
            health["ok"] = True

    sup = live_android.Supervisor(
        [("live-xauusd", ["x"])], env={}, popen_fn=popen,
        sleep_fn=sleep, clock_fn=clock,
        health_fn=lambda: (health["ok"], "bridge down"),
        revive_fn=lambda: revives.append(1) or True,
        alert_fn=lambda text: None,
        log_path=tmp_path / "android-live.log", poll_s=1.0)
    sup.run(max_runtime_s=150)
    assert revives, "bridge revive must be attempted"
    assert len(procs) == 1  # started only after health recovered


# ---------------------------------------------------------- mode switch
def test_node_mode_lock_lifecycle(tmp_path):
    path = tmp_path / "android-node-mode.json"
    assert node_mode.live_mode_active(path=path) is False
    node_mode.write_mode("live-observe", pid=4242, path=path)
    assert node_mode.live_mode_active(path=path) is True
    node_mode.clear_mode(path=path, pid=9999)
    assert node_mode.live_mode_active(path=path) is True  # not ours
    node_mode.clear_mode(path=path, pid=4242)
    assert node_mode.live_mode_active(path=path) is False


def _flat_bars(n=80, close=3800.0):
    return [(close, close + 0.5, close - 0.5, close) for _ in range(n)]


def test_phone_ta_yields_writer_to_live_lock(tmp_path, monkeypatch):
    mode_path = tmp_path / "android-node-mode.json"
    monkeypatch.setattr(node_mode, "MODE_FILE", mode_path)
    state = {}
    monkeypatch.setattr(phone_ta, "load_state", lambda: state)
    monkeypatch.setattr(phone_ta, "save_state",
                        lambda s: state.update(s))
    monkeypatch.setattr(phone_ta, "get_bars",
                        lambda cfg, csvs=None: (
                            _flat_bars(), _flat_bars(60),
                            _flat_bars(40), "2026-12-14 05:00", "mt5"))
    stale_gh = {"stamp": "20261212-0400", "ta_signal": "HOLD",
                "source": "windows"}
    monkeypatch.setattr(phone_ta, "fetch_github_ta", lambda: stale_gh)
    puts = []
    monkeypatch.setattr(
        phone_ta, "gh_put_file",
        lambda cfg, path, msg, raw: puts.append(path) or (True, "ok"))
    sends = []
    monkeypatch.setattr(
        phone_ta, "send_telegram",
        lambda cfg, text, chat_id=None: sends.append(chat_id) or True)
    cfg = {"github_token": "tok", "mode": "alert"}

    # Live lock held: phone_ta must not write TA.
    node_mode.write_mode("live-observe", pid=4242, path=mode_path)
    phone_ta.run_cycle(cfg)
    assert puts == []
    assert phone_ta.AURA_CHAT_ID not in sends
    assert state.get("writer") is False

    # Lock released: TA-only takeover resumes.
    node_mode.clear_mode(path=mode_path, pid=4242)
    state.clear()
    phone_ta.run_cycle(cfg)
    assert "ta/xauusd-latest.json" in puts
    assert phone_ta.AURA_CHAT_ID in sends
