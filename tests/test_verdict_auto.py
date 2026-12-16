"""Test verdict-pull / verdict-watch (keo verdict PTCB tu kho GitHub).

Khong goi MT5, khong gui Telegram, khong chay git that (git pull duoc
tiem qua stub). Moi test dung thu muc repo gia + kho verdict tam.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import diamondx10.verdict_auto as va
from diamondx10.synthesis import load_verdicts
from diamondx10.verdict_auto import (
    cmd_verdict_pull, cmd_verdict_watch, next_verdict_slot,
    pick_verdict_file)


def _utc(year, month, day, hour, minute):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def _verdict(**overrides):
    verdict = {"desk": "xauusd", "analyst": "Yumi",
               "direction": "neutral", "confidence": 0.55,
               "drivers": ["Soft US jobs data eased rate fears"],
               "risks": ["Hawkish Fed expectations"],
               "note": "test verdict",
               "created_utc": "2026-12-03T11:20:00+00:00"}
    verdict.update(overrides)
    return verdict


def _write_verdict(path, verdict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(verdict, ensure_ascii=False),
                    encoding="utf-8")


class _GitOk:
    """Stub git pull thanh cong; ghi lai so lan goi."""
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        return _Result(0, "Already up to date.\n")


class _GitFail:
    """Stub git pull loi (rc != 0)."""
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append(argv)
        return _Result(1, "", "fatal: not a git repository")


class _Result:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


# --- next_verdict_slot ---

def test_verdict_slots_per_week_is_239():  # muc 88, v52
    # Dem tren 336 ranh :00/:30 cua 1 tuan day du, ca 2 mua.
    for y, mo, d in [(2026, 12, 7), (2027, 7, 12)]:
        start = _utc(y, mo, d, 0, 0)
        n = sum(1 for i in range(7 * 48)
                if va.is_verdict_slot(start + timedelta(minutes=30 * i)))
        assert n == 239


def test_next_slot_before_first_slot():
    assert next_verdict_slot(_utc(2026, 12, 3, 6, 0)) == \
        _utc(2026, 12, 3, 6, 30)


def test_next_slot_in_session():
    assert next_verdict_slot(_utc(2026, 12, 3, 7, 7)) == \
        _utc(2026, 12, 3, 7, 30)


def test_next_slot_exactly_on_slot_moves_to_next():
    assert next_verdict_slot(_utc(2026, 12, 3, 7, 30)) == \
        _utc(2026, 12, 3, 8, 0)
    assert next_verdict_slot(_utc(2026, 12, 3, 6, 30)) == \
        _utc(2026, 12, 3, 7, 0)


def test_next_slot_market_hours():  # muc 88, v52
    # Thu sau 21:00 -> 21:30; 21:30 -> post-close 22:30; 22:30 ->
    # Chu nhat 22:30 tuan sau (Thu bay khong co slot).
    assert next_verdict_slot(_utc(2026, 12, 4, 21, 0)) == \
        _utc(2026, 12, 4, 21, 30)
    assert next_verdict_slot(_utc(2026, 12, 4, 21, 30)) == \
        _utc(2026, 12, 4, 22, 30)
    assert next_verdict_slot(_utc(2026, 12, 4, 22, 30)) == \
        _utc(2026, 12, 6, 22, 30)
    assert next_verdict_slot(_utc(2026, 12, 5, 10, 0)) == \
        _utc(2026, 12, 6, 22, 30)
    assert next_verdict_slot(_utc(2026, 12, 6, 22, 0)) == \
        _utc(2026, 12, 6, 22, 30)
    assert next_verdict_slot(_utc(2026, 12, 6, 22, 30)) == \
        _utc(2026, 12, 6, 23, 30)


def test_next_slot_between_sessions():
    assert next_verdict_slot(_utc(2026, 12, 3, 11, 45)) == \
        _utc(2026, 12, 3, 12, 0)


def test_next_slot_after_last_slot_is_next_market_open():
    # Thu sau 22:30 (post-close) -> Chu nhat 22:30 tuan sau mo cua.
    assert next_verdict_slot(_utc(2026, 12, 4, 22, 30)) == \
        _utc(2026, 12, 6, 22, 30)
    # Thu bay khong co slot -> Chu nhat 22:30.
    assert next_verdict_slot(_utc(2026, 12, 5, 10, 0)) == \
        _utc(2026, 12, 6, 22, 30)


def test_next_slot_post_session():
    # 30 phut sau khi phien dong (11:00 / 20:00 UTC — nay la slot
    # trong phien, vi live mo ca ngay thi truong).
    assert next_verdict_slot(_utc(2026, 12, 3, 11, 0)) == \
        _utc(2026, 12, 3, 11, 30)
    assert next_verdict_slot(_utc(2026, 12, 3, 11, 30)) == \
        _utc(2026, 12, 3, 12, 0)
    assert next_verdict_slot(_utc(2026, 12, 3, 19, 50)) == \
        _utc(2026, 12, 3, 20, 0)
    assert next_verdict_slot(_utc(2026, 12, 3, 19, 30)) == \
        _utc(2026, 12, 3, 20, 0)


def test_next_slot_evening_session():
    assert next_verdict_slot(_utc(2026, 12, 3, 17, 2)) == \
        _utc(2026, 12, 3, 17, 30)
    assert next_verdict_slot(_utc(2026, 12, 3, 16, 50)) == \
        _utc(2026, 12, 3, 17, 0)


# --- pick_verdict_file ---

def test_pick_prefers_latest(tmp_path):
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict())
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261203-1000.json",
                   _verdict())
    assert pick_verdict_file(tmp_path).name == "xauusd-latest.json"


def test_pick_newest_dated_today_without_latest(tmp_path):
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261202-1900.json",
                   _verdict())
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261203-0645.json",
                   _verdict())
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261203-1000.json",
                   _verdict())
    got = pick_verdict_file(tmp_path, now=_utc(2026, 12, 3, 12, 0))
    assert got.name == "xauusd-20261203-1000.json"


def test_pick_newest_overall_when_no_file_today(tmp_path):
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261201-1000.json",
                   _verdict())
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261202-1900.json",
                   _verdict())
    got = pick_verdict_file(tmp_path, now=_utc(2026, 12, 3, 12, 0))
    assert got.name == "xauusd-20261202-1900.json"


def test_pick_ignores_other_desk_and_bad_names(tmp_path):
    _write_verdict(tmp_path / "verdicts" / "forex-latest.json", _verdict())
    _write_verdict(tmp_path / "verdicts" / "xauusd-not-a-date.json",
                   _verdict())
    assert pick_verdict_file(tmp_path) is None


def test_pick_none_when_no_verdicts_dir(tmp_path):
    assert pick_verdict_file(tmp_path) is None


# --- cmd_verdict_pull ---

def test_pull_happy_path_saves_latest(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict())
    git = _GitOk()
    rc = cmd_verdict_pull({}, repo=tmp_path, run=git, store_path=store)
    assert rc == 0
    assert git.calls and git.calls[0][:2] == ["git", "pull"]
    saved = load_verdicts(store)["xauusd"]
    assert saved["direction"] == "neutral"
    assert saved["confidence"] == 0.55


def test_pull_git_failure_still_uses_local_files(tmp_path, capsys):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict(direction="buy", confidence=0.7))
    rc = cmd_verdict_pull({}, repo=tmp_path, run=_GitFail(),
                          store_path=store)
    assert rc == 0
    assert load_verdicts(store)["xauusd"]["direction"] == "buy"
    assert "git pull" in capsys.readouterr().out


def test_pull_no_git_binary_still_uses_local_files(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict())

    def _no_git(argv, **kwargs):
        raise FileNotFoundError("git")

    assert cmd_verdict_pull({}, repo=tmp_path, run=_no_git,
                            store_path=store) == 0
    assert load_verdicts(store)["xauusd"]["direction"] == "neutral"


def test_pull_no_git_flag_never_runs_git(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict())

    def _boom(argv, **kwargs):
        raise AssertionError("git must not run with --no-git")

    assert cmd_verdict_pull({}, repo=tmp_path, no_git=True, run=_boom,
                            store_path=store) == 0


def test_pull_no_verdict_files_returns_1(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    assert cmd_verdict_pull({}, repo=tmp_path, run=_GitOk(),
                            store_path=store) == 1
    assert not store.exists()


def test_pull_invalid_verdict_returns_1_and_keeps_store(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict(direction="sideways"))
    assert cmd_verdict_pull({}, repo=tmp_path, run=_GitOk(),
                            store_path=store) == 1
    assert not store.exists()


def test_pull_dated_fallback_when_latest_missing(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-20261203-0645.json",
                   _verdict(direction="sell", confidence=0.62))
    rc = cmd_verdict_pull({}, repo=tmp_path, run=_GitOk(),
                          store_path=store,
                          now=_utc(2026, 12, 3, 12, 0))
    assert rc == 0
    assert load_verdicts(store)["xauusd"]["direction"] == "sell"


def test_pull_older_verdict_does_not_overwrite_newer_stored(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict(direction="sell",
                            created_utc="2026-12-03T08:00:00+00:00"))
    newer = _verdict(direction="buy",
                     created_utc="2026-12-03T11:20:00+00:00")
    from diamondx10.synthesis import save_verdict
    save_verdict(newer, store)  # kho da co ban moi hon truoc
    rc = cmd_verdict_pull({}, repo=tmp_path, run=_GitOk(),
                          store_path=store)
    assert rc == 0
    assert load_verdicts(store)["xauusd"]["direction"] == "buy"


# --- cmd_verdict_watch ---

def test_watch_once_pulls_once(tmp_path):
    store = tmp_path / "fundamental-verdicts.json"
    _write_verdict(tmp_path / "verdicts" / "xauusd-latest.json",
                   _verdict())
    rc = cmd_verdict_watch({}, repo=tmp_path, once=True, store_path=store,
                           desk="xauusd")
    assert rc == 0
    assert load_verdicts(store)["xauusd"]["direction"] == "neutral"


class _BreakLoop(Exception):
    pass


def test_watch_loop_sleeps_until_next_slot_then_pulls(monkeypatch):
    """Vong lap: ngu toi slot ke tiep (07:00) roi keo, lap lai."""
    pulls = []
    waits = []
    times = iter([_utc(2026, 12, 3, 6, 30), _utc(2026, 12, 3, 6, 45)])

    def _fake_pull(cfg, **kwargs):
        pulls.append(kwargs)
        return 0

    def _fake_sleep(seconds):
        waits.append(seconds)
        if len(waits) == 2:
            raise _BreakLoop()

    monkeypatch.setattr(va, "cmd_verdict_pull", _fake_pull)
    with pytest.raises(_BreakLoop):
        cmd_verdict_watch({}, desk="xauusd", sleep_fn=_fake_sleep,
                          now_fn=lambda: next(times))
    assert waits[0] == pytest.approx(30 * 60)  # 06:30 -> 07:00
    assert waits[1] == pytest.approx(15 * 60)  # 06:45 -> 07:00
    assert len(pulls) == 1


def test_watch_loop_stops_cleanly_on_keyboard_interrupt(monkeypatch):
    def _fake_sleep(seconds):
        raise KeyboardInterrupt()

    rc = cmd_verdict_watch({}, sleep_fn=_fake_sleep,
                           now_fn=lambda: _utc(2026, 12, 3, 6, 30))
    assert rc == 0


# --- CLI wiring ---

def test_cli_verdict_pull_help(capsys):
    from diamondx10.__main__ import main
    with pytest.raises(SystemExit) as exc:
        main(["verdict-pull", "--help"])
    assert exc.value.code == 0
    assert "verdict-pull" in capsys.readouterr().out


def test_cli_verdict_watch_help(capsys):
    from diamondx10.__main__ import main
    with pytest.raises(SystemExit) as exc:
        main(["verdict-watch", "--help"])
    assert exc.value.code == 0
    assert "verdict-watch" in capsys.readouterr().out


# --- Canh timing theo lich FA (chi thi 2026-12-16) ---

def test_next_pull_slot_aligns_after_m15_boundaries():
    """Moc keo +6/+8 phut sau moi moc chu ky M15 (lich FA nhanh)."""
    assert va._next_pull_slot(_utc(2026, 12, 16, 16, 1)) == _utc(2026, 12, 16, 16, 6)
    assert va._next_pull_slot(_utc(2026, 12, 16, 16, 6)) == _utc(2026, 12, 16, 16, 8)
    assert va._next_pull_slot(_utc(2026, 12, 16, 16, 8)) == _utc(2026, 12, 16, 16, 21)
    assert va._next_pull_slot(_utc(2026, 12, 16, 16, 53)) == _utc(2026, 12, 16, 17, 6)
    assert va._next_pull_slot(_utc(2026, 12, 16, 23, 55)) == _utc(2026, 12, 17, 0, 6)


def test_mini_cycle_eligible_only_when_fa_blocked():
    from diamondx10.live import _mini_cycle_eligible
    assert _mini_cycle_eligible(
        {"AUDUSD": {"status": "BLOCKED-PROBE-FA-PENDING"}}, "AUDUSD")
    assert _mini_cycle_eligible(
        {"XAUUSD": {"status": "BLOCKED-FA-CONFLICT"}}, "XAUUSD")
    assert not _mini_cycle_eligible(
        {"XAUUSD": {"status": "RECOMMENDED"}}, "XAUUSD")
    assert not _mini_cycle_eligible(
        {"XAUUSD": {"status": "HELD"}}, "XAUUSD")
    assert not _mini_cycle_eligible({}, "XAUUSD")


def test_has_active_pending_dedup(tmp_path):
    from diamondx10.live import _has_active_pending
    from diamondx10.pending import PendingOrderStore
    store = PendingOrderStore(tmp_path / "pending.json")
    assert not _has_active_pending(store, "EURUSD", 123)
    store.create({"desk": "forex", "manager": "Yuling Pan",
                  "symbol": "EURUSD", "action": "BUY", "entry": 1.07,
                  "sl": 1.06, "tp": 1.08, "volume": 0.01,
                  "risk_usd": 10, "signal_bar_time": 123})
    assert _has_active_pending(store, "EURUSD", 123)
    assert not _has_active_pending(store, "EURUSD", 456)
    assert not _has_active_pending(store, "AUDUSD", 123)


def test_cycle_start_pull_flag_default_on():
    from diamondx10.live import _verdict_pull_at_cycle_start
    assert _verdict_pull_at_cycle_start({}) is True
    assert _verdict_pull_at_cycle_start(
        {"verdict": {"pull_at_cycle_start": False}}) is False
