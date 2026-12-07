"""Test muc 102 (v70) — listener: get_updates loi thi throttle + backoff.

Nguyen nhan: getUpdates long-poll 30 giay nhung client urllib cat o
10 giay -> moi chu ky deu in canh bao "read operation timed out"
len console Windows cua Phu. Fix: telegram.get_updates tra None khi
loi (khac [] cua poll lang le); listener gom canh bao theo dot (lan 1
+ tom tat moi 20 lan lien tiep), nghi sau loi tang gap doi tu
interval_sec (tran 30 giay), khoi phuc in 1 dong "reconnected".

Dung Telegram gia + MT5 gia toi thieu, khong goi mang that, khong co
lenh that. Che do once giu nguyen: loi -> tra 1 sau 1 canh bao.
"""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10.listener import run_listener

CHAT_ID = "1234567890"


def _cfg():
    return {"language": "en",
            "telegram": {"enabled": True, "chat_id": CHAT_ID,
                         "max_entry_deviation_pct": 1.0},
            "mt5": {"demo_only": True}}


class _StubMT5:
    """MT5 toi thieu cho run_listener: terminal da ket noi."""

    def terminal_info(self):
        return SimpleNamespace(trade_allowed=True)

    def account_info(self):
        return SimpleNamespace(server="Exness-MT5Trial7", demo=True)


class _StubStore:
    """Pending store toi thieu — cac test nay khong xu ly callback."""

    def get(self, order_id):
        return None

    def resolve(self, order_id):
        return None, "Order not found"


class _FlakyTelegram:
    """Telegram gia theo kich ban: moi phan tu la batch (list), None
    (loi truyen tai), hoac Exception (loi raise). Het kich ban thi
    raise KeyboardInterrupt de dung vong lap (nhu Ctrl+C)."""

    def __init__(self, script):
        self._script = list(script)
        self.calls = []

    def get_updates(self, offset=None, timeout=30, cfg=None):
        self.calls.append({"offset": offset, "timeout": timeout})
        if not self._script:
            raise KeyboardInterrupt
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def answer_callback_query(self, *args, **kwargs):
        return True

    def edit_message_text(self, *args, **kwargs):
        return True

    def edit_message_reply_markup(self, *args, **kwargs):
        return True


@pytest.fixture
def _sleeps(monkeypatch):
    sleeps = []
    monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))
    return sleeps


def _run(tg, _sleeps, once=False, interval_sec=5, tmp_path=None):
    return run_listener(
        _cfg(), telegram=tg, mt5_module=_StubMT5(),
        pending_store=_StubStore(), once=once, interval_sec=interval_sec,
        kill_switch_path=str(tmp_path / "kill-switch.json"))


def test_none_failures_backoff_then_recovered(tmp_path, _sleeps, capsys):
    """3 lan None lien tiep: nghi 5, 10, 20 giay; chi 1 canh bao lan
    dau + 1 dong khoi phuc khi poll lang le tro lai."""
    tg = _FlakyTelegram([None, None, None, []])
    assert _run(tg, _sleeps, tmp_path=tmp_path) == 0
    assert len(tg.calls) == 5  # 3 loi + 1 poll lang le + 1 Ctrl+C
    assert _sleeps[:3] == [5, 10, 20]
    out = capsys.readouterr().out
    assert out.count("retrying in") == 1
    assert "retrying in 5s" in out
    assert "reconnected after 3 failed poll(s)" in out


def test_twenty_failures_warns_only_first_and_twentieth(tmp_path, _sleeps,
                                                       capsys):
    """21 lan None lien tiep: chi canh bao lan 1 + tom tat lan 20;
    backoff tran 30 giay."""
    tg = _FlakyTelegram([None] * 21)
    assert _run(tg, _sleeps, tmp_path=tmp_path) == 0
    assert len(tg.calls) == 22
    assert _sleeps[0] == 5 and _sleeps[1] == 10 and _sleeps[2] == 20
    assert _sleeps[3] == 30
    assert all(s <= 30 for s in _sleeps)
    out = capsys.readouterr().out
    assert out.count("retrying in") == 1
    assert out.count("still could not fetch updates") == 1
    assert "20 consecutive failures" in out


def test_none_failure_once_returns_1_and_warns_once(tmp_path, _sleeps,
                                                   capsys):
    """Che do once: loi None -> tra 1 sau dung 1 canh bao."""
    tg = _FlakyTelegram([None])
    assert _run(tg, _sleeps, once=True, tmp_path=tmp_path) == 1
    assert len(tg.calls) == 1
    assert _sleeps == []
    out = capsys.readouterr().out
    assert out.count("retrying in") == 1


def test_exception_failures_backoff_and_recovered(tmp_path, _sleeps, capsys):
    """Loi raise (nhu cu) di chung duong throttle/backoff: 2 lan
    RuntimeError roi poll lang le — 1 canh bao loi + 1 dong khoi phuc."""
    tg = _FlakyTelegram([RuntimeError("mat mang"),
                         RuntimeError("mat mang"), []])
    assert _run(tg, _sleeps, tmp_path=tmp_path) == 0
    assert _sleeps[:2] == [5, 10]
    out = capsys.readouterr().out
    assert out.count("ERROR listener get_updates: mat mang") == 1
    assert "reconnected after 2 failed poll(s)" in out
