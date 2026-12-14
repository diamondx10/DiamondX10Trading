"""Phase C node-guard tests: single-active-node heartbeat.

Windows and Android run the same engine on the same FTMO
account + Telegram bot; exactly one node may be active. The
guard (GitHub heartbeat ta/node-heartbeat.json) refuses the
listener, orders, TA writes and rule-104 on the non-active
node, propagates the kill switch, and fails safe when GitHub
is unreachable.
"""
import csv
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, killswitch  # noqa: E402
from diamondx10.config import load_config  # noqa: E402
from diamondx10.live import process_symbol  # noqa: E402
from diamondx10.node_guard import (  # noqa: E402
    ACTIONS, MemoryHeartbeatStore, NodeGuard, NodeGuardRefused,
    build_node_guard, set_active_guard, wait_for_active)
from diamondx10.risk import DrawdownGuard  # noqa: E402

CFG = {"node_guard": {"enabled": True, "freshness_min": 20,
                      "force": False, "node_id": ""},
       "telegram": {"chat_id": "1234567890", "bot_token": "TEST"}}


class Clock:
    def __init__(self, start=None):
        self.now = start or datetime(2026, 12, 14, 12, 0,
                                     tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


@pytest.fixture(autouse=True)
def _reset_active_guard():
    set_active_guard(None)
    yield
    set_active_guard(None)


@pytest.fixture
def tmp_decisions(monkeypatch, tmp_path):
    log_path = tmp_path / "decisions-log.csv"
    state_path = tmp_path / "equity-state.json"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    return log_path, state_path


def _actions(log_path):
    if not log_path.exists():
        return []
    with open(log_path, newline="", encoding="utf-8") as f:
        return [r["action"] for r in csv.DictReader(f)]


def make_guard(tmp_path, store, clock, node_id="windows-pc",
               primary=True, cfg=None, env=None, alerts=None,
               ks_path=None):
    env = dict(env or {})
    env["DX10_NODE_ID"] = node_id
    return NodeGuard(
        cfg or CFG, store=store, env=env, primary=primary,
        now_fn=clock,
        alert_fn=(alerts.append if alerts is not None
                  else (lambda text: None)),
        kill_switch_path=ks_path or (tmp_path / "kill-switch.json"),
        ownership_path=tmp_path / f"ownership-{node_id}.json")


def foreign_payload(clock, node_id="android-phone", minutes_ago=1,
                    kill_switch_engaged=False, mode="active",
                    started_minutes_ago=60):
    seen = clock.now - timedelta(minutes=minutes_ago)
    started = clock.now - timedelta(minutes=started_minutes_ago)
    return {"node_id": node_id, "hostname": "phone",
            "platform": "android", "started_utc": started.isoformat(),
            "last_seen_utc": seen.isoformat(),
            "kill_switch_engaged": kill_switch_engaged,
            "mode": mode, "engine_version": "test"}


# ---------------------------------------------------------- claim matrix
def test_missing_heartbeat_claims(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore()
    guard = make_guard(tmp_path, store, clock)
    decision = guard.startup()
    assert decision["role"] == "active"
    assert decision["claimed_now"] is True
    assert store._payload["node_id"] == "windows-pc"
    for action in ACTIONS:
        assert guard.allows(action)


def test_fresh_foreign_refuses_all_actions(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    guard = make_guard(tmp_path, store, clock)
    decision = guard.startup()
    assert decision["role"] == "yielded"
    assert decision["foreign_node_id"] == "android-phone"
    for action in ACTIONS:
        assert not guard.allows(action)
        with pytest.raises(NodeGuardRefused):
            guard.require(action)
    # The yielded node must not overwrite the heartbeat.
    assert store._payload["node_id"] == "android-phone"


def test_stale_foreign_claims(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(
        foreign_payload(clock, minutes_ago=25))
    guard = make_guard(tmp_path, store, clock)
    decision = guard.startup()
    assert decision["role"] == "active"
    assert store._payload["node_id"] == "windows-pc"


def test_released_foreign_claims_immediately(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(
        foreign_payload(clock, minutes_ago=0, mode="released"))
    guard = make_guard(tmp_path, store, clock)
    assert guard.startup()["role"] == "active"


def test_own_heartbeat_reclaims(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(
        foreign_payload(clock, node_id="windows-pc"))
    guard = make_guard(tmp_path, store, clock)
    assert guard.startup()["role"] == "active"


# ---------------------------------------------------------- release
def test_graceful_release_writes_marker(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore()
    guard = make_guard(tmp_path, store, clock)
    guard.startup()
    assert guard.release() is True
    assert store._payload["mode"] == "released"
    assert store._payload["node_id"] == "windows-pc"
    # The other node claims at once (no 20-min wait).
    other = make_guard(tmp_path, store, clock,
                       node_id="android-phone")
    assert other.startup()["role"] == "active"


def test_release_never_touches_foreign_heartbeat(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    guard = make_guard(tmp_path, store, clock)
    guard.startup()  # yielded
    assert guard.release() is False
    assert store._payload["node_id"] == "android-phone"
    assert store._payload["mode"] == "active"


def test_participant_never_claims_or_releases(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore()
    participant = make_guard(tmp_path, store, clock, primary=False)
    decision = participant.startup()
    assert decision["role"] == "observe-only"
    assert store._payload is None
    assert participant.release() is False
    # Primary claims -> participant becomes active without writing.
    primary = make_guard(tmp_path, store, clock)
    primary.startup()
    decision = participant.refresh(force=True)
    assert decision["role"] == "active"
    writes_before = len(store.writes)
    participant.refresh(force=True)  # touch is allowed
    assert store._payload["node_id"] == "windows-pc"
    assert len(store.writes) >= writes_before


def test_participant_yields_to_fresh_foreign(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    participant = make_guard(tmp_path, store, clock, primary=False)
    assert participant.startup()["role"] == "yielded"
    assert not participant.allows("listener")


# ---------------------------------------------------------- override
def test_override_needs_both_keys_and_alerts(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    alerts = []
    cfg_force = {"node_guard": {"enabled": True, "freshness_min": 20,
                                "force": True}}
    # Config key only -> still yielded.
    g1 = make_guard(tmp_path, store, clock, cfg=cfg_force,
                    alerts=alerts)
    assert g1.startup()["role"] == "yielded"
    # Env key only -> still yielded.
    g2 = make_guard(tmp_path, store, clock,
                    env={"DX10_NODE_FORCE": "1"}, alerts=alerts)
    assert g2.startup()["role"] == "yielded"
    assert alerts == []
    # Both keys -> claims + Telegram alert.
    g3 = make_guard(tmp_path, store, clock, cfg=cfg_force,
                    env={"DX10_NODE_FORCE": "1"}, alerts=alerts)
    decision = g3.startup()
    assert decision["role"] == "active"
    assert decision["override"] is True
    assert len(alerts) == 1
    assert "OVERRIDE" in alerts[0]
    assert store._payload["node_id"] == "windows-pc"


# ---------------------------------------------------------- kill switch
def test_kill_switch_propagates_and_never_auto_disengages(tmp_path):
    clock = Clock()
    ks = tmp_path / "kill-switch.json"
    store = MemoryHeartbeatStore(
        foreign_payload(clock, kill_switch_engaged=True))
    guard = make_guard(tmp_path, store, clock, ks_path=ks)
    guard.startup()
    assert killswitch.is_engaged(ks)
    status = killswitch.status(ks)
    assert status["by"] == "node-guard"
    # A later heartbeat without the flag does not disengage.
    store.write(foreign_payload(clock, kill_switch_engaged=False,
                                minutes_ago=0))
    guard.refresh(force=True)
    assert killswitch.is_engaged(ks)


def test_kill_switch_carried_through_claim(tmp_path):
    # Foreign released with kill switch on: we claim AND inherit it.
    clock = Clock()
    ks = tmp_path / "kill-switch.json"
    store = MemoryHeartbeatStore(foreign_payload(
        clock, kill_switch_engaged=True, mode="released",
        minutes_ago=0))
    guard = make_guard(tmp_path, store, clock, ks_path=ks)
    assert guard.startup()["role"] == "active"
    assert killswitch.is_engaged(ks)
    assert store._payload["kill_switch_engaged"] is True


# ---------------------------------------------------------- GitHub down
def test_github_down_startup_observe_only(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(reachable=False)
    guard = make_guard(tmp_path, store, clock)
    decision = guard.startup()
    assert decision["role"] == "observe-only"
    assert not guard.allows("orders")
    assert guard.allows("ta_write") is False


def test_github_down_with_ownership_proof_stays_active(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore()
    guard = make_guard(tmp_path, store, clock)
    guard.startup()  # claims + writes ownership proof
    store.reachable = False
    decision = guard.refresh(force=True)
    assert decision["role"] == "active"


def test_github_recovers_after_outage(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(reachable=False)
    guard = make_guard(tmp_path, store, clock)
    assert guard.startup()["role"] == "observe-only"
    store.reachable = True
    assert guard.refresh(force=True)["role"] == "active"


# ---------------------------------------------------------- split-brain
def test_split_brain_newer_claim_wins(tmp_path):
    # A claimed at T0, went silent; B claimed at T0+30m (stale).
    # A wakes, refreshes: A's claim is older -> A yields.
    clock = Clock()
    store = MemoryHeartbeatStore()
    a = make_guard(tmp_path, store, clock, node_id="windows-pc")
    a.startup()
    clock.advance(minutes=30)
    b = make_guard(tmp_path, store, clock, node_id="android-phone")
    assert b.startup()["role"] == "active"
    decision = a.refresh(force=True)
    assert decision["role"] == "yielded"
    # B keeps the role.
    assert b.refresh(force=True)["role"] == "active"


def test_split_brain_older_foreign_yields_to_us(tmp_path):
    # We claimed after the foreign node went stale; its delayed
    # heartbeat write lands afterwards with an older started_utc.
    clock = Clock()
    store = MemoryHeartbeatStore(
        foreign_payload(clock, minutes_ago=30,
                        started_minutes_ago=120))
    guard = make_guard(tmp_path, store, clock)
    assert guard.startup()["role"] == "active"
    store.write(foreign_payload(clock, minutes_ago=0,
                                started_minutes_ago=120))
    decision = guard.refresh(force=True)
    assert decision["role"] == "active"
    # Primary re-claims over the older foreign heartbeat.
    assert store._payload["node_id"] == "windows-pc"


# ---------------------------------------------------------- wait loop
def test_wait_for_active_waits_then_claims(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    guard = make_guard(tmp_path, store, clock)
    guard.startup()
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        clock.advance(minutes=5)

    logs = []
    decision = wait_for_active(guard, sleep_fn=fake_sleep,
                               log_fn=logs.append, poll_s=60)
    assert decision["role"] == "active"
    assert sleeps  # it really waited
    assert any("rechecking" in line for line in logs)


def test_wait_for_active_max_wait_returns_yielded(tmp_path):
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    guard = make_guard(tmp_path, store, clock)
    guard.startup()
    decision = wait_for_active(
        guard, sleep_fn=lambda s: None, log_fn=lambda t: None,
        poll_s=0.01, max_wait_s=0.02)
    assert decision["role"] == "yielded"


# ---------------------------------------------------------- builder
def test_build_disabled_returns_none(tmp_path):
    store = MemoryHeartbeatStore()
    cfg = {"node_guard": {"enabled": False}}
    assert build_node_guard(cfg, store=store, env={}) is None


def test_build_no_token_no_store_returns_none(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("DX10_GITHUB_TOKEN", raising=False)
    assert build_node_guard(CFG, env={}) is None


def test_config_files_carry_node_guard_block():
    for name in ("config.example.yaml", "config.aw1.yaml"):
        cfg = load_config(
            Path(__file__).resolve().parents[1] / name)
        block = cfg["node_guard"]
        assert block["enabled"] is True
        assert block["freshness_min"] == 20
        assert block["force"] is False


# ---------------------------------------------------------- live wiring
class FakeMT5:
    TIMEFRAME_M15 = 15
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1

    def __init__(self):
        self.sent_orders = []

    def initialize(self, path=None):
        return True

    def last_error(self):
        return (0, "ok")

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=103.0, ask=103.1)

    def account_info(self):
        return SimpleNamespace(trade_mode=0, server="Exness-MT5Trial7",
                               demo=True, balance=10000.0,
                               equity=10000.0)

    def positions_get(self, symbol=None, group=None, ticket=None):
        return []

    def history_deals_get(self, *args, **kwargs):
        return []

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(dict(request))
        return SimpleNamespace(retcode=10009, order=777001,
                               comment="Done")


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
        return self.mt5.account_info() if self.mt5 else None

    def close(self):
        return True


def trend_bars(n=60, start=100.0):
    closes, c = [], start
    pattern = (0.2, 0.2, -0.25)
    for i in range(n):
        c += pattern[i % len(pattern)]
        closes.append(round(c, 2))
    return [{"time": 1700000000 + i * 900, "open": cl - 0.05,
             "high": cl + 0.5, "low": cl - 0.5, "close": cl}
            for i, cl in enumerate(closes)]


def test_process_symbol_blocked_by_yielded_guard(tmp_decisions,
                                                 tmp_path):
    log_path, _ = tmp_decisions
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    guard = make_guard(tmp_path, store, clock)
    guard.startup()
    cfg = load_config()
    mt5 = FakeMT5()
    feed = FakeFeed(trend_bars(), latest=103.0, mt5=mt5)
    drawdown = DrawdownGuard(
        10000, {"forex": 2500, "xauusd": 2500, "crypto": 2500,
                "us_securities": 2500},
        max_drawdown_pct=10.0, desk_warning_pct=5.0)
    result = process_symbol(
        cfg, "forex", "EURUSD", feed=feed, mt5=mt5,
        account=mt5.account_info(), server="Exness-MT5Trial7",
        manager="Yuling Pan", guard=drawdown, positions=[],
        volume=0.01, per_symbol_cap=2500.0, node_guard=guard)
    assert result["action"] == "BLOCKED-NODE-GUARD"
    assert mt5.sent_orders == []
    assert "BLOCKED-NODE-GUARD" in _actions(log_path)


def test_ta_write_refused_when_yielded(tmp_path, monkeypatch):
    from diamondx10 import ta_sync

    pushed = []

    def fake_push(token, path, message, raw):
        pushed.append(path)
        return True, "ok"

    record = ta_sync.build_record(
        cfg=CFG, desk="xauusd", symbol="XAUUSD",
        cycle_time=datetime(2026, 12, 14, 12, 0,
                            tzinfo=timezone.utc),
        state={"ta_signal": "HOLD"}, result={"status": "HOLD"})
    out = ta_sync.sync_result(
        CFG, "xauusd", {"ta_sync": record}, token="T",
        push_fn=fake_push, local_dir=tmp_path / "ta",
        push_allowed=False)
    assert "node guard" in out["note"]
    assert pushed == []
    assert out["pushed_latest"] is False
    # Local mirror still written (diagnostics).
    assert list((tmp_path / "ta").glob("*.json"))


def test_rule104_skipped_when_yielded(tmp_decisions, tmp_path):
    from diamondx10 import live

    log_path, _ = tmp_decisions
    clock = Clock()
    store = MemoryHeartbeatStore(foreign_payload(clock))
    guard = make_guard(tmp_path, store, clock)
    guard.startup()
    cfg = {"mt5": {"demo_only": True},
           "long_break_flat": {
               "enabled": True, "break_threshold_hours": 2,
               "close_lead_minutes": 15,
               "per_symbol": {"XAUUSD": {"enabled": True}}}}
    # Friday 16:50 ET is inside the rule-104 flat window; with
    # an open position the yielded node logs the skip.
    from zoneinfo import ZoneInfo

    mt5 = FakeMT5()
    mt5.positions_get = lambda symbol=None, **kw: [
        SimpleNamespace(ticket=555001, symbol="XAUUSD", type=0,
                        volume=0.45, price_open=4000.0,
                        price_current=3995.0, sl=3990.0,
                        tp=4020.0, profit=-100.0, time=1765000000,
                        magic=20261126, comment="DiamondX10")]
    outcomes = live._run_long_break_flat(
        cfg, "xauusd", "XAUUSD", feed=FakeFeed([], 0.0),
        mt5=mt5, node_guard=guard,
        now=datetime(2026, 12, 11, 16, 50,
                     tzinfo=ZoneInfo("America/New_York")))
    assert outcomes == []
    assert "NODE-GUARD-RULE104-SKIPPED" in _actions(log_path)
