"""Single-active-node guard (Android live parity, Phase C).

Windows and Android run the SAME engine against ONE FTMO account
and ONE Telegram bot, and ông chủ activates one node at a time.
This guard makes "one at a time" enforceable instead of a
convention: the active node publishes a heartbeat to GitHub
(`ta/node-heartbeat.json`, same Contents-API mechanics as TA
sync), and every node refuses the four trading functions —
Telegram listener polling, order placement/closing, TA-record
writing, rule-104 closes — while ANOTHER node's heartbeat is
fresh (< `node_guard.freshness_min`, default 20 min = one M15
cycle + slack).

Roles:
- "active": this node owns the heartbeat; everything allowed.
- "yielded": a foreign heartbeat is fresh; the four functions
  are refused. The node waits and rechecks (live loop / listener
  wait loops) and claims when the foreign heartbeat goes stale
  or is released.
- "observe-only": GitHub is unreachable at startup and this node
  has no local proof of sole ownership (a fresh ownership file
  from its own recent successful heartbeat writes). Order paths
  stay refused until a heartbeat read/write succeeds. A node
  that was already active keeps its role through a GitHub outage
  (fail-safe: keep running, log loudly) — losing GitHub must not
  strand open positions without rule-104/review management.

Split-brain tiebreak (runtime): if a foreign heartbeat is fresh
and started AFTER us, the foreign node legitimately claimed
after we went stale (or was forced) — we yield. If it started
BEFORE us, we are the legitimate newer claim and keep the role;
the older node yields on its next refresh. Equal start times:
the lexicographically smaller node_id yields (deterministic).

Manual override (deliberate switch while the other heartbeat is
still fresh) needs BOTH keys, mirroring the Phase B arming
pattern: config `node_guard.force: true` AND env
`DX10_NODE_FORCE=1`. Every override claim sends a Telegram
private alert and writes a NODE-GUARD-OVERRIDE decisions-log
entry. The preferred switch needs no override: graceful
shutdown writes a "released" marker and the next node claims
immediately.

Kill-switch carry-over: the heartbeat carries
`kill_switch_engaged`. A node that reads a foreign heartbeat
with the kill switch engaged engages its OWN kill switch
(by="node-guard") before doing anything else, and never
auto-disengages it — the switch procedure is: engage on A →
stop A → start B (B inherits engaged) → disengage on B when
ready.

Process model: quickstart runs live + listener as separate
processes on one node. The live loop is the PRIMARY guard
(claims, releases on shutdown); the listener is a PARTICIPANT
(never claims or releases, only reads + touches last_seen while
the heartbeat is ours). Both share one node_id.

Activation: the guard needs the GitHub token (same one TA sync
uses). With no token and no injected store the guard is inert
(build_node_guard returns None) and legacy behavior is
unchanged — production nodes always carry the token (Windows
DPAPI/env, Android config.json). `node_guard.enabled: false`
disables it explicitly.
"""
import base64
import json
import os
import platform
import re
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

from . import killswitch
from .decisions import log_decision

HEARTBEAT_PATH = "ta/node-heartbeat.json"
NODE_ID_ENV = "DX10_NODE_ID"
FORCE_ENV = "DX10_NODE_FORCE"
BRIDGE_ENV = "DX10_MT5_BRIDGE"
DEFAULT_FRESHNESS_MIN = 20.0
REFRESH_THROTTLE_S = 60.0

_REPO_ROOT = Path(__file__).resolve().parents[2]
OWNERSHIP_FILE = _REPO_ROOT / "decisions" / "node-ownership.json"

ACTIONS = ("listener", "orders", "ta_write", "rule104")

_ACTIVE_GUARD = None


class NodeGuardRefused(RuntimeError):
    """An order path was refused by the single-active-node guard."""


# ------------------------------------------------------------------
# identity + config
# ------------------------------------------------------------------
def _sanitize_node_id(raw):
    cleaned = re.sub(r"[^a-z0-9-]+", "-", str(raw or "").strip().lower())
    return cleaned.strip("-") or "node"


def default_node_id(env=None):
    """Stable per-machine node id: android-<host> / windows-<host>."""
    env = os.environ if env is None else env
    explicit = str(env.get(NODE_ID_ENV) or "").strip()
    if explicit:
        return _sanitize_node_id(explicit)
    kind = "android" if str(env.get(BRIDGE_ENV) or "").strip() in (
        "1", "true", "yes", "on") else "windows"
    try:
        host = socket.gethostname()
    except OSError:
        host = platform.node()
    return _sanitize_node_id(f"{kind}-{host}")


