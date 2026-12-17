#!/usr/bin/env python3
"""Android live launcher (Termux) — Phase B of live parity.

Runs the SAME headless engine as Windows quickstart (live per desk
+ verdict-watch, plus the Telegram listener once armed) against
the MT5 bridge, supervised by a watchdog. Windows quickstart
generates config.yaml and spawns the same components; this
launcher reuses quickstart's own config writer and component list
so the two nodes cannot drift in configuration.

Secrets: read at runtime from phone-ta/config.json (chmod 600,
phone-local, gitignored) and exported to child processes through
the environment (MT5_PASSWORD, DIAMONDX10_TELEGRAM_TOKEN,
DIAMONDX10_GITHUB_TOKEN, DX10_BRIDGE_SECRET) — the same env
channels Windows uses after DPAPI decryption. Secrets are never
written to config.yaml, logs or the decisions files; this module
logs only presence/length-free summaries.

Order safety: the engine runs in OBSERVE mode unless BOTH arming
keys are present (android_live.arm_orders: true in config.yaml
AND DX10_ARM_ORDERS=1 in the operator's shell env). See
src/diamondx10/observe.py. In observe the listener component is
not started at all.

TA writer: while this launcher runs it holds the node-mode lock
(decisions/android-node-mode.json); phone_ta.py yields the TA
writer role to the live engine (ta_sync + Format B), exactly like
Windows. Stop this launcher (Ctrl+C) and run.sh resumes TA-only
mode.

Usage (Termux, from repo root):
  bash run-live.sh            # normal entry (wake-lock + this)
  python3 phone-ta/live_android.py --check-only
"""
import argparse
import importlib.util
import json
import os
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(HERE))

import node_mode  # noqa: E402

REQUIRED_PHONE_KEYS = (
    "mt5_login", "mt5_password", "mt5_server",
    "telegram_bot_token", "telegram_chat_id", "bridge_secret",
)
BACKOFF_S = (5.0, 15.0, 45.0, 120.0)
LOOP_WINDOW_S = 600.0
LOOP_MAX_RESTARTS = 3
STABLE_RESET_S = 600.0
HEARTBEAT_TOUCH_S = 30.0
LOG_MAX_BYTES = 5 * 1024 * 1024


def _log(message):
    stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[live-android {stamp}] {message}", flush=True)


# ------------------------------------------------------------------
# phone config + secrets
# ------------------------------------------------------------------
def load_phone_config(path=None):
    """Load + validate phone-ta/config.json. Never prints values."""
    cfg_path = Path(path) if path else HERE / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SystemExit(
            f"live_android: cannot read {cfg_path} ({exc}). "
            "Run `bash run.sh` once to create it (login-once).")
    except ValueError as exc:
        raise SystemExit(
            f"live_android: {cfg_path} is not valid JSON ({exc}).")
    missing = [k for k in REQUIRED_PHONE_KEYS
               if not str(cfg.get(k) or "").strip()
               or str(cfg.get(k)).startswith(("PASTE", "GENERATED"))]
    if missing:
        raise SystemExit(
            "live_android: config.json is missing required keys: "
            + ", ".join(missing)
            + ". Fill them via `bash run.sh` (login-once) — secrets "
              "stay on the phone, never in chat or git.")
    try:
        int(str(cfg["mt5_login"]).strip())
    except ValueError:
        raise SystemExit(
            "live_android: config.json mt5_login must be numeric.")
    # Secrets file must not be group/world readable.
    try:
        mode = stat.S_IMODE(cfg_path.stat().st_mode)
        if mode & 0o077:
            os.chmod(cfg_path, 0o600)
            _log(f"config.json permissions tightened to 600 "
                 f"(was {mode:o}).")
    except OSError:
        pass
    return cfg


def infer_broker(phone_cfg):
    """Broker profile id for the phone MT5 login (rule 95)."""
    explicit = str(phone_cfg.get("mt5_broker") or "").strip().lower()
    if explicit:
        return explicit
    server = str(phone_cfg.get("mt5_server") or "").lower()
    return "ftmo" if "ftmo" in server else "exness"


