"""Day ket qua TA live len GitHub (muc 83) — de Muse tren VM nam duoc TA.

Moi chu ky live M15, run_live_cycle() goi sync_result() voi ban ghi TA
cua tung symbol (live.py gan vao result["ta_sync"]). Ghi local mirror
(decisions/ta-sync/) LUON; day len GitHub (ta/<desk>-latest.json +
ta/<desk>-YYYYMMDD-HHMM.json cho su kien quyet dinh) khi co token
GitHub. Day loi KHONG BAO GIO lam hong live: log canh bao + tiep tuc,
thu lai chu ky sau.

Token: bien moi truong DIAMONDX10_GITHUB_TOKEN truoc, roi file DPAPI
(muc 83 — cung co che nhu mat khau MT5 muc 81, file rieng
github_token.bin). Token KHONG BAO GIO in ra, khong ghi plaintext
vao file/log/repo/setx. Khong co token thi chi ghi local mirror,
khong hoi, khong loi.

Chi dung stdlib urllib (khong dung helper verdict-push cua VM — may
Windows khong co Secure Vault). Contents API: GET sha hien tai roi
PUT base64, branch main, redirect tat, timeout 10 giay.
"""

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import dpapi as dpapi_mod
from .i18n import tprint
from .strategies.soft_rules import (
    hour_in_zone_from_bar_time,
    hour_utc_from_bar_time,
)

GITHUB_OWNER = "diamondx10"
GITHUB_REPO = "DiamondX10Trading"
GITHUB_BRANCH = "main"
GITHUB_TOKEN_ENV = "DIAMONDX10_GITHUB_TOKEN"
RETENTION_DAYS = 7
TIMEOUT_SECONDS = 10
API_BASE = "https://api.github.com"

_REPO_ROOT = Path(__file__).resolve().parents[2]


def load_token(env=None):
    """Token GitHub cho TA sync: env truoc, roi file DPAPI (Windows).

    Tra str hoac None neu chua co. Khong bao gio raise, khong bao
    gio in token."""
    env = env if env is not None else os.environ
    token = (env.get(GITHUB_TOKEN_ENV) or "").strip()
    if token:
        return token
    try:
        return dpapi_mod.load_github_token() or None
    except Exception:  # noqa: BLE001 — DPAPI loi thi coi nhu chua co token
        return None


def local_mirror_dir():
    """Thu muc local mirror: <repo>/decisions/ta-sync (khong push)."""
    return _REPO_ROOT / "decisions" / "ta-sync"


def _to_float(value):
    """float hoac None (gia tri khong phai so -> None, khong raise)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _to_str(value):
    """str hoac None."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def session_open(cfg, symbol, hour_utc, bar_time=None):
    """True/False neu gio hien tai nam trong cua mo lenh moi.

    Doc cac soft rule hour_window trong config (strategy.soft_rules)
    co scope trung symbol; mo chi khi gio nam trong TAT CA danh sach
    gio cua cac rule do (ngu nghia require). Khong co rule hour_window
    nao ap cho symbol -> True (khong co cua — live mo moi gio thi
    truong; muc 88, v52: session gate da go). Rule co khoa `tz` (v5,
    muc 94) danh gia gio theo mui gio do tu `bar_time` (epoch cua bar
    cuoi; tu dong theo DST) — thieu bar_time thi khong ket luan duoc
    (None). Rule khong `tz` danh gia theo `hour_utc` nhu cu; hour_utc
    None ma co bar_time thi suy ra tu bar_time. Khong bao gio raise.
    """
    if hour_utc is None:
        hour_utc = hour_utc_from_bar_time(bar_time)
    if hour_utc is None and bar_time is None:
        return None
    hour = None
    if hour_utc is not None:
        try:
            hour = int(hour_utc)
        except (TypeError, ValueError):
            return None
    try:
        rules = ((cfg or {}).get("strategy") or {}).get("soft_rules") or []
        windows = []
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            cond = rule.get("condition") or {}
            if cond.get("type") != "hour_window":
                continue
            scope = rule.get("scope") or {}
            scope_symbol = scope.get("symbol")
            scope_desk = scope.get("desk")
            if scope_symbol is not None and str(scope_symbol) != str(symbol):
                continue
            if scope_symbol is None and scope_desk is not None:
                continue  # rule theo desk, khong ap cho symbol cu the
            hours = cond.get("hours") or []
            windows.append(([int(h) for h in hours], cond.get("tz")))
        if not windows:
            return True  # khong co cua nao — luon mo (muc 88)
        for hours, tz_name in windows:
            if tz_name:
                zone_hour = hour_in_zone_from_bar_time(bar_time,
                                                       tz_name)
                if zone_hour is None:
                    return None
                if zone_hour not in hours:
                    return False
            else:
                if hour is None:
                    return None
                if hour not in hours:
                    return False
        return True
    except Exception:  # noqa: BLE001 — config la thi coi nhu khong biet
        return None


