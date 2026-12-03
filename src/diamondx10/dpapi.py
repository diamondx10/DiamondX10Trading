"""Luu mat khau demo MT5 bang DPAPI (Windows-only) — muc 81.

Mat khau duoc ma hoa bang CryptProtectData (user scope — chi user
Windows hien tai moi giai ma duoc) roi ghi dang ciphertext vao file
``%APPDATA%\\DiamondX10Trading\\mt5_password.bin``, NGOAI repo.
File chi chua ciphertext — khong bao gio co plaintext trong file,
log hay repo. Khong dung setx cho mat khau (plaintext trong
registry — repo cu da tung lo mat khau MT5 that mot lan).

Tren Linux/macOS: moi ham tra None/False (khong lam gi) — quickstart
giu hanh vi getpass cu (hoi moi lan chay, khong luu).

Chi dung stdlib ctypes; khong co phu thuoc moi.
"""
import ctypes
import os
import sys
from ctypes import (
    byref, c_ubyte, c_ulong, POINTER, Structure, string_at)
from pathlib import Path

from .i18n import tprint

# CryptProtectData flag: khong hien UI (chay khong nguoi dung).
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _DataBlob(Structure):
    _fields_ = [("cbData", c_ulong), ("pbData", POINTER(c_ubyte))]


def _crypt32():
    """ctypes.windll.crypt32 (Windows) hoac None. Lazy de import
    tren Linux khong loi — `ctypes.windll` chi co tren Windows."""
    if sys.platform != "win32":
        return None
    try:
        return ctypes.windll.crypt32
    except Exception:  # noqa: BLE001 — moi loi deu ve None
        return None


def _kernel32():
    if sys.platform != "win32":
        return None
    try:
        return ctypes.windll.kernel32
    except Exception:  # noqa: BLE001 — moi loi deu ve None
        return None


def _protect(data):
    """Ma hoa bytes bang DPAPI (user scope). Tra bytes ciphertext
    hoac None neu loi / khong phai Windows."""
    crypt32 = _crypt32()
    kernel32 = _kernel32()
    if crypt32 is None or kernel32 is None:
        return None
    try:
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DataBlob(len(data), ctypes.cast(buf, POINTER(c_ubyte)))
        blob_out = _DataBlob()
        ok = crypt32.CryptProtectData(
            byref(blob_in), None, None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, byref(blob_out))
        if not ok or not blob_out.cbData:
            return None
        try:
            return string_at(blob_out.pbData, blob_out.cbData)
        finally:
            kernel32.LocalFree(blob_out.pbData)
    except Exception:  # noqa: BLE001 — DPAPI loi thi ve None
        return None


def _unprotect(blob):
    """Giai ma bytes bang DPAPI. Tra bytes plaintext hoac None neu
    loi / khong phai Windows / blob hong."""
    crypt32 = _crypt32()
    kernel32 = _kernel32()
    if crypt32 is None or kernel32 is None:
        return None
    try:
        buf = ctypes.create_string_buffer(blob, len(blob))
        blob_in = _DataBlob(len(blob), ctypes.cast(buf, POINTER(c_ubyte)))
        blob_out = _DataBlob()
        ok = crypt32.CryptUnprotectData(
            byref(blob_in), None, None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, byref(blob_out))
        if not ok or not blob_out.cbData:
            return None
        try:
            return string_at(blob_out.pbData, blob_out.cbData)
        finally:
            kernel32.LocalFree(blob_out.pbData)
    except Exception:  # noqa: BLE001 — blob hong thi ve None
        return None


def password_path():
    """Duong dan file ciphertext; None khi khong phai Windows."""
    if sys.platform != "win32":
        return None
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(appdata) / "DiamondX10Trading" / "mt5_password.bin"


def save_password(password):
    """Ma hoa + ghi mat khau vao file. Tra True neu luu duoc,
    False neu khong (khong phai Windows / mat khau rong / loi
    DPAPI / loi ghi file). Khong bao gio raise."""
    if sys.platform != "win32" or not password:
        return False
    path = password_path()
    blob = _protect(password.encode("utf-8"))
    if blob is None:
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        return True
    except OSError:
        return False


def load_password():
    """Doc + giai ma mat khau da luu. Tra str hoac None neu chua
    co file / file hong / giai ma loi / khong phai Windows.
    Khong bao gio raise."""
    if sys.platform != "win32":
        return None
    path = password_path()
    try:
        blob = path.read_bytes()
    except OSError:
        return None
    if not blob:
        return None
    raw = _unprotect(blob)
    if raw is None:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def forget_password():
    """Xoa file mat khau da luu. Tra True neu da xoa duoc 1 file,
    False neu von khong co file / khong phai Windows / xoa loi."""
    if sys.platform != "win32":
        return False
    path = password_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def cmd_forget_password(cfg):
    """CLI `forget-password`: xoa mat khau MT5 da luu bang DPAPI.
    Tra 0 (xoa duoc hoac von khong co — deu la trang thai sach)."""
    if forget_password():
        tprint("term.cli.password_forgotten", cfg)
    else:
        tprint("term.cli.password_forget_none", cfg)
    return 0