def current_node_id(cfg=None, env=None):
    """Node id for stamping records (pending orders etc.)."""
    env = os.environ if env is None else env
    explicit = str(env.get(NODE_ID_ENV) or "").strip()
    if explicit:
        return _sanitize_node_id(explicit)
    section = ((cfg or {}).get("node_guard") or {})
    if isinstance(section, dict) and str(section.get("node_id") or "").strip():
        return _sanitize_node_id(section["node_id"])
    return default_node_id(env)


def node_guard_cfg(cfg=None):
    """Resolved `node_guard:` config with ship defaults."""
    raw = ((cfg or {}).get("node_guard") or {})
    if not isinstance(raw, dict):
        raw = {}
    try:
        freshness = float(raw.get("freshness_min",
                                  DEFAULT_FRESHNESS_MIN))
    except (TypeError, ValueError):
        freshness = DEFAULT_FRESHNESS_MIN
    return {
        "enabled": raw.get("enabled", True) is not False,
        "freshness_min": max(1.0, freshness),
        "force": raw.get("force") is True,
        "node_id": str(raw.get("node_id") or "").strip(),
    }


def override_armed(cfg=None, env=None):
    """Manual override needs BOTH keys (config + env), Phase B style."""
    env = os.environ if env is None else env
    if str(env.get(FORCE_ENV) or "").strip() != "1":
        return False
    return node_guard_cfg(cfg)["force"] is True


# ------------------------------------------------------------------
# heartbeat stores
# ------------------------------------------------------------------
class GitHubHeartbeatStore:
    """Heartbeat file via the GitHub Contents API (ta_sync mechanics).

    read() -> (status, payload): status "ok" | "missing" |
    "unreachable" | "invalid". write(payload) -> bool (one
    conflict retry). Never raises, never logs the token.
    """

    def __init__(self, token, path=HEARTBEAT_PATH):
        self._token = token
        self._path = path

    def read(self):
        from . import ta_sync

        url = (f"{ta_sync._contents_url(self._path)}"
               f"?ref={ta_sync.GITHUB_BRANCH}")
        try:
            _status, payload = ta_sync._api_request(
                self._token, "GET", url)
        except Exception as exc:  # noqa: BLE001 — phan loai loi o duoi
            code = getattr(exc, "code", None)
            if code == 404:
                return "missing", None
            return "unreachable", None
        if not isinstance(payload, dict):
            return "invalid", None
        try:
            raw = base64.b64decode(payload.get("content") or "")
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, TypeError):
            return "invalid", None
        if not isinstance(data, dict) or not data.get("node_id"):
            return "invalid", None
        return "ok", data

    def write(self, payload):
        from . import ta_sync

        raw = json.dumps(payload, ensure_ascii=False,
                         indent=2).encode("utf-8")
        for _attempt in (1, 2):
            ok, _note = ta_sync._gh_put(
                self._token, self._path,
                f"node heartbeat {payload.get('node_id')} "
                f"{payload.get('mode')}", raw)
            if ok:
                return True
        return False


class MemoryHeartbeatStore:
    """In-memory heartbeat store (tests / two-node simulation)."""

    def __init__(self, initial=None, reachable=True):
        self._payload = dict(initial) if initial else None
        self.reachable = reachable
        self.writes = []

    def read(self):
        if not self.reachable:
            return "unreachable", None
        if self._payload is None:
            return "missing", None
        return "ok", dict(self._payload)

    def write(self, payload):
        if not self.reachable:
            return False
        self._payload = dict(payload)
        self.writes.append(dict(payload))
        return True


# ------------------------------------------------------------------
# guard
# ------------------------------------------------------------------
def _parse_ts(value):
    try:
        moment = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