def build_record(*, cfg=None, desk, symbol, cycle_time, state=None,
                 result=None):
    """Xay ban ghi TA cho 1 symbol trong 1 chu ky (thuan, khong I/O).

    state: dict tich luy trong live.process_symbol (indicators,
    ta_signal, ta_reason, h1_trend, d1_trend, d1_adx, ai, fa, gates).
    result: dict ket qua process_symbol tra ve (status/reason/price/
    sl/tp/volume/risk_usd/pending_id). Thieu du lieu -> null, khong
    bao gio raise. d1_trend/d1_adx (muc 103, v72): trang thai D1 live
    DA tinh cho cac soft rule D1 — cung dinh dang voi h1_trend
    ('up'/'down'/'flat'); thieu -> null.
    """
    state = state if isinstance(state, dict) else {}
    result = result if isinstance(result, dict) else {}
    if isinstance(cycle_time, datetime):
        when = cycle_time
    else:
        when = datetime.now(timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    stamp = when.astimezone(timezone.utc).strftime("%Y%m%d-%H%M")
    indicators = state.get("indicators") if isinstance(
        state.get("indicators"), dict) else {}
    ai = state.get("ai") if isinstance(state.get("ai"), dict) else None
    fa = state.get("fa") if isinstance(state.get("fa"), dict) else None
    gates = state.get("gates") if isinstance(state.get("gates"), dict) else {}
    h1_trend = state.get("h1_trend")
    if isinstance(h1_trend, dict):
        h1_trend = _to_str(h1_trend.get("direction"))
    else:
        h1_trend = _to_str(h1_trend)
    d1_trend = state.get("d1_trend")
    if isinstance(d1_trend, dict):
        d1_trend = _to_str(d1_trend.get("direction"))
    else:
        d1_trend = _to_str(d1_trend)
    record = {
        "desk": str(desk),
        "symbol": str(symbol),
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "cycle_time_utc": when.astimezone(timezone.utc).isoformat(),
        "stamp": stamp,
        "indicators": {
            "sma10": _to_float(indicators.get("sma_fast")),
            "sma30": _to_float(indicators.get("sma_slow")),
            "rsi": _to_float(indicators.get("rsi")),
            "adx": _to_float(indicators.get("adx")),
            "atr_pct": _to_float(indicators.get("atr_pct")),
            "h1_trend": h1_trend,
            "d1_trend": d1_trend,
            "d1_adx": _to_float(state.get("d1_adx")),
        },
        "ta_signal": _to_str(state.get("ta_signal")),
        "ta_reason": _to_str(state.get("ta_reason")),
        "fa": fa,
        "ai": ai,
        "gates": {
            "kill_switch": gates.get("kill_switch"),
            "session": gates.get("session"),
            "market_closed": gates.get("market_closed"),
            "margin": gates.get("margin"),
            "trade_allowed": gates.get("trade_allowed"),
        },
        "decision": _to_str(result.get("status")),
        "reason": _to_str(result.get("reason")),
        "price": _to_float(result.get("price")),
        "sl": _to_float(result.get("sl")),
        "tp": _to_float(result.get("tp")),
        "volume": _to_float(result.get("volume")),
        "risk_usd": _to_float(result.get("risk_usd")),
        "pending_order_id": _to_str(result.get("pending_id")),
    }
    return record


def is_decision_event(record):
    """True neu chu ky nay la SU KIEN quyet dinh: co tin hieu BUY/SELL,
    hoac ket qua RECOMMENDED/TRADED/BLOCKED-*. HOLD lang le (khong tin
    hieu) va ERROR khong tin hieu thi khong phai su kien — tranh spam
    file dated. Khong bao gio raise."""
    if not isinstance(record, dict):
        return False
    if record.get("ta_signal") in ("BUY", "SELL"):
        return True
    decision = str(record.get("decision") or "")
    return decision in ("RECOMMENDED", "TRADED") or decision.startswith(
        "BLOCKED-")


def _latest_path(desk):
    return f"ta/{desk}-latest.json"


def _dated_path(desk, stamp):
    return f"ta/{desk}-{stamp}.json"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def _api_request(token, method, url, data=None):
    """1 request Contents API voi Bearer token. Tra (status, payload).
    Khong bao gio in token; loi HTTP thi raise HTTPError de caller xu ly.
    """
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(_NoRedirect())
    with opener.open(req, timeout=TIMEOUT_SECONDS) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        return resp.status, payload


def _contents_url(path):
    quoted = urllib.parse.quote(path, safe="/")
    return f"{API_BASE}/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{quoted}"


def _gh_get_sha(token, path):
    """Blob sha hien tai cua file, hoac None neu chua co (404)."""
    url = f"{_contents_url(path)}?ref={urllib.parse.quote(GITHUB_BRANCH, safe='')}"
    try:
        _, payload = _api_request(token, "GET", url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if isinstance(payload, dict):
        return payload.get("sha")
    return None


def _gh_put(token, path, message, raw_bytes):
    """Tao/cap nhat 1 file. Tra (ok, commit_sha_or_note)."""
    try:
        sha = _gh_get_sha(token, path)
        body = {
            "message": message,
            "content": base64.b64encode(raw_bytes).decode("ascii"),
            "branch": GITHUB_BRANCH,
        }
        if sha:
            body["sha"] = sha
        data = json.dumps(body).encode("utf-8")
        _, payload = _api_request(token, "PUT", _contents_url(path), data)
        commit = payload.get("commit") or {}
        return True, commit.get("sha") or "ok"
    except urllib.error.HTTPError as exc:
        return False, _api_error_note(exc)
    except Exception as exc:  # noqa: BLE001 — mang/redirect/timeout
        return False, f"{type(exc).__name__}: {exc}"[:200]


def _gh_list(token, path):
    """Liet ke thu muc. Tra list entries hoac None neu loi/khong co."""
    try:
        _, payload = _api_request(
            token, "GET",
            f"{_contents_url(path)}?ref={urllib.parse.quote(GITHUB_BRANCH, safe='')}")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        return None
    except Exception:  # noqa: BLE001 — mang/timeout -> coi nhu liet ke loi
        return None
    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list):
        return payload
    return None


def _gh_delete(token, path, message):
    """Xoa 1 file. Tra (ok, note); file da khong co thi ok=True."""
    try:
        sha = _gh_get_sha(token, path)
    except urllib.error.HTTPError:
        return False, "get sha failed"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"[:200]
    if sha is None:
        return True, "already gone"
    body = {"message": message, "sha": sha, "branch": GITHUB_BRANCH}
    data = json.dumps(body).encode("utf-8")
    try:
        _api_request(token, "DELETE", _contents_url(path), data)
        return True, "deleted"
    except urllib.error.HTTPError as exc:
        return False, _api_error_note(exc)
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"[:200]


def _api_error_note(exc):
    """Chuoi ngan tu HTTPError, khong lo body (khong lo token)."""
    try:
        body = exc.read().decode("utf-8", errors="replace")
        payload = json.loads(body)
        msg = payload.get("message", "")
        if msg:
            return f"HTTP {exc.code}: {msg}"[:200]
    except Exception:
        pass
    return f"HTTP {exc.code}: {exc.reason}"[:200]


def prune_remote_ta(token, desk, now, *, list_fn=None, delete_fn=None):
    """Xoa file TA dated cu hon RETENTION_DAYS. Khong bao gio xoa
    latest. Liet ke loi -> bo qua, khong fail. Tra
    {"pruned": [...], "skipped": None | "listing failed"}.
    list_fn/delete_fn: de test chen fake (mac dinh goi API that)."""
    list_fn = list_fn or (lambda path: _gh_list(token, path))
    delete_fn = delete_fn or (lambda path, msg: _gh_delete(token, path, msg))
    entries = list_fn("ta")
    if entries is None:
        return {"pruned": [], "skipped": "listing failed"}
    if isinstance(now, datetime):
        ref = now
    else:
        ref = datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    pattern = re.compile(rf"^ta/{re.escape(str(desk))}-(\d{{8}})-(\d{{4}})\.json$")
    pruned = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        path = entry.get("path") or ""
        match = pattern.match(path)
        if not match:
            continue
        try:
            stamp = datetime.strptime(match.group(1) + match.group(2),
                                      "%Y%m%d%H%M")
        except ValueError:
            continue
        stamp = stamp.replace(tzinfo=timezone.utc)
        age_days = (ref - stamp).total_seconds() / 86400.0
        if age_days <= RETENTION_DAYS:
            continue
        ok, _note = delete_fn(path, f"prune old TA {path}")
        if ok:
            pruned.append(path)
    return {"pruned": pruned, "skipped": None}


def write_local_mirror(record, *, event=False, local_dir=None):
    """Ghi local mirror: latest LUON, dated them khi event. Tra list
    duong dan da ghi. Co the raise OSError (caller bat)."""
    base = Path(local_dir) if local_dir is not None else local_mirror_dir()
    base.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")
    written = []
    latest = base / f"{record['desk']}-latest.json"
    latest.write_bytes(raw)
    written.append(str(latest))
    # Rule 112: mirror rieng tung symbol de tin TA tong hop Aura
    # doc du 3 symbol tu cac desk khac nhau.
    symbol = str(record.get("symbol") or "").upper()
    if symbol:
        per_symbol = base / f"{symbol}-latest.json"
        per_symbol.write_bytes(raw)
        written.append(str(per_symbol))
    if event:
        dated = base / f"{record['desk']}-{record['stamp']}.json"
        dated.write_bytes(raw)
        written.append(str(dated))
    return written


def sync_result(cfg, desk, result, *, token=None, push_fn=None,
                list_fn=None, delete_fn=None, now=None, local_dir=None,
                push_allowed=True):
    """Dong bo 1 ket qua live len GitHub (goi tu run_live_cycle).

    result: dict process_symbol tra ve, phai co khoa "ta_sync" (ban ghi
    build_record). Ghi local mirror LUON; day latest len GitHub; neu
    la su kien quyet dinh thi day them file dated + prune file cu
    (>7 ngay, khong xoa latest). Khong co token thi chi ghi local,
    khong loi. Day loi thi tra ok False + note, KHONG BAO GIO raise —
    live chay tiep, thu lai chu ky sau. Chi in canh bao khi day that
    BAI (co token) — khong spam khi chua co token.
    """
    record = result.get("ta_sync") if isinstance(result, dict) else None
    if not isinstance(record, dict):
        return {"ok": False, "pushed_latest": False, "pushed_event": False,
                "pruned": [], "note": "no ta_sync record"}
    event = is_decision_event(record)
    try:
        write_local_mirror(record, event=event, local_dir=local_dir)
    except OSError as exc:
        return {"ok": False, "pushed_latest": False, "pushed_event": False,
                "pruned": [], "note": f"local mirror failed: {exc}"[:200]}
    if not push_allowed:
        # Node guard (Phase C): a yielded node never writes TA
        # records — local mirror only, the active node owns
        # ta/<desk>-latest.json.
        return {"ok": False, "pushed_latest": False,
                "pushed_event": False, "pruned": [],
                "note": "node guard: TA write refused (another "
                        "node is active)"}
    if token is None:
        token = load_token()
    if not token:
        return {"ok": False, "pushed_latest": False, "pushed_event": False,
                "pruned": [], "note": "no github token"}
    raw = json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")
    stamp = record.get("stamp") or ""
    signal = record.get("ta_signal") or ""
    decision = record.get("decision") or ""
    push = push_fn or _gh_put
    try:
        ok_latest, note_latest = push(
            token, _latest_path(record["desk"]),
            f"ta sync {record['desk']} {stamp}: {signal} {decision}", raw)
        # Rule 112: ban ghi rieng tung symbol de hook kich hoat FA
        # theo symbol (ta/<SYMBOL>-latest.json).
        sym = str(record.get("symbol") or "").upper()
        if sym:
            try:
                push(token, f"ta/{sym}-latest.json",
                     f"ta sync {sym} {stamp}: {signal} {decision}", raw)
            except Exception:  # noqa: BLE001 — day phu loi thi bo qua
                pass
    except Exception as exc:  # noqa: BLE001 — day loi khong crash live
        ok_latest, note_latest = False, f"{type(exc).__name__}: {exc}"[:200]
    pushed_event = False
    pruned = []
    if ok_latest and event:
        try:
            ok_event, _note_event = push(
                token, _dated_path(record["desk"], stamp),
                f"ta event {record['desk']} {stamp}: {signal} {decision}", raw)
        except Exception as exc:  # noqa: BLE001
            ok_event, _note_event = False, f"{type(exc).__name__}: {exc}"[:200]
        pushed_event = bool(ok_event)
        prune = prune_remote_ta(token, record["desk"],
                                now or datetime.now(timezone.utc),
                                list_fn=list_fn, delete_fn=delete_fn)
        pruned = prune.get("pruned") or []
        if not ok_event:
            try:
                tprint("term.live.ta_sync_warn", cfg,
                       symbol=record.get("symbol"), note=_note_event)
            except Exception:  # noqa: BLE001 — in canh bao loi thi thoi
                pass
            return {"ok": False, "pushed_latest": True,
                    "pushed_event": False, "pruned": pruned,
                    "note": f"dated push failed: {_note_event}"[:200]}
    if not ok_latest:
        try:
            tprint("term.live.ta_sync_warn", cfg,
                   symbol=record.get("symbol"), note=note_latest)
        except Exception:  # noqa: BLE001 — in canh bao loi thi thoi
            pass
        return {"ok": False, "pushed_latest": False,
                "pushed_event": False, "pruned": pruned,
                "note": f"latest push failed: {note_latest}"[:200]}
    return {"ok": True, "pushed_latest": True, "pushed_event": pushed_event,
            "pruned": pruned, "note": "pushed"}


def read_symbol_mirror(symbol, *, local_dir=None):
    """Doc ban ghi TA moi nhat cua 1 symbol tu local mirror.

    Tra dict hoac None. Khong bao gio raise."""
    try:
        base = Path(local_dir) if local_dir is not None \
            else local_mirror_dir()
        path = base / f"{str(symbol).upper()}-latest.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001 — mirror loi thi coi nhu vang
        return None
