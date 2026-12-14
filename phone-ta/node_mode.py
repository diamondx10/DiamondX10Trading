#!/usr/bin/env python3
"""Android node mode lock — TA-only vs full-live writer exclusivity.

Phase B of Android live parity. On one phone exactly one process
may write TA (GitHub ta/xauusd-latest.json + Aura Format B):

- TA-only mode: phone_ta.py (run.sh) is the writer (takeover rules
  vs Windows unchanged).
- Full-live mode: the live engine (live_android.py via run-live.sh)
  is the writer through ta_sync + ta_raw_post, exactly like
  Windows. phone_ta.py must yield: it keeps computing for its
  private divergence alerts but writes nothing.

The live launcher owns decisions/android-node-mode.json:
  {mode: "live-observe"|"live-armed", pid, started_utc,
   heartbeat_utc}
It refreshes heartbeat_utc while running and removes the file on
clean exit. phone_ta.py treats a fresh heartbeat (<=180s) as
"live engine is the TA writer" and forces writer=False. A stale
lock (launcher died without cleanup) expires on its own, so
TA-only mode recovers without manual file surgery.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
MODE_FILE = REPO_ROOT / "decisions" / "android-node-mode.json"
LIVE_MODES = ("live-observe", "live-armed")
DEFAULT_MAX_AGE_S = 180.0


def _now():
    return datetime.now(timezone.utc)


def _path(path=None):
    return Path(path) if path is not None else MODE_FILE


def write_mode(mode, pid=None, path=None, now=None):
    """Claim the mode lock. Returns the state dict written."""
    now = now or _now()
    state = {
        "mode": str(mode),
        "pid": int(pid if pid is not None else os.getpid()),
        "started_utc": now.isoformat(),
        "heartbeat_utc": now.isoformat(),
    }
    target = _path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state


def touch(path=None, now=None):
    """Refresh heartbeat_utc in place. False when no lock exists."""
    state = read_mode(path)
    if state is None:
        return False
    state["heartbeat_utc"] = (now or _now()).isoformat()
    _path(path).write_text(json.dumps(state, indent=2),
                            encoding="utf-8")
    return True


def read_mode(path=None):
    try:
        data = json.loads(_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def clear_mode(path=None, pid=None):
    """Remove the lock. With pid given, only when it is ours."""
    target = _path(path)
    if pid is not None:
        state = read_mode(path)
        if state is not None and int(state.get("pid") or -1) != int(pid):
            return False
    try:
        target.unlink()
        return True
    except OSError:
        return False


def pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def heartbeat_age_s(state, now=None):
    try:
        stamp = datetime.fromisoformat(str(state.get("heartbeat_utc")))
    except (TypeError, ValueError):
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return ((now or _now()) - stamp).total_seconds()


def live_mode_active(max_age_s=DEFAULT_MAX_AGE_S, path=None, now=None):
    """True while a live launcher holds a fresh mode lock."""
    state = read_mode(path)
    if state is None or state.get("mode") not in LIVE_MODES:
        return False
    age = heartbeat_age_s(state, now=now)
    return age is not None and age <= float(max_age_s)