class NodeGuard:
    """Single-active-node guard for one process (see module doc)."""

    def __init__(self, cfg=None, *, store=None, env=None, primary=True,
                 now_fn=None, alert_fn=None, kill_switch_path=None,
                 ownership_path=None, log_fn=None):
        self.cfg = cfg or {}
        self._gcfg = node_guard_cfg(cfg)
        self._env = os.environ if env is None else env
        self.node_id = current_node_id(cfg, self._env)
        self.primary = bool(primary)
        self._store = store
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._alert_fn = alert_fn
        self._kill_switch_path = kill_switch_path
        self._ownership_path = (Path(ownership_path)
                                if ownership_path else OWNERSHIP_FILE)
        self._log = log_fn or log_decision
        self.role = "observe-only"  # until startup() decides
        self.started_utc = self._now()
        self._last_refresh = 0.0
        self._last_write_ok = None
        self._claimed_once = False
        self._override_used = False
        self.last_decision = {}

    # --- helpers ---------------------------------------------------
    def _now(self):
        moment = self._now_fn()
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment

    def _freshness_s(self):
        return self._gcfg["freshness_min"] * 60.0

    def _age_s(self, payload, now):
        seen = _parse_ts((payload or {}).get("last_seen_utc"))
        if seen is None:
            return None
        return (now - seen).total_seconds()

    def _is_fresh(self, payload, now):
        age = self._age_s(payload, now)
        return age is not None and age < self._freshness_s()

    def _payload(self, mode="active", now=None):
        now = now or self._now()
        try:
            from . import __version__ as version
        except Exception:  # noqa: BLE001
            version = "?"
        return {
            "node_id": self.node_id,
            "hostname": _sanitize_node_id(socket.gethostname()),
            "platform": ("android" if self.node_id.startswith("android")
                         else "windows"),
            "started_utc": self.started_utc.isoformat(),
            "last_seen_utc": now.isoformat(),
            "kill_switch_engaged": killswitch.is_engaged(
                self._kill_switch_path),
            "mode": mode,
            "engine_version": str(version),
        }

    def _write_ownership_proof(self, now):
        try:
            self._ownership_path.parent.mkdir(parents=True,
                                              exist_ok=True)
            self._ownership_path.write_text(json.dumps({
                "node_id": self.node_id,
                "started_utc": self.started_utc.isoformat(),
                "last_heartbeat_ok_utc": now.isoformat(),
            }, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _has_ownership_proof(self, now):
        try:
            data = json.loads(self._ownership_path.read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        if data.get("node_id") != self.node_id:
            return False
        ok_at = _parse_ts(data.get("last_heartbeat_ok_utc"))
        if ok_at is None:
            return False
        return (now - ok_at).total_seconds() < self._freshness_s()

    def _alert(self, text):
        fn = self._alert_fn
        if fn is None:
            try:
                from . import telegram as telegram_mod

                def fn(message):
                    return telegram_mod.send_message(
                        message, cfg=self.cfg)
            except Exception:  # noqa: BLE001
                return
        try:
            fn(text)
        except Exception:  # noqa: BLE001 — alert loi khong hong guard
            pass

    def _decide(self, role, reason, foreign=None, claimed_now=False):
        self.role = role
        self.last_decision = {
            "role": role, "reason": reason, "node_id": self.node_id,
            "foreign_node_id": (foreign or {}).get("node_id"),
            "claimed_now": claimed_now,
            "override": self._override_used,
        }
        return dict(self.last_decision)

    def _propagate_kill_switch(self, foreign):
        """Engage local kill switch if the foreign node had it on."""
        if not foreign or not foreign.get("kill_switch_engaged"):
            return False
        if killswitch.is_engaged(self._kill_switch_path):
            return False
        try:
            killswitch.engage(
                f"propagated from node {foreign.get('node_id')} "
                "heartbeat (node switch carry-over)",
                by="node-guard", path=self._kill_switch_path)
        except Exception:  # noqa: BLE001 — ghi log o duoi, khong crash
            return False
        try:
            self._log("NODE-GUARD", "KILL-SWITCH-PROPAGATED",
                      f"Kill switch engaged locally: node "
                      f"{foreign.get('node_id')} heartbeat carried "
                      "kill_switch_engaged=true. Disengage manually "
                      "when ready — never auto-disengaged.",
                      desk="LIVE", manager="")
        except Exception:  # noqa: BLE001
            pass
        return True

    def _claim(self, now, foreign=None, override=False):
        payload = self._payload("active", now)
        if self.primary:
            ok = self._store.write(payload)
            if not ok:
                # Claim write failed: we cannot prove ownership.
                if self._claimed_once or self._has_ownership_proof(now):
                    self._last_write_ok = False
                    return self._decide(
                        "active",
                        "heartbeat write failed but local ownership "
                        "proof is fresh — keeping active role, "
                        "will retry", foreign)
                return self._decide(
                    "observe-only",
                    "heartbeat claim write failed and no local "
                    "ownership proof — order paths refused until "
                    "GitHub succeeds", foreign)
            self._last_write_ok = True
            self._write_ownership_proof(now)
        claimed_now = not self._claimed_once
        self._claimed_once = True
        if override:
            self._override_used = True
            self._alert(
                f"DX10 node guard OVERRIDE: node {self.node_id} "
                f"claimed the active role while node "
                f"{(foreign or {}).get('node_id')} heartbeat was "
                "still fresh (manual force, both keys). The other "
                "node must be stopped — duplicate-order protection "
                "now relies on idempotency checks.")
            try:
                self._log("NODE-GUARD", "NODE-GUARD-OVERRIDE",
                          f"Node {self.node_id} force-claimed active "
                          f"role over fresh heartbeat of node "
                          f"{(foreign or {}).get('node_id')} "
                          "(node_guard.force + DX10_NODE_FORCE=1)",
                          desk="LIVE", manager="")
            except Exception:  # noqa: BLE001
                pass
        return self._decide("active", "heartbeat claimed", foreign,
                            claimed_now=claimed_now)

    def _evaluate(self, now, startup=False):
        """Core decision from one heartbeat read."""
        status, payload = self._store.read()
        if status == "missing":
            if self.primary:
                return self._claim(now)
            return self._decide(
                "observe-only",
                "no heartbeat yet — participant waits for the "
                "primary (live loop) to claim")
        if status in ("unreachable", "invalid"):
            if self._claimed_once or self._has_ownership_proof(now):
                return self._decide(
                    "active",
                    f"GitHub heartbeat {status} but local ownership "
                    "proof is fresh — keeping active role")
            return self._decide(
                "observe-only",
                f"GitHub heartbeat {status} at "
                f"{'startup' if startup else 'refresh'} with no "
                "local ownership proof — order paths refused "
                "until heartbeat succeeds")
        # status == "ok"
        foreign = payload if payload.get("node_id") != self.node_id \
            else None
        if foreign is None:
            # Our own heartbeat (restart / sibling process).
            if self.primary:
                return self._claim(now)
            self._claimed_once = True
            return self._decide("active", "heartbeat is ours")
        self._propagate_kill_switch(foreign)
        if foreign.get("mode") == "released":
            if self.primary:
                return self._claim(now, foreign)
            return self._decide(
                "observe-only",
                f"node {foreign.get('node_id')} released — "
                "participant waits for primary claim", foreign)
        if not self._is_fresh(foreign, now):
            if self.primary:
                return self._claim(now, foreign)
            return self._decide(
                "observe-only",
                f"foreign heartbeat stale — participant waits for "
                "primary claim", foreign)
        # Foreign heartbeat is fresh.
        if override_armed(self.cfg, self._env) and self.primary:
            return self._claim(now, foreign, override=True)
        if not startup and self._claimed_once:
            # Split-brain tiebreak (runtime only): newer claim wins.
            foreign_started = _parse_ts(foreign.get("started_utc"))
            if foreign_started is not None:
                if foreign_started < self.started_utc:
                    # We claimed after they went stale; they yield.
                    if self.primary:
                        return self._claim(now, foreign)
                    return self._decide(
                        "active",
                        "split-brain: our claim is newer than the "
                        "foreign heartbeat — keeping active role",
                        foreign)
                if (foreign_started == self.started_utc
                        and str(foreign.get("node_id")) > self.node_id):
                    if self.primary:
                        return self._claim(now, foreign)
                    return self._decide(
                        "active",
                        "split-brain tiebreak by node_id — keeping "
                        "active role", foreign)
        return self._decide(
            "yielded",
            f"node {foreign.get('node_id')} heartbeat is fresh "
            f"(<{self._gcfg['freshness_min']:g} min) — refusing "
            "listener/orders/TA writes/rule-104", foreign)

    # --- public API --------------------------------------------------
    def startup(self):
        """Decide the starting role from the current heartbeat."""
        self.started_utc = self._now()
        decision = self._evaluate(self.started_utc, startup=True)
        self._last_refresh = time.monotonic()
        return decision

    def refresh(self, force=False):
        """Re-evaluate (throttled); touch heartbeat while active."""
        mono = time.monotonic()
        if not force and mono - self._last_refresh < REFRESH_THROTTLE_S:
            return dict(self.last_decision) or self._decide(
                self.role, "throttled refresh")
        self._last_refresh = mono
        now = self._now()
        decision = self._evaluate(now, startup=False)
        if decision["role"] == "active":
            # Touch last_seen (primary writes full payload;
            # participant touches too so a dead live process does
            # not strand the claim while the listener still runs).
            ok = self._store.write(self._payload("active", now))
            self._last_write_ok = bool(ok)
            if ok:
                self._write_ownership_proof(now)
        return decision

    def allows(self, action):
        """True when `action` may proceed under the current role."""
        if action not in ACTIONS:
            return True
        return self.role == "active"

    def refusal_reason(self, action):
        return (f"node guard: node {self.node_id} role is "
                f"{self.role} — {action} refused "
                f"({self.last_decision.get('reason', 'no decision')})")

    def require(self, action):
        """Raise NodeGuardRefused when `action` is not allowed."""
        if not self.allows(action):
            raise NodeGuardRefused(self.refusal_reason(action))

    def release(self):
        """Graceful shutdown marker (primary only, own heartbeat)."""
        if not self.primary:
            return False
        status, payload = self._store.read()
        if status == "ok" and payload.get("node_id") != self.node_id:
            return False  # someone else owns it now — do not touch
        ok = self._store.write(self._payload("released"))
        if ok:
            try:
                self._log("NODE-GUARD", "NODE-GUARD-RELEASED",
                          f"Node {self.node_id} released the active "
                          "role (graceful shutdown) — the next node "
                          "may claim immediately.",
                          desk="LIVE", manager="")
            except Exception:  # noqa: BLE001
                pass
        self.role = "yielded"
        return bool(ok)


# ------------------------------------------------------------------
# process-wide active guard + builder
# ------------------------------------------------------------------
def set_active_guard(guard):
    global _ACTIVE_GUARD
    _ACTIVE_GUARD = guard
    return guard


def active_guard():
    return _ACTIVE_GUARD


def build_node_guard(cfg=None, *, store=None, env=None, primary=True,
                     alert_fn=None, kill_switch_path=None,
                     ownership_path=None, now_fn=None):
    """Build the guard, or None when disabled / no token / no store."""
    env = os.environ if env is None else env
    if not node_guard_cfg(cfg)["enabled"]:
        return None
    if store is None:
        from . import ta_sync

        token = ta_sync.load_token(env)
        if not token:
            return None
        store = GitHubHeartbeatStore(token)
    guard = NodeGuard(cfg, store=store, env=env, primary=primary,
                      alert_fn=alert_fn,
                      kill_switch_path=kill_switch_path,
                      ownership_path=ownership_path, now_fn=now_fn)
    # Stamp the process env so pending stores + sibling code agree
    # on the node id without threading cfg everywhere.
    try:
        env[NODE_ID_ENV] = guard.node_id
    except Exception:  # noqa: BLE001 — env chi la tien ich
        pass
    return guard


def wait_for_active(guard, *, sleep_fn=None, log_fn=None,
                    poll_s=60.0, max_wait_s=None, now_fn=None):
    """Block until the guard claims the active role.

    Used by the live loop and listener at startup (and after a
    mid-run yield). Logs each recheck. Returns the claiming
    decision, or the last decision when max_wait_s elapses
    (tests). KeyboardInterrupt propagates (operator stop).
    """
    sleep = sleep_fn or time.sleep
    log = log_fn or (lambda text: print(text, flush=True))
    started = time.monotonic()
    decision = guard.startup() if not guard.last_decision \
        else guard.refresh(force=True)
    while decision["role"] != "active":
        log(f"[node-guard] node {guard.node_id} is "
            f"{decision['role']}: {decision['reason']} — "
            f"rechecking in {poll_s:g}s (stop the other node or "
            "wait for its heartbeat to go stale).")
        if (max_wait_s is not None
                and time.monotonic() - started >= max_wait_s):
            return decision
        sleep(poll_s)
        decision = guard.refresh(force=True)
    log(f"[node-guard] node {guard.node_id} ACTIVE "
        f"({decision['reason']}).")
    return decision
