"""Test muc 101 (v69) — quickstart --no-webui = START ALL chay ngam.

Bao quan ly tien trinh cua qs._run_headless bang tien trinh GIA
(khong spawn gi that): spawn du thanh phan + dung argv nhu webapi
START ALL, env con ke thua MT5_PASSWORD trong bo nho, output gan
tien to [thanh-phan], 1 con chet -> dung cac con con lai + rc 1,
Ctrl+C (mo phong bang KeyboardInterrupt tu poll) -> dung sach +
rc 0, spawn loi -> dung cac con da chay + rc 1. Co che do cua
main() (flag matrix) nam o test_quickstart_webui.py.
"""
import importlib.util
import io
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))


def load_quickstart():
    spec = importlib.util.spec_from_file_location(
        "quickstart_headless_under_test", REPO_ROOT / "quickstart.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qs = load_quickstart()

CFG = {"capital": {"active_desks": ["xauusd"]},
       "live": {"enabled_symbols": ["XAUUSD"]}}


class _FakeProc:
    """Tien trinh con gia: poll() theo kich ban, terminate/kill ghi
    lai, stdout la StringIO de thread doc dong chay het ngay."""

    def __init__(self, lines=(), die_after=None, die_code=3,
                 interrupt_after=None):
        self.stdout = io.StringIO("".join(lines))
        self._polls = 0
        self._die_after = die_after
        self._die_code = die_code
        self._interrupt_after = interrupt_after
        self.returncode = None
        self.terminated = False
        self.killed = False

    def poll(self):
        self._polls += 1
        if (self._interrupt_after is not None
                and self._polls > self._interrupt_after):
            raise KeyboardInterrupt
        if self.returncode is not None:
            return self.returncode
        if (self._die_after is not None
                and self._polls > self._die_after):
            self.returncode = self._die_code
            return self.returncode
        return None

    def terminate(self):
        self.terminated = True
        if self.returncode is None:
            self.returncode = 0

    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


class _FakePopen:
    """popen gia: ghi lai (argv, kwargs) + tra _FakeProc theo argv.

    scripts: {tu khoa trong argv: dict tham so _FakeProc}; fail_on:
    tu khoa argv ma Popen se raise OSError.
    """

    def __init__(self, scripts=None, fail_on=None):
        self.calls = []
        self.procs = []
        self._scripts = scripts or {}
        self._fail_on = fail_on

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        joined = " ".join(argv)
        if self._fail_on and self._fail_on in joined:
            raise OSError("spawn loi gia")
        script = {}
        for key, value in self._scripts.items():
            if key in joined:
                script = value
                break
        proc = _FakeProc(**script)
        self.procs.append(proc)
        return proc


def _run(popen, cfg=None, **kwargs):
    kwargs.setdefault("sleep", lambda _s: None)
    kwargs.setdefault("poll_interval", 0)
    return qs._run_headless(cfg=cfg if cfg is not None else CFG,
                            popen=popen, **kwargs)


def _argv_of(popen, needle):
    for argv, _kwargs in popen.calls:
        if needle in " ".join(argv):
            return argv
    return None


# ---------------- spawn + env + tien to ----------------

def test_spawns_all_components_like_webapi_start_all(capsys):
    popen = _FakePopen(scripts={"verdict-watch": {"die_after": 0}})
    rc = _run(popen)
    assert rc == 1  # verdict-watch chet ngay -> dung tat ca
    assert len(popen.calls) == 3
    live_argv = _argv_of(popen, "live")
    assert live_argv[-4:] == ["live", "--desk", "xauusd",
                              "--recommend-only"]
    assert _argv_of(popen, "telegram-listen")[-1] == "telegram-listen"
    assert _argv_of(popen, "verdict-watch")[-1] == "verdict-watch"
    out = capsys.readouterr().out
    assert "HEADLESS START ALL" in out
    assert "live-xauusd" in out and "XAUUSD" in out
    assert "Ctrl+C" in out


def test_child_env_carries_mt5_password_in_memory(monkeypatch):
    monkeypatch.setenv("MT5_PASSWORD", "mat-khau-gia-chi-trong-test")
    popen = _FakePopen(scripts={"verdict-watch": {"die_after": 0}})
    _run(popen)
    assert popen.calls, "chua spawn con nao"
    for _argv, kwargs in popen.calls:
        env = kwargs["env"]
        assert env["MT5_PASSWORD"] == "mat-khau-gia-chi-trong-test"
        assert "src" in env["PYTHONPATH"]
        assert env["PYTHONUNBUFFERED"] == "1"


def test_multi_desk_spawns_one_live_per_desk():
    cfg = {"capital": {"active_desks": ["xauusd", "forex"]},
           "live": {"enabled_symbols": ["XAUUSD", "EURUSD"]}}
    popen = _FakePopen(scripts={"verdict-watch": {"die_after": 0}})
    _run(popen, cfg=cfg)
    assert len(popen.calls) == 4  # 2 live + listener + verdict-watch
    assert _argv_of(popen, "xauusd") is not None
    assert _argv_of(popen, "forex") is not None


def test_output_lines_prefixed_per_component(capsys):
    popen = _FakePopen(scripts={
        "telegram-listen": {"lines": ["listener xin chao\n"]},
        "live": {"lines": ["live dong mot\n", "live dong hai\n"]},
        "verdict-watch": {"die_after": 1},
    })
    rc = _run(popen)
    assert rc == 1
    out = capsys.readouterr().out
    assert "[listener] listener xin chao" in out
    assert "[live-xauusd] live dong mot" in out
    assert "[live-xauusd] live dong hai" in out


# ---------------- chet bat thuong / Ctrl+C / spawn loi ----------------

def test_child_death_stops_others_and_returns_1(capsys):
    popen = _FakePopen(scripts={"live": {"die_after": 1, "die_code": 7}})
    rc = _run(popen)
    assert rc == 1
    live_proc, listener_proc, verdict_proc = popen.procs
    assert live_proc.returncode == 7
    assert listener_proc.terminated and verdict_proc.terminated
    out = capsys.readouterr().out
    assert "[live-xauusd]" in out and "exit code 7" in out


def test_ctrl_c_graceful_stop_returns_0(capsys):
    # poll() cua con dau tien nem KeyboardInterrupt o vong quet thu 2
    # — dung duong Ctrl+C ma khong can signal that.
    popen = _FakePopen(scripts={"live": {"interrupt_after": 1}})
    rc = _run(popen)
    assert rc == 0
    assert all(p.terminated for p in popen.procs)
    assert not any(p.killed for p in popen.procs)
    out = capsys.readouterr().out
    assert "stopping all components" in out
    assert "stopped cleanly" in out


def test_spawn_failure_stops_started_and_returns_1(capsys):
    popen = _FakePopen(fail_on="telegram-listen")
    rc = _run(popen)
    assert rc == 1
    assert len(popen.procs) == 1  # chi live da chay
    assert popen.procs[0].terminated
    out = capsys.readouterr().out
    assert "[listener]" in out


def test_stubborn_child_is_killed_after_timeout():
    class _Stubborn(_FakeProc):
        def terminate(self):
            self.terminated = True  # khong chet

        def wait(self, timeout=None):
            if timeout is not None and self.returncode is None:
                raise TimeoutError("gia lap qua timeout")
            return self.returncode

    class _Popen:
        def __init__(self):
            self.calls = []
            self.procs = []

        def __call__(self, argv, **kwargs):
            self.calls.append((list(argv), kwargs))
            if "verdict-watch" in " ".join(argv):
                proc = _FakeProc(die_after=0)
            elif "live" in " ".join(argv):
                proc = _Stubborn()
            else:
                proc = _FakeProc()
            self.procs.append(proc)
            return proc

    popen = _Popen()
    rc = qs._run_headless(cfg=CFG, popen=popen, sleep=lambda _s: None,
                          poll_interval=0, stop_timeout=0)
    assert rc == 1
    stubborn = popen.procs[0]
    assert stubborn.terminated and stubborn.killed


def test_headless_components_fallback_without_active_desks():
    components = qs._headless_components({})
    names = [name for name, _argv in components]
    assert names == ["live-forex", "listener", "verdict-watch"]
