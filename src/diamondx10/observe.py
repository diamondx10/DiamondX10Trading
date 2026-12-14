"""Observe mode (Android live parity, Phase B): run the full live
cycle with every order path gated OFF.

Why: the Android node must prove itself (Phase D parity + test-mode
fill + shadow week) before it may place real orders. Until then it
runs in OBSERVE mode: signals, gates, pending-order computation,
portfolio review and rule-104 evaluation all run exactly as on
Windows, but order_send / close calls are intercepted and logged
as would-be actions, and no tappable Telegram recommendation is
ever sent from the unverified node.

When is observe active?
- DX10_OBSERVE=1 (explicit, any platform — used for shadow runs), OR
- DX10_MT5_BRIDGE is set (Android/Termux node) AND orders are not
  armed. Android therefore defaults to observe even if the
  launcher forgets to set DX10_OBSERVE.

Arming (Phase D, after verification) requires BOTH keys:
- config: android_live.arm_orders: true in config.yaml, AND
- env:    DX10_ARM_ORDERS=1 exported by the operator.
Either key alone keeps observe on. Windows is unaffected: without
the bridge env and without DX10_OBSERVE, observe is always off.

Intercept points (defense in depth):
- execution.place_demo_order / close_position return OBSERVE
  results without calling order_send (account + margin gates still
  run, so gate parity is preserved).
- live.process_symbol computes the would-be pending order but
  creates no PendingOrderStore record and appends no position.
- live._maybe_send_alert sends nothing; portfolio review uses an
  in-memory observe close store (no tappable pending closes) and
  no Telegram send; rule 104 logs would-be closes.
- listener.run_listener refuses to poll in observe (no getUpdates
  consumer on the unverified node, no tap can be acted on).
"""
import os

from .decisions import log_decision

OBSERVE_ENV = "DX10_OBSERVE"
ARM_ENV = "DX10_ARM_ORDERS"
BRIDGE_ENV = "DX10_MT5_BRIDGE"

_TRUTHY = ("1", "true", "yes", "on")


def _env(env):
    return os.environ if env is None else env


def _truthy(value):
    return str(value or "").strip().lower() in _TRUTHY


def orders_armed(cfg=None, env=None):
    """True only with BOTH arming keys (config + env).

    config key: android_live.arm_orders is True in config.yaml.
    env key: DX10_ARM_ORDERS == "1" exactly. Anything else (missing
    config section, "true", "yes", unset env) does NOT arm.
    """
    env = _env(env)
    if str(env.get(ARM_ENV) or "").strip() != "1":
        return False
    section = ((cfg or {}).get("android_live") or {})
    return isinstance(section, dict) and section.get("arm_orders") is True


def observe_enabled(cfg=None, env=None):
    """True when order paths must be gated off (see module doc)."""
    env = _env(env)
    if _truthy(env.get(OBSERVE_ENV)):
        return True
    if _truthy(env.get(BRIDGE_ENV)) and not orders_armed(cfg, env):
        return True
    return False


def arm_requested_but_incomplete(cfg=None, env=None):
    """Operator asked to arm (one key set) but the other is missing.

    The launcher uses this to warn loudly instead of silently
    staying in observe.
    """
    env = _env(env)
    section = ((cfg or {}).get("android_live") or {})
    cfg_key = isinstance(section, dict) and section.get("arm_orders") is True
    env_key = str(env.get(ARM_ENV) or "").strip() == "1"
    return cfg_key != env_key


def log_would_be(symbol, action, reason, desk="DEMO", manager=""):
    """Record a would-be action in the decisions log + terminal.

    action is the full OBSERVE-* action name (e.g.
    OBSERVE-WOULD-PLACE). Never raises: logging must not break a
    live cycle.
    """
    line = f"[OBSERVE] {action} {symbol}: {reason}"
    print(line, flush=True)
    try:
        log_decision(symbol, action, reason, desk=desk, manager=manager)
    except Exception:  # noqa: BLE001 — log loi khong hong chu ky
        pass
    return line


def observe_banner(cfg=None, env=None):
    """One-line mode banner for launcher/loop startup."""
    if observe_enabled(cfg, env):
        return ("OBSERVE MODE: order paths GATED OFF — signals, gates, "
                "review and rule-104 run, would-be actions are logged, "
                "no order_send, no Telegram recommendations. Arming "
                "needs android_live.arm_orders=true AND "
                "DX10_ARM_ORDERS=1 (Phase D).")
    if orders_armed(cfg, env):
        return ("ARMED MODE: android_live.arm_orders=true AND "
                "DX10_ARM_ORDERS=1 — real order paths ENABLED.")
    return "Normal mode (observe off)."
