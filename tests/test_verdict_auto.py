"""Test verdict-pull / verdict-watch (keo verdict PTCB tu kho GitHub).

Khong goi MT5, khong gui Telegram, khong chay git that (git pull duoc
tiem qua stub). Moi test dung thu muc repo gia + kho verdict tam.
"""
import json
import sys
from datetime import datetime, timezone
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

def test_next_slot_count_is_18():
    assert len(va.VERDICT_SLOTS) == 18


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


def test_next_slot_between_sessions():
    assert next_verdict_slot(_utc(2026, 12, 3, 12, 0)) == \
        _utc(2026, 12, 3, 16, 30)


def test_next_slot_after_last_slot_is_tomorrow_first():
    assert next_verdict_slot(_utc(2026, 12, 3, 20, 35)) == \
        _utc(2026, 12, 4, 6, 30)
    assert next_verdict_slot(_utc(2026, 12, 3, 20, 30)) == \
        _utc(2026, 12, 4, 6, 30)


def test_next_slot_post_session():
    # 30 phut sau khi phien dong (11:00 / 20:00 UTC).
    assert next_verdict_slot(_utc(2026, 12, 3, 11, 0)) == \
        _utc(2026, 12, 3, 11, 30)
    assert next_verdict_slot(_utc(2026, 12, 3, 11, 30)) == \
        _utc(2026, 12, 3, 16, 30)
    assert next_verdict_slot(_utc(2026, 12, 3, 19, 50)) == \
        _utc(2026, 12, 3, 20, 30)
    assert next_verdict_slot(_utc(2026, 12, 3, 19, 30)) == \
        _utc(2026, 12, 3, 20, 30)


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
    rc = cmd_verdict_watch({}, repo=tmp_path, once=True, store_path=store)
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
        cmd_verdict_watch({}, sleep_fn=_fake_sleep,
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
