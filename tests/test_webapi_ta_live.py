"""Test GET /api/ta-live — ban ghi TA chu ky live moi nhat (muc 83).

Endpoint doc mirror local decisions/ta-sync/<desk>-latest.json do live
ghi moi chu ky. Mirror thieu/hong -> record null (200), khong bao gio
500. Chay server that trong thread (nhu test_webapi_news.py) roi goi
bang urllib stdlib. Khong goi MT5 that, khong gui Telegram that.
"""
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import uvicorn

from diamondx10 import webapi
from diamondx10.webapi import create_app


# --- HTTP helper (stdlib) + cookie xu ly auth neu co (nhu test_webapi_news) ---

_AUTH = {"cookie": None, "tried": False}
_APP = {"app": None}


def _raw_req(base, method, path, payload=None, headers=None):
    data = None
    hdrs = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    request = urllib.request.Request(base + path, data=data,
                                     headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            ctype = resp.headers.get("Content-Type") or ""
            if "application/json" in ctype:
                return resp.status, json.loads(body), resp.headers
            return resp.status, body, resp.headers
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(body), exc.headers
        except ValueError:
            return exc.code, body, exc.headers


def _peek_code():
    application = _APP.get("app")
    if application is None:
        return None
    manager = getattr(application.state, "otp_manager", None)
    if manager is None:
        return None
    try:
        return manager.peek_otp()
    except Exception:  # noqa: BLE001 — khong doc duoc ma thi thoi
        return None


def _obtain_session_cookie(base):
    code = None
    for _ in range(4):
        code = _peek_code()
        if code:
            break
        status, body, _hdrs = _raw_req(
            base, "POST", "/api/auth/request-otp", {})
        if status == 404:
            return None
        if status == 429:
            wait = 1
            if isinstance(body, dict):
                try:
                    wait = float(body.get("retry_after") or 1)
                except (TypeError, ValueError):
                    wait = 1
            time.sleep(min(wait, 20) + 0.5)
            continue
        if status != 200:
            return None
        code = _peek_code()
        break
    if not code:
        return None
    status, _body, hdrs = _raw_req(
        base, "POST", "/api/auth/verify-otp", {"code": code})
    if status == 200 and hdrs.get("Set-Cookie"):
        return hdrs["Set-Cookie"].split(";", 1)[0]
    return None


def _ensure_auth(base):
    if _AUTH["tried"]:
        return _AUTH["cookie"]
    _AUTH["tried"] = True
    _AUTH["cookie"] = _obtain_session_cookie(base)
    return _AUTH["cookie"]


def _req(base, method, path, payload=None):
    headers = {}
    if _AUTH["cookie"]:
        headers["Cookie"] = _AUTH["cookie"]
    status, body, _hdrs = _raw_req(base, method, path, payload, headers)
    if status == 401:
        cookie = _ensure_auth(base)
        if cookie:
            headers["Cookie"] = cookie
            status, body, _hdrs = _raw_req(base, method, path, payload,
                                           headers)
    return status, body


def _get(base, path):
    return _req(base, "GET", path)


def _free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _run_server(application):
    port = _free_port()
    config = uvicorn.Config(application, host="127.0.0.1", port=port,
                            log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            status, _, _ = _raw_req(base, "GET", "/api/auth/status")
            if status == 200:
                break
        except Exception:  # noqa: BLE001 — cho server len
            pass
        time.sleep(0.1)
    else:
        raise RuntimeError("server webapi khong len trong 15 giay")

    def _stop():
        server.should_exit = True
        thread.join(timeout=10)

    return base, _stop


@pytest.fixture(scope="module")
def base():
    application = create_app()
    _APP["app"] = application
    url, stop = _run_server(application)
    yield url
    stop()


# --- Ban ghi gia (giong ban ghi live that 2026-12-04 11:00 UTC) ---

def _record_hold():
    return {
        "desk": "xauusd", "symbol": "XAUUSD",
        "updated_utc": "2026-12-04T11:00:00.029518+00:00",
        "cycle_time_utc": "2026-12-04T11:00:00.012010+00:00",
        "stamp": "20261204-1100",
        "indicators": {"sma10": 3641.4029, "sma30": 3652.9517,
                       "rsi": 55.0354, "adx": 50.1705,
                       "atr_pct": 0.0020758, "h1_trend": "down"},
        "ta_signal": "HOLD",
        "ta_reason": "SMA10 (3641.40) < SMA30 (3652.95) but RSI (55.0)"
                     " >= 45 — bearish momentum lost, no SELL",
        "fa": None, "ai": None,
        "gates": {"kill_switch": False, "session": True,
                  "market_closed": False, "margin": None,
                  "trade_allowed": None},
        "decision": "HELD",
        "reason": "SMA10 (3641.40) < SMA30 (3652.95) but RSI (55.0)"
                  " >= 45 — bearish momentum lost, no SELL",
        "price": None, "sl": None, "tp": None, "volume": None,
        "risk_usd": None, "pending_order_id": None,
    }


def _record_blocked():
    rec = _record_hold()
    rec.update({
        "ta_signal": "SELL", "decision": "BLOCKED-FA-CONFLICT",
        "reason": "TA: SELL; FA: buy (confidence 0.615) — FA strongly"
                  " conflicts with TA, blocked from entering.",
        "price": 3638.558, "sl": 3666.0695, "tp": 3597.2908,
        "volume": 0.07, "risk_usd": 192.57,
    })
    rec["fa"] = {"direction": "buy", "confidence": 0.615,
                 "factor": 0.0, "blocked": True, "status": "blocked"}
    rec["ai"] = {"win_prob": 0.2547, "blocked": False}
    return rec


@pytest.fixture()
def mirror_dir(tmp_path, monkeypatch):
    """Thu muc mirror tro toi dir tam; tra Path cua dir."""
    monkeypatch.setattr(webapi, "local_mirror_dir", lambda: tmp_path)
    return tmp_path


def _write_mirror(mirror_dir, desk, record):
    path = Path(mirror_dir) / f"{desk}-latest.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_ta_live_requires_auth(base):
    """Khong co cookie session thi 401 (giong cac /api/* khac)."""
    status, _body, _hdrs = _raw_req(base, "GET", "/api/ta-live")
    assert status == 401


def test_ta_live_record_present(base, mirror_dir):
    _write_mirror(mirror_dir, "xauusd", _record_hold())
    status, body = _get(base, "/api/ta-live?desk=xauusd")
    assert status == 200
    assert body["desk"] == "xauusd"
    rec = body["record"]
    assert rec is not None
    assert rec["symbol"] == "XAUUSD"
    assert rec["ta_signal"] == "HOLD"
    assert rec["decision"] == "HELD"
    assert rec["indicators"]["rsi"] == pytest.approx(55.0354)
    assert rec["indicators"]["h1_trend"] == "down"
    assert rec["fa"] is None and rec["ai"] is None
    assert rec["updated_utc"].startswith("2026-12-04T11:00")


def test_ta_live_record_with_fa_ai(base, mirror_dir):
    _write_mirror(mirror_dir, "xauusd", _record_blocked())
    status, body = _get(base, "/api/ta-live?desk=xauusd")
    assert status == 200
    rec = body["record"]
    assert rec["decision"] == "BLOCKED-FA-CONFLICT"
    assert rec["fa"]["direction"] == "buy"
    assert rec["fa"]["confidence"] == pytest.approx(0.615)
    assert rec["fa"]["blocked"] is True
    assert rec["ai"]["win_prob"] == pytest.approx(0.2547)
    assert rec["price"] == pytest.approx(3638.558)
    assert rec["volume"] == pytest.approx(0.07)


def test_ta_live_default_desk(base, mirror_dir):
    _write_mirror(mirror_dir, "xauusd", _record_hold())
    status, body = _get(base, "/api/ta-live")
    assert status == 200
    assert body["desk"] == "xauusd"
    assert body["record"] is not None


def test_ta_live_missing_mirror_null(base, mirror_dir):
    status, body = _get(base, "/api/ta-live?desk=xauusd")
    assert status == 200
    assert body["desk"] == "xauusd"
    assert body["record"] is None


def test_ta_live_desk_no_record_null(base, mirror_dir):
    _write_mirror(mirror_dir, "xauusd", _record_hold())
    status, body = _get(base, "/api/ta-live?desk=crypto")
    assert status == 200
    assert body["desk"] == "crypto"
    assert body["record"] is None


def test_ta_live_malformed_mirror_null(base, mirror_dir):
    (Path(mirror_dir) / "xauusd-latest.json").write_text(
        "{khong phai json", encoding="utf-8")
    status, body = _get(base, "/api/ta-live?desk=xauusd")
    assert status == 200
    assert body["record"] is None


def test_ta_live_bad_desk_null(base, mirror_dir):
    _write_mirror(mirror_dir, "xauusd", _record_hold())
    status, body = _get(base, "/api/ta-live?desk=..%2Fsecret")
    assert status == 200
    assert body["record"] is None