def _load_quickstart(repo_root=REPO_ROOT):
    """Import quickstart.py as a module (config parity by reuse)."""
    spec = importlib.util.spec_from_file_location(
        "dx10_quickstart", Path(repo_root) / "quickstart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def generate_config(phone_cfg, repo_root=REPO_ROOT, quickstart_mod=None):
    """Write config.yaml exactly as Windows quickstart does.

    Reuses quickstart._write_config (example -> provider mt5,
    login/server, telegram section, broker profiles merged over
    shipped defaults incl. ftmo allow_non_demo). Returns the
    loaded config dict. No secret is written: _write_config never
    writes passwords/tokens (same guarantee as Windows).
    """
    qs = quickstart_mod or _load_quickstart(repo_root)
    repo_root = Path(repo_root)
    broker = infer_broker(phone_cfg)
    login = int(str(phone_cfg["mt5_login"]).strip())
    server = str(phone_cfg["mt5_server"]).strip()
    profiles = {}
    language = None
    existing_path = repo_root / "config.yaml"
    if existing_path.exists():
        try:
            from diamondx10.config import load_config
            existing = load_config(str(existing_path))
            profiles = qs.migrate_mt5_profiles(existing)
            language = existing.get("language")
        except Exception:  # noqa: BLE001 — config cu loi thi dung mac dinh
            profiles = {}
    profile = dict(profiles.get(broker) or {})
    profile["login"] = login
    profile["server"] = server
    profiles[broker] = profile
    old_root = qs.ROOT
    qs.ROOT = repo_root
    try:
        qs._write_config(
            server, login,
            telegram_enabled=True,
            telegram_chat_id=str(phone_cfg["telegram_chat_id"]).strip(),
            terminal_path=None, language=language,
            profiles=profiles, broker_id=broker)
    finally:
        qs.ROOT = old_root
    # Khoa arm 1/2 (muc 110): phone config "arm_orders": true thi
    # dat android_live.arm_orders=true trong config.yaml vua sinh.
    # Mac dinh (khong co khoa) giu false cua ban mau — arm la
    # hanh dong chu dich cua nguoi van hanh tren dien thoai, ghi
    # trong config.json (khong commit), song qua moi lan sinh lai
    # config. Khoa 2 (DX10_ARM_ORDERS=1) van phai co luc chay.
    if phone_cfg.get("arm_orders") is True:
        import yaml as _yaml
        cfg_path = repo_root / "config.yaml"
        data = _yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        section = data.get("android_live")
        if not isinstance(section, dict):
            section = {}
            data["android_live"] = section
        section["arm_orders"] = True
        cfg_path.write_text(
            _yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding="utf-8")
    from diamondx10.config import load_config
    return load_config(str(repo_root / "config.yaml"))


def build_child_env(phone_cfg, cfg, base_env=None):
    """Environment for engine child processes (secrets via env)."""
    from diamondx10.observe import orders_armed

    env = dict(os.environ if base_env is None else base_env)
    src = str(REPO_ROOT / "src")
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = src + (os.pathsep + existing if existing else "")
    env["PYTHONUNBUFFERED"] = "1"
    env["DX10_MT5_BRIDGE"] = "1"
    env["DX10_BRIDGE_SECRET"] = str(phone_cfg["bridge_secret"]).strip()
    env["DX10_BRIDGE_HOST"] = str(
        phone_cfg.get("mt5_bridge_host") or "127.0.0.1")
    env["DX10_BRIDGE_PORT"] = str(
        phone_cfg.get("mt5_bridge_port") or 18812)
    env["DX10_PHONE_CONFIG"] = str(HERE / "config.json")
    env["MT5_PASSWORD"] = str(phone_cfg["mt5_password"])
    token_env = str(((cfg or {}).get("telegram") or {}).get(
        "bot_token_env") or "DIAMONDX10_TELEGRAM_TOKEN")
    env[token_env] = str(phone_cfg["telegram_bot_token"]).strip()
    github_token = str(phone_cfg.get("github_token") or "").strip()
    if github_token and not github_token.startswith("PASTE"):
        env["DIAMONDX10_GITHUB_TOKEN"] = github_token
    # Observe is the engine default on the bridge; set it
    # explicitly too unless both arming keys are present. The
    # launcher never sets DX10_ARM_ORDERS itself — that key must
    # come from the operator's shell.
    if orders_armed(cfg, env):
        env.pop("DX10_OBSERVE", None)
    else:
        env["DX10_OBSERVE"] = "1"
    return env


# ------------------------------------------------------------------
# bridge health + account gate
# ------------------------------------------------------------------
def health_check(phone_cfg, cfg, adapter=None):
    """Bridge auth + MT5 round-trip + account gate.

    Returns (ok, info, error). info carries only non-secret
    account facts (login/server/balance/trade_mode/via_flag).
    Refuses (ok=False) on auth failure, dead bridge, missing
    account_info, login mismatch after a login attempt, or an
    account the Windows account gate would refuse.
    """
    from diamondx10.execution import account_gate
    from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

    if adapter is None:
        adapter = MT5BridgeAdapter(
            host=str(phone_cfg.get("mt5_bridge_host") or "127.0.0.1"),
            port=int(phone_cfg.get("mt5_bridge_port") or 18812),
            secret=str(phone_cfg["bridge_secret"]).strip())
    try:
        if not adapter.initialize():
            return False, {}, ("bridge initialize() failed: "
                               f"{adapter.last_error()}")
    except ConnectionError as exc:
        return False, {}, f"bridge unreachable/auth failed: {exc}"
    except Exception as exc:  # noqa: BLE001 — health check khong raise
        return False, {}, f"bridge health check error: {exc}"
    account = adapter.account_info()
    want_login = int(str(phone_cfg["mt5_login"]).strip())
    if account is None or int(getattr(account, "login", 0) or 0) != want_login:
        ok = adapter.login(want_login,
                           password=str(phone_cfg["mt5_password"]),
                           server=str(phone_cfg["mt5_server"]).strip())
        if not ok:
            return False, {}, ("MT5 login via bridge failed: "
                               f"{adapter.last_error()}")
        account = adapter.account_info()
    if account is None:
        return False, {}, "account_info() returned None after login"
    server = str(getattr(account, "server", "")
                 or phone_cfg["mt5_server"])
    allowed, via_flag = account_gate(cfg, adapter, account, server)
    info = {
        "login": int(getattr(account, "login", 0) or 0),
        "server": server,
        "balance": float(getattr(account, "balance", 0.0) or 0.0),
        "trade_mode": getattr(account, "trade_mode", None),
        "via_flag": bool(via_flag),
    }
    if not allowed:
        return False, info, (
            "account gate REFUSED this account (not demo and the "
            "active broker profile has no allow_non_demo) — same "
            "refusal as Windows. Live will not start.")
    return True, info, ""


def revive_bridge():
    """Best-effort bridge/MT5 revive via ~/mt5bridge.sh."""
    script = Path.home() / "mt5bridge.sh"
    if not script.exists():
        return False
    try:
        subprocess.Popen(["bash", str(script)],
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


# ------------------------------------------------------------------
# components + supervisor (watchdog)
# ------------------------------------------------------------------
def components_for(cfg, armed, quickstart_mod=None):
    """Headless components, identical to Windows quickstart.

    In observe the Telegram listener is dropped: the unverified
    node must not consume getUpdates or act on taps.
    """
    qs = quickstart_mod or _load_quickstart()
    components = qs._headless_components(cfg)
    if not armed:
        components = [(n, a) for n, a in components if n != "listener"]
    return components


def _needs_health(name):
    return name.startswith("live-") or name == "listener"


class Supervisor:
    """Watchdog over the headless components.

    Restarts crashed children with backoff, health-gates live
    restarts on the MT5 bridge (reviving it when possible), and
    sends one Telegram private alert per restart-loop episode.
    Seams (popen_fn/sleep_fn/clock_fn/health_fn/revive_fn/
    alert_fn) exist for tests.
    """

    def __init__(self, components, env, *, popen_fn=None,
                 sleep_fn=None, clock_fn=None, health_fn=None,
                 revive_fn=None, alert_fn=None, log_path=None,
                 poll_s=1.0):
        self.components = list(components)
        self.env = env
        self._popen = popen_fn or subprocess.Popen
        self._sleep = sleep_fn or time.sleep
        self._clock = clock_fn or time.monotonic
        self._health = health_fn or (lambda: (True, ""))
        self._revive = revive_fn or revive_bridge
        self._alert = alert_fn or (lambda text: None)
        self._poll_s = poll_s
        self._log_path = Path(log_path) if log_path else (
            REPO_ROOT / "logs" / "android-live.log")
        self._log_lock = threading.Lock()
        self._procs = {}
        self._state = {
            name: {"restarts": [], "backoff_idx": 0,
                   "started_at": None, "next_start": 0.0,
                   "alerted": False}
            for name, _argv in self.components}
        self.alerts_sent = []

    # --- logging ---------------------------------------------------
    def _write_log(self, line):
        with self._log_lock:
            try:
                self._log_path.parent.mkdir(parents=True, exist_ok=True)
                if (self._log_path.exists()
                        and self._log_path.stat().st_size > LOG_MAX_BYTES):
                    self._log_path.replace(
                        self._log_path.with_suffix(".log.1"))
                with open(self._log_path, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            except OSError:
                pass
        print(line, flush=True)

    def _pump(self, name, proc):
        try:
            for line in proc.stdout:
                self._write_log(f"[{name}] {line.rstrip()}")
        except Exception:  # noqa: BLE001 — pipe dong thi thread xong
            pass

    # --- lifecycle -------------------------------------------------
    def _start(self, name, argv):
        proc = self._popen(argv, cwd=str(REPO_ROOT), env=self.env,
                           stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True,
                           bufsize=1)
        self._procs[name] = proc
        state = self._state[name]
        state["started_at"] = self._clock()
        thread = threading.Thread(target=self._pump, args=(name, proc),
                                  daemon=True)
        thread.start()
        self._write_log(f"[watchdog] started {name}")
        return proc

    def _stop_all(self, timeout=10):
        for name, proc in list(self._procs.items()):
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=timeout)
                    except Exception:  # noqa: BLE001
                        proc.kill()
            except Exception:  # noqa: BLE001 — dung sach, nuot loi
                pass
            self._write_log(f"[watchdog] stopped {name}")
        self._procs.clear()

    def _schedule_restart(self, name, reason):
        now = self._clock()
        state = self._state[name]
        state["restarts"] = [t for t in state["restarts"]
                             if now - t <= LOOP_WINDOW_S]
        state["restarts"].append(now)
        backoff = BACKOFF_S[min(state["backoff_idx"], len(BACKOFF_S) - 1)]
        state["backoff_idx"] += 1
        state["next_start"] = now + backoff
        self._write_log(
            f"[watchdog] {name} {reason} — restart in {backoff:g}s "
            f"(restart #{len(state['restarts'])} in "
            f"{LOOP_WINDOW_S:g}s window)")
        if (len(state["restarts"]) >= LOOP_MAX_RESTARTS
                and not state["alerted"]):
            state["alerted"] = True
            text = (f"DX10 Android watchdog: component {name} is in "
                    f"a restart loop ({len(state['restarts'])} "
                    f"restarts in {LOOP_WINDOW_S:g}s). Backing off "
                    f"to {backoff:g}s retries. Check the phone "
                    f"(MT5/bridge/Termux).")
            self.alerts_sent.append(text)
            try:
                self._alert(text)
            except Exception:  # noqa: BLE001 — alert loi khong dung watchdog
                pass

    def _try_start(self, name, argv):
        if _needs_health(name):
            ok, detail = self._health()
            if not ok:
                self._write_log(
                    f"[watchdog] {name} start held: bridge health "
                    f"failed ({detail}) — reviving bridge")
                self._revive()
                self._sleep(10)
                ok, detail = self._health()
            if not ok:
                self._schedule_restart(
                    name, f"held by bridge health ({detail})")
                return False
        try:
            self._start(name, argv)
            return True
        except Exception as exc:  # noqa: BLE001 — khoi dong loi thi backoff
            self._schedule_restart(name, f"failed to start ({exc})")
            return False

    def _agent_loop_watchdog(self):
        """agent_loop (kenh GitHub VM<->phone) chet lang le khi
        HyperOS giet tien trinh Termux nhan roi (2026-12-17: dung
        sau 20:44, engine van song). Engine kiem tra heartbeat
        cua agent_loop; qua 12 phut khong tuoi thi khoi dong lai
        detached (setsid) de autorun restart engine khong giet
        agent_loop theo."""
        try:
            import subprocess as _sp
            hb = Path.home() / "dx10-agent-state" / "agent-heartbeat"
            fresh = False
            if hb.exists():
                age = time.time() - hb.stat().st_mtime
                fresh = age < 720
            if fresh:
                return
            alive = _sp.run(["pgrep", "-f", "agent_loop.sh"],
                            capture_output=True).returncode == 0
            if alive:
                return
            root = Path(__file__).resolve().parent.parent
            _sp.Popen(
                ["bash", "-c",
                 "setsid nohup bash phone-ta/agent_loop.sh "
                 ">> \"$HOME/agent-loop-watchdog.log\" 2>&1 &"],
                cwd=str(root))
            self._write_log("[watchdog] agent_loop heartbeat stale "
                            "— restarted detached")
        except Exception:  # noqa: BLE001 — watchdog khong duoc giet engine
            pass

    def run(self, max_runtime_s=None):
        """Supervise until Ctrl+C (return 0) or max_runtime_s."""
        started = self._clock()
        last_touch = 0.0
        try:
            while True:
                now = self._clock()
                if (max_runtime_s is not None
                        and now - started >= max_runtime_s):
                    break
                if now - last_touch >= HEARTBEAT_TOUCH_S:
                    node_mode.touch()
                    last_touch = now
                    self._agent_loop_watchdog()
                for name, argv in self.components:
                    state = self._state[name]
                    proc = self._procs.get(name)
                    if proc is not None:
                        code = proc.poll()
                        if code is None:
                            if (state["started_at"] is not None
                                    and now - state["started_at"]
                                    >= STABLE_RESET_S):
                                state["backoff_idx"] = 0
                                state["restarts"] = []
                                state["alerted"] = False
                                state["started_at"] = now
                            continue
                        del self._procs[name]
                        self._schedule_restart(
                            name, f"exited with code {code}")
                    if now >= state["next_start"]:
                        self._try_start(name, argv)
                self._sleep(self._poll_s)
        except KeyboardInterrupt:
            self._write_log("[watchdog] Ctrl+C — stopping components")
        finally:
            self._stop_all()
        return 0


# ------------------------------------------------------------------
# main
# ------------------------------------------------------------------
def _telegram_alert_fn(cfg):
    def _alert(text):
        from diamondx10 import telegram as telegram_mod
        return telegram_mod.send_message(text, cfg=cfg)
    return _alert


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="DX10 Android live launcher (observe by default)")
    parser.add_argument("--config", default=None,
                        help="phone-ta/config.json path")
    parser.add_argument("--check-only", action="store_true",
                        help="generate config + health check, then exit")
    args = parser.parse_args(argv)

    from diamondx10.killswitch import status as kill_switch_status
    from diamondx10.observe import (arm_requested_but_incomplete,
                                    observe_banner, orders_armed)

    phone_cfg = load_phone_config(args.config)
    cfg = generate_config(phone_cfg)
    _log("config.yaml generated from config.example.yaml "
         "(quickstart parity; no secrets written).")
    env = build_child_env(phone_cfg, cfg)
    # Node guard (Phase C): launcher checks the cross-node
    # heartbeat before starting components. The live child is
    # the primary claimer; the launcher waits while the other
    # node is active and releases the marker after shutdown.
    from diamondx10.node_guard import build_node_guard

    node_guard = build_node_guard(cfg, env=env, primary=True)
    if node_guard is not None:
        env["DX10_NODE_ID"] = node_guard.node_id
    os.environ.update({k: v for k, v in env.items()
                       if k not in ("PATH",)})
    armed = orders_armed(cfg, env)
    if arm_requested_but_incomplete(cfg, env):
        _log("WARNING: arming requested with only ONE key "
             "(need android_live.arm_orders=true AND "
             "DX10_ARM_ORDERS=1) — staying in OBSERVE mode.")
    _log(observe_banner(cfg, env))

    existing = node_mode.read_mode()
    if (existing and node_mode.live_mode_active()
            and node_mode.pid_alive(existing.get("pid"))):
        raise SystemExit(
            "live_android: another live launcher is already "
            f"running (pid {existing.get('pid')}, mode "
            f"{existing.get('mode')}). Stop it first (Ctrl+C in "
            "its Termux session).")
    mode_name = "live-armed" if armed else "live-observe"
    node_mode.write_mode(mode_name)
    try:
        ok, info, error = health_check(phone_cfg, cfg)
        if not ok:
            raise SystemExit(
                f"live_android: bridge/MT5 health check FAILED — "
                f"refusing to start live. {error}")
        _log(f"bridge health OK: login {info['login']} @ "
             f"{info['server']}, balance {info['balance']:.2f}, "
             f"trade_mode {info['trade_mode']}"
             + (" (accepted via allow_non_demo)" if info["via_flag"]
                else ""))
        ks = kill_switch_status()
        _log("kill switch: " + (
            f"ENGAGED (reason: {ks['reason'] or '?'}, by "
            f"{ks['by'] or '?'}) — cycles reconcile only"
            if ks["engaged"] else "off"))
        # Node guard (Phase C): never fight the other node. While
        # its heartbeat is fresh, wait and recheck; the live
        # child claims the heartbeat once we start.
        if node_guard is not None:
            decision = node_guard.startup()
            _log(f"node guard: node {node_guard.node_id} is "
                 f"{decision['role']} — {decision['reason']}")
            if decision["role"] != "active" and not args.check_only:
                from diamondx10.node_guard import wait_for_active

                wait_for_active(node_guard)
                _log(f"node guard: node {node_guard.node_id} is "
                     f"now {node_guard.role}")
        if args.check_only:
            _log("check-only: config + health OK. Not starting "
                 "components.")
            return 0
        components = components_for(cfg, armed)
        _log("components: " + ", ".join(n for n, _a in components)
             + ("" if armed else
                " (listener omitted in observe mode)"))

        def _health():
            ok_h, _info, err = health_check(phone_cfg, cfg)
            return ok_h, err

        supervisor = Supervisor(
            components, env, health_fn=_health,
            alert_fn=_telegram_alert_fn(cfg))
        _log("live engine starting — Ctrl+C stops everything and "
             "releases the TA writer lock.")
        return supervisor.run()
    finally:
        # Graceful shutdown marker (Phase C): the other node can
        # claim immediately instead of waiting out the freshness
        # window. The live child also releases on its own exit;
        # release() is idempotent and only fires while the
        # heartbeat is still ours.
        if node_guard is not None:
            node_guard.release()
        node_mode.clear_mode(pid=os.getpid())


if __name__ == "__main__":
    raise SystemExit(main())
