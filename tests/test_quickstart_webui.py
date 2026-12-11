"""Test quickstart.py — QUICKSTART-AS-THE-ONLY-ENTRY-POINT (web UI).

Chi test cac seam mandated cho quickstart-as-the-only-entry-point:
- _ask_mt5_login_info / _ask_telegram_info (chi hoi phan con thieu)
- _is_port_in_use / _wait_for_port (socket that tren localhost)
- _start_webui (khoi dong web UI, mo trinh duyet, Ctrl+C dung sach)
- co --no-webui trong main()

QUY TAC: test viet theo dung ten/chu ky mandated. Neu code worker chua
build seam do, test xfail voi ly do ro rang (KHONG viet lai test theo
API khac). Tat ca fake: khong server that, khong trinh duyet that,
khong mang ngoai, khong MT5. 2 test socket dung loopback 127.0.0.1 only.
"""

import importlib.util
import inspect
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_quickstart():
    spec = importlib.util.spec_from_file_location(
        "quickstart_webui_under_test", REPO_ROOT / "quickstart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qs = load_quickstart()

_MISSING_SEAM = ("seam chua co trong quickstart.py (code worker chua build) "
                 "— test viet theo ten/chu ky mandated, xfail cho den khi "
                 "seam xuat hien")
_MISSING_FLAG = ("co --no-webui chua co trong argparse cua quickstart.py "
                 "(code worker chua build) — test viet theo flag mandated, "
                 "xfail cho den khi flag xuat hien")

DISTINCT_PASSWORD = "PW-NEVER-DISK-7f3a9c2e"
DISTINCT_TOKEN = "TG-TOKEN-never-disk-9b41d7"
WEBUI_URL = "http://127.0.0.1:8000"


def _require_seam(name):
    """Xfail ro rang neu seam mandated chua ton tai (khong doan API khac)."""
    if not hasattr(qs, name):
        pytest.xfail(f"{_MISSING_SEAM}: qs.{name}")


def _require_no_webui_flag(capsys):
    """Xfail neu --no-webui chua co trong --help (doc output truoc)."""
    try:
        qs.main(["--help"])
    except SystemExit:
        pass
    out = capsys.readouterr().out
    if "--no-webui" not in out:
        pytest.xfail(_MISSING_FLAG)
    return out


# --- fake prompt ---------------------------------------------------------
class _AskRecorder:
    """Gia cho qs._ask: tra server/login theo noi dung prompt, ghi lai."""

    def __init__(self, server="Exness-MT5Trial6", login="987654321",
                 chat_id="1234567890"):
        self.calls = []
        self.server = server
        self.login = login
        self.chat_id = chat_id

    def __call__(self, prompt, default=None):
        self.calls.append(prompt)
        low = prompt.lower()
        if "server" in low:
            return self.server
        if "login" in low:
            return self.login
        if "chat" in low:
            return self.chat_id
        return default or ""

    def asked_about(self, keyword):
        return [c for c in self.calls if keyword.lower() in c.lower()]


class _SecretRecorder:
    """Gia cho qs._ask_password / qs._ask_secret: ghi so lan goi."""

    def __init__(self, value):
        self.calls = []
        self.value = value

    def __call__(self, *args, **kwargs):
        self.calls.append(args[0] if args else "")
        return self.value


def _install_prompt_fakes(monkeypatch, password=DISTINCT_PASSWORD,
                          token=DISTINCT_TOKEN):
    ask = _AskRecorder()
    ask_pw = _SecretRecorder(password)
    ask_secret = _SecretRecorder(token)
    monkeypatch.setattr(qs, "_ask", ask)
    monkeypatch.setattr(qs, "_ask_password", ask_pw)
    monkeypatch.setattr(qs, "_ask_secret", ask_secret)
    return ask, ask_pw, ask_secret


# --- _ask_mt5_login_info -------------------------------------------------
def test_ask_mt5_login_info_all_missing_prompts_all(monkeypatch):
    """Thieu ca 3: hoi server + login (qua _ask) va password (_ask_password)."""
    _require_seam("_ask_mt5_login_info")
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    ask, ask_pw, _ = _install_prompt_fakes(monkeypatch)
    server, login, password = qs._ask_mt5_login_info("", "", env={})
    assert server == "Exness-MT5Trial6"
    assert login == 987654321
    assert password == DISTINCT_PASSWORD
    assert len(ask.calls) == 2
    assert ask.asked_about("server")
    assert ask.asked_about("login")
    assert len(ask_pw.calls) == 1


def test_ask_mt5_login_info_server_present_no_server_prompt(monkeypatch):
    """Server da co trong config -> khong hoi server, chi hoi login + password."""
    _require_seam("_ask_mt5_login_info")
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    ask, ask_pw, _ = _install_prompt_fakes(monkeypatch)
    server, login, password = qs._ask_mt5_login_info(
        "", "Exness-MT5Trial6", env={})
    assert server == "Exness-MT5Trial6"
    assert login == 987654321
    assert password == DISTINCT_PASSWORD
    assert not ask.asked_about("server")
    assert ask.asked_about("login")
    assert len(ask_pw.calls) == 1


def test_ask_mt5_login_info_login_present_no_login_prompt(monkeypatch):
    """Login da co trong config -> khong hoi login, chi hoi server + password."""
    _require_seam("_ask_mt5_login_info")
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    ask, ask_pw, _ = _install_prompt_fakes(monkeypatch)
    server, login, password = qs._ask_mt5_login_info(
        "987654321", "", env={})
    assert server == "Exness-MT5Trial6"
    assert login == 987654321
    assert password == DISTINCT_PASSWORD
    assert ask.asked_about("server")
    assert not ask.asked_about("login")
    assert len(ask_pw.calls) == 1


def test_ask_mt5_login_info_password_from_env_no_password_prompt(monkeypatch):
    """Password co trong env -> khong goi _ask_password, lay tu env."""
    _require_seam("_ask_mt5_login_info")
    ask, ask_pw, _ = _install_prompt_fakes(monkeypatch)
    server, login, password = qs._ask_mt5_login_info(
        "", "", env={"MT5_PASSWORD": "PW-FROM-ENV-123"})
    assert server == "Exness-MT5Trial6"
    assert login == 987654321
    assert password == "PW-FROM-ENV-123"
    assert ask_pw.calls == []


def test_ask_mt5_login_info_password_from_os_environ_default_env(monkeypatch):
    """env=None: password lay tu os.environ (MT5_PASSWORD), khong prompt."""
    _require_seam("_ask_mt5_login_info")
    monkeypatch.setenv("MT5_PASSWORD", "PW-FROM-OS-ENV-456")
    ask, ask_pw, _ = _install_prompt_fakes(monkeypatch)
    server, login, password = qs._ask_mt5_login_info("", "", env=None)
    assert password == "PW-FROM-OS-ENV-456"
    assert ask_pw.calls == []


def test_ask_mt5_login_info_nothing_missing_no_prompts(monkeypatch):
    """Server + login trong config, password trong env -> ZERO prompt."""
    _require_seam("_ask_mt5_login_info")
    ask, ask_pw, ask_secret = _install_prompt_fakes(monkeypatch)
    server, login, password = qs._ask_mt5_login_info(
        "987654321", "Exness-MT5Trial6",
        env={"MT5_PASSWORD": "PW-FROM-ENV-123"})
    assert (server, login, password) == (
        "Exness-MT5Trial6", 987654321, "PW-FROM-ENV-123")
    assert ask.calls == []
    assert ask_pw.calls == []
    assert ask_secret.calls == []


# --- _ask_telegram_info ---------------------------------------------------
def test_ask_telegram_info_all_missing_prompts_both(monkeypatch):
    """Thieu ca 2: hoi token (qua _ask_secret) va chat_id (qua _ask)."""
    _require_seam("_ask_telegram_info")
    monkeypatch.delenv("DIAMONDX10_TELEGRAM_TOKEN", raising=False)
    ask, _, ask_secret = _install_prompt_fakes(monkeypatch)
    token, chat_id = qs._ask_telegram_info("", env={})
    assert token == DISTINCT_TOKEN
    assert chat_id == "1234567890"
    assert len(ask_secret.calls) == 1
    assert ask.asked_about("chat")
    assert len(ask.calls) == 1


def test_ask_telegram_info_token_from_env_no_secret_prompt(monkeypatch):
    """Token co trong env -> khong goi _ask_secret, lay tu env."""
    _require_seam("_ask_telegram_info")
    ask, _, ask_secret = _install_prompt_fakes(monkeypatch)
    token, chat_id = qs._ask_telegram_info(
        "", env={"DIAMONDX10_TELEGRAM_TOKEN": "ENV-TOKEN-789"})
    assert token == "ENV-TOKEN-789"
    assert chat_id == "1234567890"
    assert ask_secret.calls == []
    assert ask.asked_about("chat")


def test_ask_telegram_info_chat_id_present_no_chat_prompt(monkeypatch):
    """Chat ID da co trong config -> khong hoi chat_id, chi hoi token."""
    _require_seam("_ask_telegram_info")
    monkeypatch.delenv("DIAMONDX10_TELEGRAM_TOKEN", raising=False)
    ask, _, ask_secret = _install_prompt_fakes(monkeypatch)
    token, chat_id = qs._ask_telegram_info("1234567890", env={})
    assert token == DISTINCT_TOKEN
    assert chat_id == "1234567890"
    assert len(ask_secret.calls) == 1
    assert ask.calls == []


def test_ask_telegram_info_nothing_missing_no_prompts(monkeypatch):
    """Token trong env + chat_id trong config -> ZERO prompt."""
    _require_seam("_ask_telegram_info")
    ask, _, ask_secret = _install_prompt_fakes(monkeypatch)
    token, chat_id = qs._ask_telegram_info(
        "1234567890", env={"DIAMONDX10_TELEGRAM_TOKEN": "ENV-TOKEN-789"})
    assert (token, chat_id) == ("ENV-TOKEN-789", "1234567890")
    assert ask.calls == []
    assert ask_secret.calls == []


def test_ask_telegram_info_skipped_returns_empty_strings(monkeypatch):
    """User bo qua ca 2 (Enter o ca 2 prompt) -> ("", "") = skipped."""
    _require_seam("_ask_telegram_info")
    monkeypatch.delenv("DIAMONDX10_TELEGRAM_TOKEN", raising=False)
    ask = _AskRecorder(chat_id="")
    monkeypatch.setattr(qs, "_ask", ask)
    monkeypatch.setattr(qs, "_ask_secret", _SecretRecorder(""))
    token, chat_id = qs._ask_telegram_info("", env={})
    assert token == ""
    assert chat_id == ""


# --- Password KHONG BAO GIO ghi ra dia / setx ------------------------------
def test_password_never_written_to_disk_or_subprocess(
        monkeypatch, tmp_path, capsys):
    """Mat khau dac biet di qua _ask_mt5_login_info roi _write_config:
    khong co trong file config, khong co trong bat ky argv subprocess nao,
    _persist_token_env khong bao gio nhan no."""
    _require_seam("_ask_mt5_login_info")
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    _install_prompt_fakes(monkeypatch)

    run_argvs = []

    class _FakeProc:
        returncode = 0

    def fake_run(argv, **kwargs):
        run_argvs.append([str(a) for a in argv])
        return _FakeProc()

    monkeypatch.setattr(qs.subprocess, "run", fake_run)

    persist_calls = []

    def fake_persist(token, existing=""):
        persist_calls.append((token, existing))
        return False

    monkeypatch.setattr(qs, "_persist_token_env", fake_persist)

    server, login, password = qs._ask_mt5_login_info("", "", env={})
    assert password == DISTINCT_PASSWORD

    shutil.copy(REPO_ROOT / "config.example.yaml",
                tmp_path / "config.example.yaml")
    monkeypatch.setattr(qs, "ROOT", tmp_path)
    qs._write_config(server, login)
    text = (tmp_path / "config.yaml").read_text(encoding="utf-8")

    assert DISTINCT_PASSWORD not in text
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("password:"):
            assert stripped in ("password:", "password: ''",
                                'password: ""'), line
    out = capsys.readouterr().out
    assert DISTINCT_PASSWORD not in out
    for argv in run_argvs:
        assert all(DISTINCT_PASSWORD not in a for a in argv), argv
    for args in persist_calls:
        assert all(DISTINCT_PASSWORD not in str(a) for a in args), args


# --- _start_webui: seam contract -------------------------------------------
def test_start_webui_signature():
    """Chu ky mandated: port=8000, host='127.0.0.1', popen/open_browser
    keyword-only (injectable de test, khong dung Popen/browser that)."""
    _require_seam("_start_webui")
    sig = inspect.signature(qs._start_webui)
    params = sig.parameters
    assert params["port"].default == 8000
    assert params["host"].default == "127.0.0.1"
    assert params["popen"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["open_browser"].kind is inspect.Parameter.KEYWORD_ONLY


class _FakeWebuiProc:
    """Tien trinh webui gia: wait() tra ngay hoac nem KeyboardInterrupt."""

    def __init__(self, behaviour="ok"):
        self.behaviour = behaviour
        self.terminated = False
        self.wait_calls = 0

    def wait(self, timeout=None):
        self.wait_calls += 1
        if self.behaviour == "keyboard":
            raise KeyboardInterrupt
        return 0

    def terminate(self):
        self.terminated = True

    def poll(self):
        # Con dang chay (behaviour "keyboard") thi None — nhu Popen that
        # khi wait() bi Ctrl+C ngat; da thoat thi 0.
        return None if self.behaviour == "keyboard" else 0


class _BrowserRecorder:
    def __init__(self):
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        return True


def _make_popen_factory(calls, behaviour="ok"):
    def factory(argv, **kwargs):
        proc = _FakeWebuiProc(behaviour)
        calls.append({"argv": [str(a) for a in argv], "kwargs": kwargs,
                      "proc": proc})
        return proc

    return factory


def _setup_webui_fakes(monkeypatch, port_free=True, port_ready=True):
    """Ep _is_port_in_use/_wait_for_port (raising=False: seam co the
    chua ton tai nhung _start_webui da ton tai)."""
    monkeypatch.setattr(qs, "_is_port_in_use",
                        lambda host, port: not port_free, raising=False)
    monkeypatch.setattr(qs, "_wait_for_port",
                        lambda host, port, timeout_sec=10.0: port_ready,
                        raising=False)


def test_start_webui_port_in_use_no_popen_browser_once(monkeypatch):
    """Port da co nguoi dung: tra 0, KHONG goi popen, mo browser 1 lan
    dung URL http://127.0.0.1:8000."""
    _require_seam("_start_webui")
    _setup_webui_fakes(monkeypatch, port_free=False)
    popen_calls = []
    browser = _BrowserRecorder()
    rc = qs._start_webui(port=8000, host="127.0.0.1",
                         popen=_make_popen_factory(popen_calls),
                         open_browser=browser)
    assert rc == 0
    assert popen_calls == []
    assert browser.calls == [WEBUI_URL]


def test_start_webui_opens_browser_and_spawns_webapi(monkeypatch):
    """Port trong: spawn `python -m diamondx10.webapi` voi env co
    MT5_PASSWORD + PYTHONPATH chua src/, mo browser dung URL 1 lan."""
    _require_seam("_start_webui")
    _setup_webui_fakes(monkeypatch, port_free=True, port_ready=True)
    monkeypatch.setenv("MT5_PASSWORD", "PW-TEST-ENV-123")
    popen_calls = []
    browser = _BrowserRecorder()
    rc = qs._start_webui(port=8000, host="127.0.0.1",
                         popen=_make_popen_factory(popen_calls),
                         open_browser=browser)
    assert rc == 0
    assert browser.calls == [WEBUI_URL]
    assert len(popen_calls) == 1
    argv = popen_calls[0]["argv"]
    # Entry point that: module diamondx10.webapi — `python -m diamondx10
    # webapi` KHONG ton tai trong CLI (argparse se bao invalid choice).
    assert argv == [sys.executable, "-m", "diamondx10.webapi"]
    env = popen_calls[0]["kwargs"].get("env") or {}
    assert env.get("MT5_PASSWORD") == "PW-TEST-ENV-123"
    assert str(qs.ROOT / "src") in env.get("PYTHONPATH", "")


def test_start_webui_spawns_real_webapi_entry_point():
    """Hoi quy: lenh quickstart spawn phai chay duoc that — chay
    `python -m diamondx10.webapi --help` trong subprocess, exit 0.
    (2026-11-29: quickstart spawn `python -m diamondx10 webapi` —
    lenh khong ton tai, argparse bao `invalid choice: 'webapi'`,
    cong 8000 khong bao gio mo tren may Windows cua Phu.)"""
    _require_seam("_start_webui")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(qs.ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-m", "diamondx10.webapi", "--help"],
        cwd=qs.ROOT, env=env, capture_output=True, text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "DiamondX10 WebAPI" in proc.stdout


def test_start_webui_ctrl_c_terminates_child_returns_zero(monkeypatch):
    """Ctrl+C trong luc cho (wait() nem KeyboardInterrupt): terminate
    tien trinh con roi tra 0 (dung sach, khong de server chay nen)."""
    _require_seam("_start_webui")
    _setup_webui_fakes(monkeypatch, port_free=True, port_ready=True)
    popen_calls = []
    browser = _BrowserRecorder()
    rc = qs._start_webui(port=8000, host="127.0.0.1",
                         popen=_make_popen_factory(popen_calls,
                                                   behaviour="keyboard"),
                         open_browser=browser)
    assert rc == 0
    assert len(popen_calls) == 1
    assert popen_calls[0]["proc"].terminated is True


# --- _is_port_in_use / _wait_for_port: socket that tren localhost ---------
def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def test_is_port_in_use_real_socket():
    """Socket that: port dang listen -> True; dong xong -> False."""
    _require_seam("_is_port_in_use")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    port = sock.getsockname()[1]
    try:
        assert qs._is_port_in_use("127.0.0.1", port) is True
    finally:
        sock.close()
    assert qs._is_port_in_use("127.0.0.1", port) is False


def test_is_port_in_use_closed_port_false():
    """Port khong co gi listen -> False."""
    _require_seam("_is_port_in_use")
    assert qs._is_port_in_use("127.0.0.1", _free_port()) is False


def test_wait_for_port_closed_port_false_fast():
    """Khong co listener: tra False trong timeout ngan (test phai nhanh)."""
    _require_seam("_wait_for_port")
    start = time.monotonic()
    assert qs._wait_for_port("127.0.0.1", _free_port(),
                             timeout_sec=0.5) is False
    assert time.monotonic() - start < 5.0


def test_wait_for_port_true_once_listener_appears():
    """Listener xuat hien giua chung: tra True (khong doi het timeout)."""
    _require_seam("_wait_for_port")
    port = _free_port()
    holder = {}

    def _listen_later():
        time.sleep(0.2)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        sock.listen(1)
        holder["sock"] = sock
        time.sleep(5)

    thread = threading.Thread(target=_listen_later, daemon=True)
    thread.start()
    try:
        assert qs._wait_for_port("127.0.0.1", port,
                                 timeout_sec=5.0) is True
    finally:
        if "sock" in holder:
            holder["sock"].close()


# --- --no-webui: co trong --help + flow bo qua _start_webui ---------------
def test_no_webui_flag_in_help(capsys):
    """--no-webui xuat hien trong --help cua quickstart.py main()."""
    out = _require_no_webui_flag(capsys)
    assert "--no-webui" in out


def test_webui_flag_in_help(capsys):
    """--webui xuat hien trong --help cua quickstart.py main()."""
    try:
        qs.main(["--help"])
    except SystemExit:
        pass
    out = capsys.readouterr().out
    assert "--webui" in out


class _FakeMT5TerminalTrial:
    """Terminal MT5 gia: server Trial, chi co symbol *m, tai khoan DEMO
    (copy mo hinh tu tests/test_quickstart.py de chay het main())."""

    AVAILABLE = {"EURUSDm", "XAUUSDm", "BTCUSDm", "BNBUSDm", "ETHUSDm",
                 "AMDm", "CDNSm", "SNPSm", "INTCm", "NVDAm"}

    def initialize(self, path=None):
        return True

    def login(self, login, password=None, server=None):
        return True

    def account_info(self):
        return SimpleNamespace(login=987654321, server="Exness-MT5Trial7",
                               balance=10000.0, trade_mode=0)

    def symbol_info(self, name):
        return SimpleNamespace(name=name) if name in self.AVAILABLE else None

    def symbol_select(self, name, enable):
        return name in self.AVAILABLE

    def last_error(self):
        return (0, "ok")

    def shutdown(self):
        return True


def _run_main_stubbed(monkeypatch, tmp_path, argv):
    """Chay main() het flow voi moi thu stub (nhu test_main_step5_*
    trong test_quickstart.py): khong pip, khong terminal that, khong
    MT5 that, khong _run_cli that. Tra (rc, stdout)."""
    import yaml

    import diamondx10.config as config_mod
    from diamondx10.data import mt5_feed

    shutil.copy(REPO_ROOT / "config.example.yaml",
                tmp_path / "config.example.yaml")
    monkeypatch.setattr(qs, "ROOT", tmp_path)
    monkeypatch.setattr(qs, "_pip_install", lambda *a, **k: True)
    monkeypatch.setattr(qs, "_ensure_pip", lambda *a, **k: None)
    monkeypatch.setattr(qs, "check_terminal",
                        lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(qs, "resolve_mt5_terminal_path",
                        lambda cfg=None: None)
    monkeypatch.setattr(qs, "_run_cli", lambda argv: 0)
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    monkeypatch.delenv("DIAMONDX10_TELEGRAM_TOKEN", raising=False)

    def fake_ask(prompt, default=None):
        if "server" in prompt.lower():
            return "Exness-MT5Trial7"
        if "login" in prompt.lower():
            return "987654321"
        return ""

    monkeypatch.setattr(qs, "_ask", fake_ask)
    monkeypatch.setattr(qs, "_ask_password", lambda *a, **k: "mat-khau-gia")
    monkeypatch.setattr(qs, "_ask_secret", lambda *a, **k: "")
    monkeypatch.setattr(mt5_feed, "load_mt5",
                        lambda mt5_module=None: _FakeMT5TerminalTrial())

    def fake_load_config(path=None):
        cfg_path = Path(path) if path is not None else tmp_path / "config.yaml"
        if not cfg_path.exists():
            return {}
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}

    monkeypatch.setattr(config_mod, "load_config", fake_load_config)
    return qs.main(argv)


def test_setup_only_skips_start_and_headless(monkeypatch, tmp_path,
                                             capsys):
    """--setup-only (muc 101): flow chay het (rc 0) ma KHONG goi
    _start_webui va KHONG goi _run_headless — duong cai-dat-roi-thoat
    danh cho script/test (truoc muc 101 day la --no-webui; nay
    --no-webui la che do chay ngam nen cac diem goi noi bo chuyen
    sang co nay)."""
    _require_seam("_start_webui")
    _require_seam("_run_headless")
    _require_no_webui_flag(capsys)
    calls = []

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return 0

    monkeypatch.setattr(qs, "_start_webui", spy)
    monkeypatch.setattr(qs, "_run_headless", spy)
    rc = _run_main_stubbed(
        monkeypatch, tmp_path,
        ["--skip-install", "--skip-tests", "--setup-only"])
    assert rc == 0
    assert calls == []


def test_no_webui_starts_headless_not_webui(monkeypatch, tmp_path,
                                            capsys):
    """--no-webui (muc 101): flow chay het roi goi _run_headless 1
    lan (spy — khong spawn gi that), KHONG goi _start_webui; rc cua
    headless duoc tra nguyen."""
    _require_seam("_start_webui")
    _require_seam("_run_headless")
    _require_no_webui_flag(capsys)
    webui_calls = []
    headless_calls = []

    def webui_spy(*args, **kwargs):
        webui_calls.append((args, kwargs))
        return 0

    def headless_spy(*args, **kwargs):
        headless_calls.append((args, kwargs))
        return 0

    monkeypatch.setattr(qs, "_start_webui", webui_spy)
    monkeypatch.setattr(qs, "_run_headless", headless_spy)
    rc = _run_main_stubbed(
        monkeypatch, tmp_path,
        ["--skip-install", "--skip-tests", "--no-webui"])
    assert rc == 0
    assert webui_calls == []
    assert len(headless_calls) == 1


def test_default_starts_headless_not_webui(monkeypatch, tmp_path,
                                           capsys):
    """Mac dinh (v75): khong co co nao — flow chay het roi goi
    _run_headless 1 lan (spy), KHONG goi _start_webui."""
    _require_seam("_start_webui")
    _require_seam("_run_headless")
    webui_calls = []
    headless_calls = []

    def webui_spy(*args, **kwargs):
        webui_calls.append((args, kwargs))
        return 0

    def headless_spy(*args, **kwargs):
        headless_calls.append((args, kwargs))
        return 0

    monkeypatch.setattr(qs, "_start_webui", webui_spy)
    monkeypatch.setattr(qs, "_run_headless", headless_spy)
    rc = _run_main_stubbed(
        monkeypatch, tmp_path, ["--skip-install", "--skip-tests"])
    assert rc == 0
    assert webui_calls == []
    assert len(headless_calls) == 1


def test_webui_flag_starts_webui(monkeypatch, tmp_path, capsys):
    """--webui (v75): flow chay het roi goi _start_webui 1 lan (spy),
    KHONG goi _run_headless."""
    _require_seam("_start_webui")
    _require_seam("_run_headless")
    webui_calls = []
    headless_calls = []

    def webui_spy(*args, **kwargs):
        webui_calls.append((args, kwargs))
        return 0

    def headless_spy(*args, **kwargs):
        headless_calls.append((args, kwargs))
        return 0

    monkeypatch.setattr(qs, "_start_webui", webui_spy)
    monkeypatch.setattr(qs, "_run_headless", headless_spy)
    rc = _run_main_stubbed(
        monkeypatch, tmp_path,
        ["--skip-install", "--skip-tests", "--webui"])
    assert rc == 0
    assert len(webui_calls) == 1
    assert headless_calls == []
