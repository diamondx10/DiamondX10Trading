"""Luu mat khau demo MT5 bang DPAPI (Windows-only) — muc 81.

Mat khau duoc ma hoa bang CryptProtectData (user scope — chi user
Windows hien tai moi giai ma duoc) roi ghi dang ciphertext vao file
``%APPDATA%\\DiamondX10Trading\\mt5_password.bin``, NGOAI repo.
Tu muc 95 (v61): moi broker 1 file rieng
``mt5_password_<broker_id>.bin``; file goc khong hau to la mat
khau Exness tu truoc muc 95 (doc fallback cho broker "exness").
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


def _broker_slug(broker_id):
    """Chuan hoa broker_id thanh hau to ten file an toan:
    chu thuong, chi giu [a-z0-9_-]; rong -> "" (dung file goc)."""
    if not broker_id:
        return ""
    slug = "".join(
        ch if (ch.isalnum() and ch.isascii()) or ch in "_-" else "_"
        for ch in str(broker_id).strip().lower())
    return slug.strip("_")


def password_path(broker_id=None):
    """Duong dan file ciphertext; None khi khong phai Windows.

    broker_id=None -> file goc mt5_password.bin (hanh vi muc 81).
    Co broker_id (muc 95) -> mt5_password_<broker_id>.bin, moi
    broker 1 file rieng de doi broker khong de mat khau cua nhau.
    """
    if sys.platform != "win32":
        return None
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    slug = _broker_slug(broker_id)
    name = f"mt5_password_{slug}.bin" if slug else "mt5_password.bin"
    return Path(appdata) / "DiamondX10Trading" / name


def save_password(password, broker_id=None):
    """Ma hoa + ghi mat khau vao file (theo broker neu co). Tra True
    neu luu duoc, False neu khong (khong phai Windows / mat khau
    rong / loi DPAPI / loi ghi file). Khong bao gio raise."""
    if sys.platform != "win32" or not password:
        return False
    path = password_path(broker_id)
    blob = _protect(password.encode("utf-8"))
    if blob is None:
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        return True
    except OSError:
        return False


def _load_password_file(path):
    """Doc + giai ma 1 file ciphertext cu the; None neu thieu/hong."""
    if path is None:
        return None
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


def load_password(broker_id=None):
    """Doc + giai ma mat khau da luu. Tra str hoac None neu chua
    co file / file hong / giai ma loi / khong phai Windows.
    Khong bao gio raise.

    broker_id (muc 95): doc file rieng cua broker truoc; rieng
    broker "exness" ma chua co file rieng thi ROI VE file goc
    mt5_password.bin (mat khau Exness da luu tu truoc muc 95 —
    doc fallback, KHONG di chuyen/xoa file goc). broker_id=None
    thi chi doc file goc nhu cu.
    """
    if sys.platform != "win32":
        return None
    password = _load_password_file(password_path(broker_id))
    if password is not None:
        return password
    if _broker_slug(broker_id) == "exness":
        return _load_password_file(password_path())
    return None


def forget_password(broker_id=None):
    """Xoa file mat khau da luu. Tra True neu da xoa duoc it nhat
    1 file, False neu von khong co file / khong phai Windows / xoa
    loi. broker_id (muc 95): xoa file rieng cua broker do; rieng
    "exness" thi xoa CA file goc mt5_password.bin (fallback cua
    no). broker_id=None: chi file goc nhu cu."""
    if sys.platform != "win32":
        return False
    paths = [password_path(broker_id)]
    if _broker_slug(broker_id) == "exness":
        legacy = password_path()
        if legacy not in paths:
            paths.append(legacy)
    removed = False
    for path in paths:
        if path is None:
            continue
        try:
            path.unlink()
            removed = True
        except FileNotFoundError:
            continue
        except OSError:
            continue
    return removed


# --- Token GitHub cho TA sync (muc 83) ---------------------------------
# Cung co che nhu mat khau MT5 (muc 81): DPAPI user scope, file
# ciphertext RIENG (%APPDATA%\DiamondX10Trading\github_token.bin),
# khong bao gio plaintext trong file/log/repo/setx. Token nay la
# fine-grained PAT (Contents Read+write, chi repo DiamondX10Trading)
# — dung chung token voi verdict push neu Phu da luu, khong thi tao
# token thu hai giong het. Tren Linux/macOS: khong luu (giong mat
# khau) — live doc tu bien moi truong DIAMONDX10_GITHUB_TOKEN neu co.


def token_path():
    """Duong dan file ciphertext cua token; None khi khong phai Windows."""
    if sys.platform != "win32":
        return None
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(appdata) / "DiamondX10Trading" / "github_token.bin"


def save_github_token(token):
    """Ma hoa + ghi token vao file. Tra True neu luu duoc, False neu
    khong (khong phai Windows / token rong / loi DPAPI / loi ghi file).
    Khong bao gio raise."""
    if sys.platform != "win32" or not token:
        return False
    path = token_path()
    blob = _protect(token.encode("utf-8"))
    if blob is None:
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        return True
    except OSError:
        return False


def load_github_token():
    """Doc + giai ma token da luu. Tra str hoac None neu chua co file /
    file hong / giai ma loi / khong phai Windows. Khong bao gio raise."""
    if sys.platform != "win32":
        return None
    path = token_path()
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


def forget_github_token():
    """Xoa file token da luu. Tra True neu da xoa duoc 1 file, False
    neu von khong co file / khong phai Windows / xoa loi."""
    if sys.platform != "win32":
        return False
    path = token_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def cmd_forget_password(cfg, broker_id=None):
    """CLI `forget-password`: xoa mat khau MT5 da luu bang DPAPI.
    Tra 0 (xoa duoc hoac von khong co — deu la trang thai sach).

    broker_id (muc 95): xoa mat khau cua broker do; khong truyen
    thi lay broker DANG DUNG tu cfg mt5.broker; config khong co
    broker (ban truoc muc 95) thi xoa file goc nhu cu. Broker
    "exness" xoa ca file goc fallback (xem forget_password).
    """
    broker = broker_id
    if broker is None:
        mt5_cfg = (cfg or {}).get("mt5") or {}
        if isinstance(mt5_cfg, dict):
            broker = str(mt5_cfg.get("broker") or "").strip() or None
    if forget_password(broker):
        tprint("term.cli.password_forgotten", cfg)
    else:
        tprint("term.cli.password_forget_none", cfg)
    return 0


def cmd_forget_github_token(cfg):
    """CLI `forget-github-token`: xoa token GitHub da luu bang DPAPI.
    Tra 0 (xoa duoc hoac von khong co — deu la trang thai sach)."""
    if forget_github_token():
        tprint("term.cli.github_token_forgotten", cfg)
    else:
        tprint("term.cli.github_token_forget_none", cfg)
    return 0
