"""Test muc 95 (v61): quickstart cho CHON BROKER (Exness / FTMO,
mac dinh FTMO) + ho so dang nhap theo broker + ngoai le
allow_non_demo CO PHAM VI cho tai khoan that (Phu lenh
2026-12-07: doi sang FTMO — tai khoan duoc tai tro).

- Quet terminal: thay thu muc FTMO, gan nhan ftmo/FTMO; ca 2
  broker cung co mat; chi Exness; khong co gi.
- Chon o quickstart: >= 2 terminal thi hoi (FTMO dau tien, Enter
  = FTMO ke ca khi lan truoc luu Exness); 1 terminal thi khong
  hoi; MT5_TERMINAL_PATH ghi de thi khong hoi.
- Ho so: di tru login/server top-level cu -> ho so "exness";
  ghi config ghi ca 2 ho so + broker dang dung + ban sao
  top-level; mac dinh ship (ftmo allow_non_demo: true) duoc giu
  khi ghep.
- Mat khau DPAPI theo broker: file rieng tung broker; exness
  doc fallback file goc; forget xoa dung pham vi.
- Cong tai khoan: demo qua khong can co; that + khong co ->
  TU CHOI; that + co o ho so DANG DUNG -> qua + canh bao LOUD;
  co o ho so KHAC (khong dang dung) -> van tu choi.

Khong can MT5 that, khong network. DPAPI gia lap nhu
test_dpapi.py (ciphertext dao nguoc duoc).
"""
import ctypes
import importlib.util
import shutil
import sys
from ctypes import POINTER
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from diamondx10 import dpapi  # noqa: E402
from diamondx10.data import mt5_feed as mt5_feed_mod  # noqa: E402
from diamondx10.data.mt5_feed import (  # noqa: E402
    find_mt5_terminal, find_mt5_terminals, terminal_broker_info)
from diamondx10.execution import (  # noqa: E402
    NotDemoAccountError, account_gate, check_demo_only,
    profile_allows_non_demo)


