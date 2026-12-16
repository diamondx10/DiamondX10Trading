"""Tests cho TA sync len GitHub (muc 83) — mock urllib + mock DPAPI.

Khong goi mang that, khong can Windows: push di qua push_fn fake,
DPAPI that duoc gia lap bang phep bien doi dao nguoc duoc
(b"DPAPI:" + plaintext[::-1]); hanh vi DPAPI that tren Windows
khong test duoc o day — chi test logic file IO + marshalling
ctypes + luong hoi 1 lan -> luu -> lan 2 khong hoi nua.
"""
import ctypes
import json
import sys
from ctypes import POINTER
from datetime import datetime, timezone

import pytest

from diamondx10 import dpapi
from diamondx10 import ta_sync


class _FakeCrypt32:
    """Fake DPAPI: ciphertext = b"DPAPI:" + plaintext[::-1]."""

    def __init__(self):
        self._kept = []

    def CryptProtectData(self, p_in, *args):
        blob_in = ctypes.cast(p_in, POINTER(dpapi._DataBlob)).contents
        raw = ctypes.string_at(blob_in.pbData, blob_in.cbData)
        enc = b"DPAPI:" + raw[::-1]
        buf = ctypes.create_string_buffer(enc, len(enc))
        self._kept.append(buf)
        blob_out = ctypes.cast(args[-1], POINTER(dpapi._DataBlob)).contents
        blob_out.cbData = len(enc)
        blob_out.pbData = ctypes.cast(buf, POINTER(ctypes.c_ubyte))
        return 1

    def CryptUnprotectData(self, p_in, *args):
        blob_in = ctypes.cast(p_in, POINTER(dpapi._DataBlob)).contents
        raw = ctypes.string_at(blob_in.pbData, blob_in.cbData)
        if not raw.startswith(b"DPAPI:"):
            return 0
        plain = raw[len(b"DPAPI:"):][::-1]
        buf = ctypes.create_string_buffer(plain, len(plain))
        self._kept.append(buf)
        blob_out = ctypes.cast(args[-1], POINTER(dpapi._DataBlob)).contents
        blob_out.cbData = len(plain)
        blob_out.pbData = ctypes.cast(buf, POINTER(ctypes.c_ubyte))
        return 1


