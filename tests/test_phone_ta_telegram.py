"""Phone TA Telegram HTML-safety tests.

Regression for 2026-12-14 on-device failure: the first takeover
alert never arrived — fmt_post embedded the raw TA reason
("SMA12 (3710.63) < SMA34 ...") into a parse_mode=HTML message,
Telegram rejected it with 400 "can't parse entities". Format B
(format_aura_post) already escaped; the private fmt_post did not.
send_telegram also swallowed Telegram's error description, making
the 400 undiagnosable from the log.
"""

import importlib.util
import io
import json
import re
import urllib.error
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load_phone_ta():
    spec = importlib.util.spec_from_file_location(
        "phone_ta", REPO / "phone-ta" / "phone_ta.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


IND = {
    "price": 3704.75, "sma10": 3710.63, "sma34": 3724.52,
    "rsi": 16.1, "adx": 38.4, "h1_trend": "down", "d1_trend": "up",
    "d1_persist": 2, "d1_adx": 12.2, "sl": None, "tp": None,
}


def _raw_html_violations(text):
    stripped = re.sub(r"</?(b|i|u|s|code|pre|a|blockquote)[^>]*>",
                      "", text)
    angles = [c for c in stripped if c in "<>"]
    amps = re.findall(r"&(?!lt;|gt;|amp;|quot;|#\d+;)", stripped)
    return angles, amps


def test_fmt_post_escapes_reason_angle_brackets():
    m = _load_phone_ta()
    reason = ("SMA12 (3710.63) < SMA34 (3724.52) but RSI (16.1) "
              "outside sell band 30-50 & ADX > 35")
    post = m.fmt_post("HOLD", reason, IND, "2026-12-14 04:30")
    assert "&lt;" in post and "&gt;" in post and "&amp;" in post
    angles, amps = _raw_html_violations(post)
    assert angles == [] and amps == []


def test_fmt_post_buy_sell_lines_html_safe():
    m = _load_phone_ta()
    ind = dict(IND, sl=3690.5, tp=3740.25)
    post = m.fmt_post("BUY", "all XA-AW1 gates pass", ind,
                      "2026-12-14 05:00", source="mt5")
    angles, amps = _raw_html_violations(post)
    assert angles == [] and amps == []
    assert "SL 3,690.50" in post


def test_format_aura_post_html_safe_for_live_record():
    m = _load_phone_ta()
    record = {
        "stamp": "20261214-0430",
        "cycle_time_utc": "2026-12-14T04:30:00+00:00",
        "ta_signal": "HOLD",
        "ta_reason": ("SMA12 (3710.63) < SMA34 (3724.52) but RSI "
                      "(16.1) outside sell band 30-50"),
        "indicators": {
            "sma10": 3710.63, "sma30": 3724.52, "rsi": 16.1,
            "adx": 38.4, "atr_pct": 0.0022, "h1_trend": "down",
            "d1_trend": "up", "d1_adx": 12.2,
        },
    }
    post = m.format_aura_post(record)
    angles, amps = _raw_html_violations(post)
    assert angles == [] and amps == []


def test_send_telegram_logs_error_description(monkeypatch, caplog):
    m = _load_phone_ta()
    body = json.dumps({
        "ok": False, "error_code": 400,
        "description": "Bad Request: can't parse entities: "
                       "Unsupported start tag \"sma34\"",
    }).encode()

    def fake_urlopen(url, data=None, timeout=0):
        raise urllib.error.HTTPError(
            url, 400, "Bad Request", hdrs=None, fp=io.BytesIO(body))

    monkeypatch.setattr(m.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    cfg = {"telegram_bot_token": "t", "telegram_chat_id": "1"}
    with caplog.at_level("WARNING"):
        ok = m.send_telegram(cfg, "x")
    assert ok is False
    assert "can't parse entities" in caplog.text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_bridge_last_error_and_account_return_tuples():
    """Lists cross rpyc by reference; formatting the netref
    client-side hits the blocked __format__ dunder and masks
    the real MT5 error (2026-12-14 on-device failure).
    exposed_last_error / exposed_dx_account must return
    tuples (by value)."""
    src = (REPO / "phone-ta" / "bridge_server.py").read_text(
        encoding="utf-8")
    assert "return (int(err[0]), str(err[1]))" in src
    assert "return (int(acct.login), str(acct.server)," in src
    assert "return [int(err[0])" not in src


def test_bridge_initialize_uses_terminal_path():
    """Bare MT5 initialize() cannot find a /portable terminal
    (-10003 IPC not found, 2026-12-14). The bridge must pass
    the in-prefix terminal64.exe path."""
    src = (REPO / "phone-ta" / "bridge_server.py").read_text(
        encoding="utf-8")
    assert r'"initialize",' in src
    assert "MetaTrader 5" in src and "terminal64.exe" in src