def load_quickstart():
    spec = importlib.util.spec_from_file_location(
        "quickstart_rule95", REPO_ROOT / "quickstart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qs = load_quickstart()


def _make_terminal(base, folder):
    p = Path(base) / folder / "terminal64.exe"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")
    return p


@pytest.fixture
def win_roots(tmp_path, monkeypatch):
    monkeypatch.setattr(mt5_feed_mod, "_is_windows", lambda: True)
    monkeypatch.delenv("MT5_TERMINAL_PATH", raising=False)
    pf = tmp_path / "ProgramFiles"
    pf.mkdir(parents=True, exist_ok=True)
    (tmp_path / "Local").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ProgramFiles", str(pf))
    monkeypatch.setenv("ProgramFiles(x86)", str(pf))
    monkeypatch.setenv("ProgramW6432", str(pf))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return pf


# --- Quet terminal + nhan broker ---------------------------------------

def test_scan_finds_ftmo_terminal(win_roots):
    ftmo = _make_terminal(win_roots, "FTMO Global Markets MT5 Terminal")
    found = find_mt5_terminals()
    assert [item["path"] for item in found] == [ftmo]
    assert found[0]["broker_id"] == "ftmo"
    assert found[0]["display"] == "FTMO"
    # Ham don le cung thay FTMO (duong dan da biet moi).
    assert find_mt5_terminal() == ftmo


def test_scan_finds_both_brokers(win_roots):
    ftmo = _make_terminal(win_roots, "FTMO Global Markets MT5 Terminal")
    exness = _make_terminal(win_roots, "MetaTrader 5 EXNESS")
    found = find_mt5_terminals()
    by_id = {item["broker_id"]: item["path"] for item in found}
    assert by_id == {"ftmo": ftmo, "exness": exness}
    displays = {item["broker_id"]: item["display"] for item in found}
    assert displays == {"ftmo": "FTMO", "exness": "Exness"}


def test_scan_only_exness(win_roots):
    exness = _make_terminal(win_roots, "MetaTrader 5 EXNESS")
    found = find_mt5_terminals()
    assert len(found) == 1
    assert found[0]["broker_id"] == "exness"
    assert found[0]["path"] == exness


def test_scan_none_found(win_roots):
    assert find_mt5_terminals() == []


def test_terminal_broker_info_labels():
    assert terminal_broker_info(
        "C:/Program Files/FTMO Global Markets MT5 Terminal/terminal64.exe"
    ) == ("ftmo", "FTMO")
    assert terminal_broker_info(
        "C:/Program Files/MetaTrader 5 EXNESS/terminal64.exe"
    ) == ("exness", "Exness")
    broker_id, display = terminal_broker_info(
        "C:/Program Files/Acme MT5 Pro/terminal64.exe")
    assert broker_id == "acme_mt5_pro"
    assert display == "Acme MT5 Pro"


# --- Chon terminal o quickstart -----------------------------------------

def _fake_candidates(monkeypatch, candidates):
    monkeypatch.setattr(qs, "find_mt5_terminals",
                        lambda search_roots=None: list(candidates))
    monkeypatch.delenv("MT5_TERMINAL_PATH", raising=False)


def _cand(path, broker_id, display, saved=False):
    return {"path": Path(path), "broker_id": broker_id,
            "display": display, "saved": saved}


def test_choose_single_terminal_no_ask(monkeypatch):
    _fake_candidates(monkeypatch, [
        _cand("/pf/FTMO Global Markets MT5 Terminal/terminal64.exe",
              "ftmo", "FTMO")])

    def _boom(prompt, default=None):
        raise AssertionError("khong duoc hoi khi chi co 1 terminal")

    monkeypatch.setattr(qs, "_ask", _boom)
    path, broker_id = qs.choose_mt5_terminal({}, ask=True)
    assert broker_id == "ftmo"
    assert path.name == "terminal64.exe"


def test_choose_default_is_ftmo_even_when_exness_saved(monkeypatch):
    _fake_candidates(monkeypatch, [
        _cand("/pf/MetaTrader 5 EXNESS/terminal64.exe", "exness",
              "Exness", saved=True),
        _cand("/pf/FTMO Global Markets MT5 Terminal/terminal64.exe",
              "ftmo", "FTMO")])
    monkeypatch.setattr(qs, "_ask", lambda prompt, default=None: "")
    path, broker_id = qs.choose_mt5_terminal({}, ask=True)
    assert broker_id == "ftmo"


def test_choose_by_number_picks_listed_order(monkeypatch):
    _fake_candidates(monkeypatch, [
        _cand("/pf/MetaTrader 5 EXNESS/terminal64.exe", "exness",
              "Exness", saved=True),
        _cand("/pf/FTMO Global Markets MT5 Terminal/terminal64.exe",
              "ftmo", "FTMO")])
    # Danh sach hien thi: FTMO la so 1 (dau tien), Exness so 2.
    monkeypatch.setattr(qs, "_ask", lambda prompt, default=None: "2")
    path, broker_id = qs.choose_mt5_terminal({}, ask=True)
    assert broker_id == "exness"


def test_choose_no_ftmo_defaults_to_saved(monkeypatch):
    _fake_candidates(monkeypatch, [
        _cand("/pf/MetaTrader 5/terminal64.exe", "metatrader_5",
              "MetaTrader 5"),
        _cand("/pf/MetaTrader 5 EXNESS/terminal64.exe", "exness",
              "Exness")])
    monkeypatch.setattr(qs, "_ask", lambda prompt, default=None: "")
    cfg = {"mt5": {"terminal_path":
                   "/pf/MetaTrader 5 EXNESS/terminal64.exe"}}
    path, broker_id = qs.choose_mt5_terminal(cfg, ask=True)
    assert broker_id == "exness"


def test_choose_ask_false_takes_default_without_prompt(monkeypatch):
    _fake_candidates(monkeypatch, [
        _cand("/pf/MetaTrader 5 EXNESS/terminal64.exe", "exness",
              "Exness", saved=True),
        _cand("/pf/FTMO Global Markets MT5 Terminal/terminal64.exe",
              "ftmo", "FTMO")])

    def _boom(prompt, default=None):
        raise AssertionError("--check-only khong duoc hoi")

    monkeypatch.setattr(qs, "_ask", _boom)
    path, broker_id = qs.choose_mt5_terminal({}, ask=False)
    assert broker_id == "ftmo"


def test_choose_env_override_wins_without_scan(monkeypatch, tmp_path):
    custom = _make_terminal(tmp_path, "FTMO Global Markets MT5 Terminal")
    monkeypatch.setenv("MT5_TERMINAL_PATH", str(custom))

    def _boom(search_roots=None):
        raise AssertionError("co env ghi de thi khong quet")

    monkeypatch.setattr(qs, "find_mt5_terminals", _boom)
    path, broker_id = qs.choose_mt5_terminal({}, ask=True)
    assert path == custom
    assert broker_id == "ftmo"


def test_choose_none_found(monkeypatch):
    _fake_candidates(monkeypatch, [])
    assert qs.choose_mt5_terminal({}, ask=True) == (None, None)


# --- Ho so dang nhap theo broker -----------------------------------------

def test_migrate_legacy_top_level_becomes_exness_profile():
    cfg = {"mt5": {"login": 123456, "server": "Exness-MT5Trial6"}}
    profiles = qs.migrate_mt5_profiles(cfg)
    assert profiles == {"exness": {"login": 123456,
                                   "server": "Exness-MT5Trial6"}}


def test_migrate_existing_profiles_kept():
    cfg = {"mt5": {"login": 1, "server": "X",
                   "profiles": {"ftmo": {"login": 777,
                                         "server": "FTMO-Server",
                                         "allow_non_demo": True}}}}
    profiles = qs.migrate_mt5_profiles(cfg)
    assert profiles["ftmo"] == {"login": 777, "server": "FTMO-Server",
                                "allow_non_demo": True}
    assert "exness" not in profiles


def test_migrate_empty_config_gives_no_profiles():
    assert qs.migrate_mt5_profiles({}) == {}
    assert qs.migrate_mt5_profiles({"mt5": {"login": 0,
                                            "server": ""}}) == {}


def test_merge_defaults_keeps_shipped_ftmo_flag():
    stored = {"ftmo": {"login": 777, "server": "FTMO-Server"}}
    shipped = {"exness": {"login": 0, "server": "",
                          "allow_non_demo": False},
               "ftmo": {"login": 0, "server": "",
                        "allow_non_demo": True}}
    merged = qs.merge_profile_defaults(stored, shipped)
    assert merged["ftmo"] == {"login": 777, "server": "FTMO-Server",
                              "allow_non_demo": True}
    assert merged["exness"]["allow_non_demo"] is False


def test_merge_stored_flag_overrides_shipped():
    stored = {"ftmo": {"login": 1, "server": "S",
                       "allow_non_demo": False}}
    shipped = {"ftmo": {"login": 0, "server": "",
                        "allow_non_demo": True}}
    merged = qs.merge_profile_defaults(stored, shipped)
    assert merged["ftmo"]["allow_non_demo"] is False


def test_write_config_writes_profiles_and_mirror(tmp_path, monkeypatch):
    shutil.copy(REPO_ROOT / "config.example.yaml",
                tmp_path / "config.example.yaml")
    monkeypatch.setattr(qs, "ROOT", tmp_path)
    profiles = {
        "exness": {"login": 111, "server": "Exness-MT5Trial6"},
        "ftmo": {"login": 222, "server": "FTMO-Server"},
    }
    qs._write_config("FTMO-Server", 222, profiles=profiles,
                     broker_id="ftmo")
    cfg = yaml.safe_load(
        (tmp_path / "config.yaml").read_text(encoding="utf-8"))
    mt5 = cfg["mt5"]
    # Ban sao top-level = ho so dang dung (ftmo).
    assert mt5["login"] == 222
    assert mt5["server"] == "FTMO-Server"
    assert mt5["broker"] == "ftmo"
    # Ca 2 ho so deu con; ftmo giu co ship allow_non_demo: true.
    assert mt5["profiles"]["exness"] == {
        "login": 111, "server": "Exness-MT5Trial6",
        "allow_non_demo": False}
    assert mt5["profiles"]["ftmo"] == {
        "login": 222, "server": "FTMO-Server",
        "allow_non_demo": True}
    # Doi broker: ghi lai voi broker exness — ho so ftmo khong mat.
    qs._write_config("Exness-MT5Trial6", 111, profiles=profiles,
                     broker_id="exness")
    cfg = yaml.safe_load(
        (tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["mt5"]["broker"] == "exness"
    assert cfg["mt5"]["login"] == 111
    assert cfg["mt5"]["profiles"]["ftmo"]["login"] == 222


def test_write_config_without_profiles_keeps_shipped_block(
        tmp_path, monkeypatch):
    shutil.copy(REPO_ROOT / "config.example.yaml",
                tmp_path / "config.example.yaml")
    monkeypatch.setattr(qs, "ROOT", tmp_path)
    qs._write_config("Exness-MT5Trial6", 123456789)
    cfg = yaml.safe_load(
        (tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["mt5"]["profiles"]["ftmo"]["allow_non_demo"] is True
    assert cfg["mt5"]["profiles"]["ftmo"]["login"] == 0


def test_shipped_example_profile_flags():
    cfg = yaml.safe_load(
        (REPO_ROOT / "config.example.yaml").read_text(encoding="utf-8"))
    mt5 = cfg["mt5"]
    assert mt5["demo_only"] is True
    assert mt5["profiles"]["ftmo"]["allow_non_demo"] is True
    assert mt5["profiles"]["exness"]["allow_non_demo"] is False


# --- Mat khau DPAPI theo broker ------------------------------------------

class _FakeCrypt32:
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
def windows_dpapi(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    fake = _FakeCrypt32()
    monkeypatch.setattr(dpapi, "_crypt32", lambda: fake)
    monkeypatch.setattr(dpapi, "_kernel32", lambda: _FakeKernel32())
    return tmp_path


def test_password_files_are_per_broker(windows_dpapi):
    assert dpapi.password_path().name == "mt5_password.bin"
    assert dpapi.password_path("ftmo").name == "mt5_password_ftmo.bin"
    assert dpapi.save_password("pass-ftmo", "ftmo") is True
    assert dpapi.save_password("pass-exness", "exness") is True
    assert dpapi.load_password("ftmo") == "pass-ftmo"
    assert dpapi.load_password("exness") == "pass-exness"
    # File rieng cua ftmo khong chua mat khau exness va nguoc lai.
    assert dpapi.load_password() is None


def test_password_exness_falls_back_to_legacy_file(windows_dpapi):
    # Mat khau luu tu truoc muc 95 (file goc) — exness doc duoc,
    # ftmo thi khong.
    assert dpapi.save_password("legacy-pass") is True
    assert dpapi.load_password("exness") == "legacy-pass"
    assert dpapi.load_password("ftmo") is None


def test_forget_password_scoped_per_broker(windows_dpapi):
    dpapi.save_password("legacy-pass")
    dpapi.save_password("pass-ftmo", "ftmo")
    dpapi.save_password("pass-exness", "exness")
    assert dpapi.forget_password("ftmo") is True
    assert dpapi.load_password("ftmo") is None
    assert dpapi.load_password("exness") == "pass-exness"
    # Forget exness xoa ca file rieng lan file goc fallback.
    assert dpapi.forget_password("exness") is True
    assert dpapi.load_password("exness") is None
    assert dpapi.load_password() is None


def test_ask_login_info_uses_broker_password(monkeypatch):
    """Mat khau da luu cua ftmo duoc dung lai; broker khac thi hoi
    rieng — khong lan mat khau giua 2 broker (muc 95)."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    store = {"ftmo": "ftmo-pass"}
    monkeypatch.setattr(
        qs, "_dpapi_load_password",
        lambda broker_id=None: store.get(broker_id))
    saved = {}
    monkeypatch.setattr(
        qs, "_dpapi_save_password",
        lambda pw, broker_id=None: saved.__setitem__(broker_id, pw)
        or True)
    asks = []
    monkeypatch.setattr(
        qs, "_ask_password",
        lambda prompt, lang="en": asks.append(prompt) or "new-pass")
    # ftmo: co mat khau luu -> khong hoi.
    _s, _l, pw = qs._ask_mt5_login_info(
        "777", "FTMO-Server", broker_id="ftmo")
    assert pw == "ftmo-pass"
    assert asks == []
    # exness: chua co -> hoi 1 lan, luu vao file exness.
    _s, _l, pw = qs._ask_mt5_login_info(
        "111", "Exness-MT5Trial6", broker_id="exness")
    assert pw == "new-pass"
    assert len(asks) == 1
    assert saved == {"exness": "new-pass"}


# --- Cong tai khoan: demo / allow_non_demo --------------------------------

def _account(trade_mode, server="FTMO-Server"):
    return SimpleNamespace(trade_mode=trade_mode, server=server,
                           login=777, demo=False, balance=1000.0)


_CFG_FLAG = {"mt5": {"demo_only": True, "broker": "ftmo",
                     "profiles": {
                         "ftmo": {"login": 777, "server": "FTMO-Server",
                                  "allow_non_demo": True},
                         "exness": {"login": 111,
                                    "server": "Exness-MT5Trial6",
                                    "allow_non_demo": False}}}}
_CFG_NOFLAG = {"mt5": {"demo_only": True, "broker": "ftmo",
                       "profiles": {
                           "ftmo": {"login": 777,
                                    "server": "FTMO-Server"},
                           "exness": {"login": 111,
                                      "server": "Exness-MT5Trial6",
                                      "allow_non_demo": True}}}}


def test_gate_demo_account_passes_without_flag():
    demo = _account(0, server="Exness-MT5Trial6")
    assert account_gate(_CFG_NOFLAG, None, demo,
                        "Exness-MT5Trial6") == (True, False)
    check_demo_only(_CFG_NOFLAG, None, demo, "Exness-MT5Trial6")


def test_gate_real_account_refused_without_flag():
    real = _account(1)
    assert account_gate(_CFG_NOFLAG, None, real,
                        "FTMO-Server") == (False, False)
    with pytest.raises(NotDemoAccountError):
        check_demo_only(_CFG_NOFLAG, None, real, "FTMO-Server")


def test_gate_flag_on_inactive_profile_does_not_pass():
    # Co nam o ho so exness, nhung broker dang dung la ftmo
    # (ho so ftmo khong co co) -> van tu choi.
    real = _account(1)
    assert profile_allows_non_demo(_CFG_NOFLAG) is False
    assert account_gate(_CFG_NOFLAG, None, real,
                        "FTMO-Server") == (False, False)


def test_gate_real_account_with_flag_passes_and_warns(monkeypatch,
                                                      capsys):
    logged = []
    monkeypatch.setattr(
        "diamondx10.execution.log_decision",
        lambda *a, **k: logged.append((a, k)))
    real = _account(1)
    assert account_gate(_CFG_FLAG, None, real,
                        "FTMO-Server") == (True, True)
    check_demo_only(_CFG_FLAG, None, real, "FTMO-Server")
    out = capsys.readouterr().out
    assert "WARNING: non-demo (funded/real) account accepted via" in out
    assert "allow_non_demo" in out and "ftmo" in out
    # Canh bao duoc ghi vao decisions log (action NON-DEMO-ACCEPTED).
    assert logged and logged[0][0][1] == "NON-DEMO-ACCEPTED"


def test_gate_no_broker_in_config_means_no_flag():
    cfg = {"mt5": {"demo_only": True,
                   "profiles": {"ftmo": {"allow_non_demo": True}}}}
    assert profile_allows_non_demo(cfg) is False
    assert account_gate(cfg, None, _account(1),
                        "FTMO-Server") == (False, False)
