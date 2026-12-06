"""Tests cho DPAPI luu mat khau MT5 (muc 81) — mock ctypes.windll.

Chay tren Linux: DPAPI that duoc gia lap bang 1 phep bien doi
dao nguoc duoc (b"DPAPI:" + plaintext[::-1]); hanh vi that tren
Windows khong test duoc o day — chi test logic file IO + marshalling
ctypes (byref DATA_BLOB) + duong di loi.
"""
import ctypes
from ctypes import POINTER

import pytest

from diamondx10 import dpapi


class _FakeCrypt32:
    """Fake DPAPI: ciphertext = b"DPAPI:" + plaintext[::-1]."""

    def __init__(self):
        self._kept = []  # giu buffer output song den khi doc xong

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
            return 0  # blob hong -> that bai nhu DPAPI that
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
    import sys
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    fake = _FakeCrypt32()
    monkeypatch.setattr(dpapi, "_crypt32", lambda: fake)
    monkeypatch.setattr(dpapi, "_kernel32", lambda: _FakeKernel32())
    return tmp_path


def test_protect_unprotect_round_trip_via_fake_windll(windows):
    blob = dpapi._protect(b"demo-password-123")
    assert blob is not None
    assert blob != b"demo-password-123"
    assert dpapi._unprotect(blob) == b"demo-password-123"


def test_save_load_round_trip(windows):
    assert dpapi.save_password("demo-password-123") is True
    path = dpapi.password_path()
    assert path is not None and path.exists()
    # File chi chua ciphertext — khong bao gio co plaintext.
    assert b"demo-password-123" not in path.read_bytes()
    assert dpapi.load_password() == "demo-password-123"


def test_save_empty_password_refuses(windows):
    assert dpapi.save_password("") is False
    assert dpapi.password_path().exists() is False


def test_load_missing_file_returns_none(windows):
    assert dpapi.load_password() is None


def test_load_corrupt_blob_returns_none(windows):
    path = dpapi.password_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"not-a-dpapi-blob")
    assert dpapi.load_password() is None


def test_forget_deletes_file(windows):
    assert dpapi.save_password("demo-password-123") is True
    assert dpapi.forget_password() is True
    assert dpapi.password_path().exists() is False
    assert dpapi.load_password() is None
    # Quen lan 2: von khong co file -> False.
    assert dpapi.forget_password() is False


def test_non_windows_does_nothing():
    # Chay that tren Linux: moi ham tra None/False, khong cham file.
    assert dpapi.password_path() is None
    assert dpapi._protect(b"x") is None
    assert dpapi._unprotect(b"x") is None
    assert dpapi.save_password("x") is False
    assert dpapi.load_password() is None
    assert dpapi.forget_password() is False


def test_cmd_forget_password_reports(monkeypatch, capsys):
    monkeypatch.setattr(dpapi, "forget_password",
                        lambda broker_id=None: True)
    assert dpapi.cmd_forget_password({"language": "en"}) == 0
    assert "Deleted the saved" in capsys.readouterr().out
    monkeypatch.setattr(dpapi, "forget_password",
                        lambda broker_id=None: False)
    assert dpapi.cmd_forget_password({"language": "en"}) == 0
    assert "No saved" in capsys.readouterr().out