class _FakeKernel32:
    def LocalFree(self, ptr):
        return None


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """Gia lap Windows: platform + APPDATA + DPAPI fake."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    fake = _FakeCrypt32()
    monkeypatch.setattr(dpapi, "_crypt32", lambda: fake)
    monkeypatch.setattr(dpapi, "_kernel32", lambda: _FakeKernel32())
    return tmp_path


# --- helpers ----------------------------------------------------------
def _cfg_with_session_gate():
    return {"strategy": {"soft_rules": [
        {"id": "xauusd-session-gate", "scope": {"symbol": "XAUUSD"},
         "effect": "require",
         "condition": {"type": "hour_window",
                       "hours": [7, 8, 9, 10, 11, 17, 18, 19, 20]}}]}}


def _state_buy():
    return {
        "indicators": {"sma_fast": 3640.1, "sma_slow": 3635.5, "rsi": 61.0,
                       "adx": 33.2, "atr_pct": 0.05},
        "ta_signal": "BUY", "ta_reason": "SMA 10 > SMA 30, RSI 61",
        "h1_trend": "up", "d1_trend": "up", "d1_adx": 27.4,
        "ai": {"win_prob": 0.52, "blocked": False},
        "fa": {"direction": "buy", "confidence": 0.615, "factor": 1.0,
               "blocked": False, "status": "ok"},
        "gates": {"kill_switch": False, "session": True,
                  "market_closed": False, "margin": True,
                  "trade_allowed": None},
    }


def _result_recommended():
    return {"status": "RECOMMENDED", "reason": "SMA 10 > SMA 30, RSI 61",
            "price": 3648.55, "sl": 3630.0, "tp": 3675.0, "volume": 0.01,
            "risk_usd": 200.0, "pending_id": "ord-1234abcd"}


def _record_buy(cfg=None):
    when = datetime(2026, 12, 4, 7, 15, tzinfo=timezone.utc)
    return ta_sync.build_record(cfg=cfg or _cfg_with_session_gate(),
                                desk="xauusd", symbol="XAUUSD",
                                cycle_time=when, state=_state_buy(),
                                result=_result_recommended())


# --- build_record -----------------------------------------------------
def test_build_record_schema():
    rec = _record_buy()
    assert rec["desk"] == "xauusd"
    assert rec["symbol"] == "XAUUSD"
    assert rec["stamp"] == "20261204-0715"
    assert rec["cycle_time_utc"].startswith("2026-12-04T07:15")
    assert rec["indicators"] == {"sma10": 3640.1, "sma30": 3635.5,
                                 "rsi": 61.0, "adx": 33.2, "atr_pct": 0.05,
                                 "h1_trend": "up", "d1_trend": "up",
                                 "d1_adx": 27.4}
    assert rec["ta_signal"] == "BUY"
    assert rec["fa"] == {"direction": "buy", "confidence": 0.615,
                         "factor": 1.0, "blocked": False, "status": "ok"}
    assert rec["ai"] == {"win_prob": 0.52, "blocked": False}
    assert rec["gates"] == {"kill_switch": False, "session": True,
                            "market_closed": False, "margin": True,
                            "trade_allowed": None}
    assert rec["decision"] == "RECOMMENDED"
    assert rec["price"] == 3648.55 and rec["sl"] == 3630.0
    assert rec["tp"] == 3675.0 and rec["volume"] == 0.01
    assert rec["risk_usd"] == 200.0
    assert rec["pending_order_id"] == "ord-1234abcd"
    json.dumps(rec)  # phai JSON-serializable


def test_build_record_missing_data_nulls_no_raise():
    rec = ta_sync.build_record(cfg={}, desk="xauusd", symbol="XAUUSD",
                               cycle_time=datetime(2026, 12, 4, 7, 15,
                                                   tzinfo=timezone.utc),
                               state=None, result=None)
    assert rec["indicators"] == {"sma10": None, "sma30": None, "rsi": None,
                                 "adx": None, "atr_pct": None,
                                 "h1_trend": None, "d1_trend": None,
                                 "d1_adx": None}
    assert rec["ta_signal"] is None and rec["fa"] is None
    assert rec["ai"] is None and rec["decision"] is None
    assert rec["gates"] == {"kill_switch": None, "session": None,
                            "market_closed": None, "margin": None,
                            "trade_allowed": None}
    assert rec["price"] is None and rec["pending_order_id"] is None


def test_build_record_d1_fields_forms():  # muc 103, v72
    when = datetime(2026, 12, 4, 7, 15, tzinfo=timezone.utc)
    # Dang dict {direction} (nhu h1_trend dict) -> lay direction.
    state = _state_buy()
    state["d1_trend"] = {"direction": "down"}
    rec = ta_sync.build_record(cfg={}, desk="xauusd", symbol="XAUUSD",
                               cycle_time=when, state=state,
                               result=_result_recommended())
    assert rec["indicators"]["d1_trend"] == "down"
    assert rec["indicators"]["d1_adx"] == 27.4
    # d1_adx khong phai so -> None, khong raise; d1_trend 'flat' giu
    # nguyen (consumer VM map 'flat' -> 0).
    state = _state_buy()
    state["d1_trend"] = "flat"
    state["d1_adx"] = "khong-phai-so"
    rec = ta_sync.build_record(cfg={}, desk="xauusd", symbol="XAUUSD",
                               cycle_time=when, state=state,
                               result=_result_recommended())
    assert rec["indicators"]["d1_trend"] == "flat"
    assert rec["indicators"]["d1_adx"] is None
    json.dumps(rec)


# --- session_open -----------------------------------------------------
@pytest.mark.parametrize("hour, expected", [
    (7, True), (8, True), (11, True), (17, True), (20, True),
    (0, False), (12, False), (16, False), (21, False), (23, False),
])
def test_session_open_in_out_of_hours(hour, expected):
    assert ta_sync.session_open(_cfg_with_session_gate(), "XAUUSD",
                                hour) is expected


def test_session_open_no_gate_is_always_open():  # muc 88, v52
    # Khong co rule hour_window nao -> khong co cua, luon mo.
    assert ta_sync.session_open({}, "XAUUSD", 8) is True
    assert ta_sync.session_open({}, "EURUSD", 0) is True
    # Gate chi scope XAUUSD -> symbol khac cung khong co cua.
    assert ta_sync.session_open(_cfg_with_session_gate(), "EURUSD",
                                8) is True


def test_session_open_no_hour_is_none():
    assert ta_sync.session_open(_cfg_with_session_gate(), "XAUUSD",
                                None) is None


def _cfg_with_morning_gate_tz():
    # Cong sang My (muc 94, v60): hour_window neo America/New_York.
    return {"strategy": {"soft_rules": [
        {"name": "xauusd-morning-gate", "scope": {"symbol": "XAUUSD"},
         "effect": "require",
         "condition": {"type": "hour_window", "hours": [8, 9, 10, 11],
                       "tz": "America/New_York"}}]}}


def _epoch(year, month, day, hour):
    return int(datetime(year, month, day, hour,
                        tzinfo=timezone.utc).timestamp())


def test_session_open_tz_gate_winter_est():
    cfg = _cfg_with_morning_gate_tz()
    # Thu hai 2026-12-07 (EST): 13:00 UTC = 08:00 ET -> mo;
    # 12:00 UTC = 07:00 ET -> dong; 17:00 UTC = 12:00 ET -> dong.
    assert ta_sync.session_open(
        cfg, "XAUUSD", 13, _epoch(2026, 12, 7, 13)) is True
    assert ta_sync.session_open(
        cfg, "XAUUSD", 12, _epoch(2026, 12, 7, 12)) is False
    assert ta_sync.session_open(
        cfg, "XAUUSD", 17, _epoch(2026, 12, 7, 17)) is False


def test_session_open_tz_gate_summer_edt():
    cfg = _cfg_with_morning_gate_tz()
    # Thu hai 2027-07-12 (EDT): 12:00 UTC = 08:00 ET -> mo;
    # 16:00 UTC = 12:00 ET -> dong.
    assert ta_sync.session_open(
        cfg, "XAUUSD", 12, _epoch(2027, 7, 12, 12)) is True
    assert ta_sync.session_open(
        cfg, "XAUUSD", 16, _epoch(2027, 7, 12, 16)) is False


def test_session_open_tz_gate_needs_bar_time():
    cfg = _cfg_with_morning_gate_tz()
    # Rule co tz ma khong co bar_time -> khong ket luan duoc (None),
    # ke ca hour_utc co san (hour_utc khong thay the duoc gio ET).
    assert ta_sync.session_open(cfg, "XAUUSD", 13) is None
    assert ta_sync.session_open(cfg, "XAUUSD", None, None) is None
    # hour_utc thieu nhung bar_time co -> tu suy ca 2 (13:00 UTC mua
    # dong = 08:00 ET -> mo).
    assert ta_sync.session_open(
        cfg, "XAUUSD", None, _epoch(2026, 12, 7, 13)) is True
    # Symbol khac khong co cua -> luon mo.
    assert ta_sync.session_open(
        cfg, "EURUSD", 12, _epoch(2026, 12, 7, 12)) is True


# --- is_decision_event ------------------------------------------------
@pytest.mark.parametrize("signal, decision, expected", [
    ("BUY", "HELD", True), ("SELL", "BLOCKED-MARGIN", True),
    ("BUY", "RECOMMENDED", True), ("HOLD", "RECOMMENDED", True),
    ("HOLD", "TRADED", True), ("HOLD", "BLOCKED-FA-CONFLICT", True),
    ("HOLD", "HELD", False), ("HOLD", "ERROR", False),
    (None, "HELD", False), (None, None, False),
])
def test_is_decision_event(signal, decision, expected):
    rec = {"ta_signal": signal, "decision": decision}
    assert ta_sync.is_decision_event(rec) is expected


# --- local mirror -----------------------------------------------------
def test_write_local_mirror_latest_always_dated_only_on_event(tmp_path):
    rec = _record_buy()
    written = ta_sync.write_local_mirror(rec, event=False,
                                         local_dir=tmp_path)
    # Rule 112: them mirror rieng tung symbol (XAUUSD-latest.json)
    assert len(written) == 2
    assert (tmp_path / "xauusd-latest.json").exists()
    assert (tmp_path / "XAUUSD-latest.json").exists()
    assert not list(tmp_path.glob("xauusd-2026*.json"))
    written = ta_sync.write_local_mirror(rec, event=True,
                                         local_dir=tmp_path)
    assert len(written) == 3
    assert (tmp_path / "xauusd-20261204-0715.json").exists()
    stored = json.loads((tmp_path / "xauusd-latest.json").read_text())
    assert stored["ta_signal"] == "BUY"


# --- sync_result ------------------------------------------------------
def test_sync_result_no_token_writes_local_only(monkeypatch, tmp_path):
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(ta_sync.dpapi_mod, "load_github_token",
                        lambda: None)
    calls = []

    def _push(token, path, message, raw):
        calls.append(path)
        return True, "ok"

    rec = _record_buy()
    out = ta_sync.sync_result({}, "xauusd",
                              {"ta_sync": rec, "status": "RECOMMENDED"},
                              push_fn=_push, local_dir=tmp_path)
    assert out["ok"] is False and out["note"] == "no github token"
    assert calls == []  # khong co token thi khong day gi ca
    assert (tmp_path / "xauusd-latest.json").exists()


def test_sync_result_quiet_cycle_pushes_latest_only(monkeypatch, tmp_path):
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)
    calls = []

    def _push(token, path, message, raw):
        calls.append(path)
        return True, "ok"

    rec = ta_sync.build_record(
        cfg=_cfg_with_session_gate(), desk="xauusd", symbol="XAUUSD",
        cycle_time=datetime(2026, 12, 4, 7, 15, tzinfo=timezone.utc),
        state={"ta_signal": "HOLD", "ta_reason": "khong co tin hieu",
               "gates": {}},
        result={"status": "HELD", "reason": "khong co tin hieu"})
    out = ta_sync.sync_result({}, "xauusd",
                              {"ta_sync": rec, "status": "HELD"},
                              token="fake-token", push_fn=_push,
                              local_dir=tmp_path)
    assert out["ok"] is True and out["pushed_latest"] is True
    assert out["pushed_event"] is False
    assert calls == ["ta/xauusd-latest.json"]  # chi latest, khong dated
    assert not list(tmp_path.glob("xauusd-2026*.json"))


def test_sync_result_event_pushes_dated_and_prunes(monkeypatch, tmp_path):
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)
    calls = []
    deleted = []

    def _push(token, path, message, raw):
        calls.append(path)
        return True, "ok"

    def _list(path):
        return [{"path": "ta/xauusd-latest.json"},
                {"path": "ta/xauusd-20261120-0715.json"},   # > 7 ngay
                {"path": "ta/xauusd-20261203-0715.json"},   # moi
                {"path": "ta/xauusd-20261204-0715.json"}]   # hom nay

    def _delete(path, message):
        deleted.append(path)
        return True, "deleted"

    rec = _record_buy()
    out = ta_sync.sync_result({}, "xauusd",
                              {"ta_sync": rec, "status": "RECOMMENDED"},
                              token="fake-token", push_fn=_push,
                              list_fn=_list, delete_fn=_delete,
                              now=datetime(2026, 12, 4, 7, 15,
                                           tzinfo=timezone.utc),
                              local_dir=tmp_path)
    assert out["ok"] is True and out["pushed_event"] is True
    assert calls == ["ta/xauusd-latest.json",
                     "ta/xauusd-20261204-0715.json"]
    assert deleted == ["ta/xauusd-20261120-0715.json"]  # chi xoa file cu
    assert "ta/xauusd-latest.json" not in deleted
    assert out["pruned"] == ["ta/xauusd-20261120-0715.json"]


def test_sync_result_push_failure_never_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)

    def _push_fail(token, path, message, raw):
        return False, "HTTP 401: Bad credentials"

    rec = _record_buy()
    out = ta_sync.sync_result({}, "xauusd",
                              {"ta_sync": rec, "status": "RECOMMENDED"},
                              token="fake-token", push_fn=_push_fail,
                              local_dir=tmp_path)
    assert out["ok"] is False and "401" in out["note"]

    def _push_raise(token, path, message, raw):
        raise ConnectionError("mang sut")

    out = ta_sync.sync_result({}, "xauusd",
                              {"ta_sync": rec, "status": "RECOMMENDED"},
                              token="fake-token", push_fn=_push_raise,
                              local_dir=tmp_path)
    assert out["ok"] is False and "ConnectionError" in out["note"]


def test_sync_result_missing_record_no_raise(tmp_path):
    out = ta_sync.sync_result({}, "xauusd", {"status": "HELD"},
                              local_dir=tmp_path)
    assert out["ok"] is False and out["note"] == "no ta_sync record"


# --- prune ------------------------------------------------------------
def test_prune_remote_ta_keeps_latest_and_recent():
    entries = [{"path": "ta/xauusd-latest.json"},
               {"path": "ta/xauusd-20261120-0715.json"},
               {"path": "ta/xauusd-20261203-0715.json"},
               {"path": "ta/xauusd-20261204-0715.json"},
               {"path": "ta/eurusd-20261101-0715.json"},
               {"path": "ta/xauusd-not-a-date.json"}]
    deleted = []
    out = ta_sync.prune_remote_ta(
        "tok", "xauusd", datetime(2026, 12, 4, 7, 15, tzinfo=timezone.utc),
        list_fn=lambda p: entries,
        delete_fn=lambda p, m: (deleted.append(p), (True, "deleted"))[1])
    assert out["pruned"] == ["ta/xauusd-20261120-0715.json"]
    assert deleted == ["ta/xauusd-20261120-0715.json"]


def test_prune_remote_ta_listing_failed_skips():
    out = ta_sync.prune_remote_ta(
        "tok", "xauusd", datetime(2026, 12, 4, 7, 15, tzinfo=timezone.utc),
        list_fn=lambda p: None, delete_fn=lambda p, m: (False, "x"))
    assert out == {"pruned": [], "skipped": "listing failed"}


# --- DPAPI token (muc 83) ---------------------------------------------
def test_token_save_load_forget_round_trip(windows):
    assert dpapi.save_github_token("ghp_test-token-123") is True
    path = dpapi.token_path()
    assert path is not None and path.exists()
    # File chi chua ciphertext — khong bao gio co plaintext token.
    assert b"ghp_test-token-123" not in path.read_bytes()
    assert path != dpapi.password_path()  # file RIENG, khong chung mat khau
    assert dpapi.load_github_token() == "ghp_test-token-123"
    assert dpapi.forget_github_token() is True
    assert dpapi.load_github_token() is None
    assert dpapi.forget_github_token() is False  # xoa lan 2: khong co


def test_token_save_empty_or_not_windows(windows):
    assert dpapi.save_github_token("") is False
    assert dpapi.save_github_token(None) is False


def test_load_token_env_precedence(monkeypatch):
    monkeypatch.setenv("DIAMONDX10_GITHUB_TOKEN", "ghp_from-env")
    monkeypatch.setattr(ta_sync.dpapi_mod, "load_github_token",
                        lambda: "ghp_from-dpapi")
    assert ta_sync.load_token() == "ghp_from-env"


def test_load_token_falls_back_to_dpapi(monkeypatch):
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(ta_sync.dpapi_mod, "load_github_token",
                        lambda: "ghp_from-dpapi")
    assert ta_sync.load_token() == "ghp_from-dpapi"


def test_load_token_none_when_nothing_saved(monkeypatch):
    monkeypatch.delenv("DIAMONDX10_GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(ta_sync.dpapi_mod, "load_github_token",
                        lambda: None)
    assert ta_sync.load_token() is None
