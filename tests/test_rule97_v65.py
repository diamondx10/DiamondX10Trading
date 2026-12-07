"""Test muc 97 (v65): tu reset equity state khi DOI tai khoan MT5.

Loi: decisions/equity-state.json khong ghi no thuoc tai khoan nao.
Sau khi Phu doi Exness -> FTMO, web UI van hien so du cu 10.000,39
cua Exness; te hon, load_guard_and_positions chi xay lai guard khi
so du lech > 5% (neo muc 75) nen doi tai khoan CUNG co so du
(10.000,39 -> 10.000,00) giu nguyen duong cong + vi the cu trong
am tham.

Fix: state duoc dong dau tai khoan {broker, login, server}
(account_identity — uu tien account_info that, roi ve cfg);
load_guard_and_positions so dau da luu voi tai khoan dang ket
noi: KHAC -> backup file cu (equity-state.backup-<broker>-<login>
.json) + guard moi tu so du hien tai + bo vi the + log ro rang;
state truoc v65 chua co dau -> NHAN NUOI, dong dau o lan save ke
tiep, khong bao gio reset.

Chi dung file tam (monkeypatch decisions.EQUITY_STATE), khong cham
file that, khong can MT5 that.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions
from diamondx10.decisions import save_equity_state
from diamondx10.live import (
    account_identity,
    load_guard_and_positions,
    save_guard_and_positions,
)
from diamondx10.risk import DrawdownGuard

CAPS = {"xauusd": 2500.0}
KEY_A = {"broker": "exness", "login": "111111",
         "server": "Exness-MT5Trial6"}
KEY_B = {"broker": "ftmo", "login": "222222", "server": "FTMO-Server"}
POS = {"desk": "xauusd", "symbol": "XAUUSD", "ticket": 1}


def _cfg():
    return {
        "language": "en",
        "fund": {"total_capital_usd": 10000, "desks": {
            "xauusd": {"manager": "Yumi", "capital_usd": 2500}}},
        "risk": {"max_drawdown_pct": 10.0, "desk_warning_pct": 5.0},
        "mt5": {"broker": "ftmo", "login": 222222, "server": "FTMO-Server"},
    }


def _patch_state(monkeypatch, tmp_path):
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")


def _save_state(fund_capital, key, pnl=100.0, positions=(POS,)):
    guard = DrawdownGuard(fund_capital, CAPS, 10.0, 5.0,
                          account_key=key)
    if pnl:
        guard.record_pnl("xauusd", pnl)
    state = {"guard": guard.to_state(), "positions": list(positions)}
    save_equity_state(state)
    return state


# ---------------- (a) doi tai khoan -> reset + backup + log ------

def test_account_change_resets_and_backs_up(monkeypatch, tmp_path, capsys):
    _patch_state(monkeypatch, tmp_path)
    old_state = _save_state(8000.0, KEY_A)
    guard, positions = load_guard_and_positions(
        _cfg(), fund_total=10000.0, desk_capitals={"xauusd": 10000.0},
        account_key=KEY_B)
    # Guard moi tu so du hien tai, bo vi the cu, dong dau tai khoan moi.
    assert guard.fund_capital == pytest.approx(10000.0)
    assert guard.fund_curve == [pytest.approx(10000.0)]
    assert positions == []
    assert guard.account_key == KEY_B
    # Backup file cu theo dinh danh tai khoan CU, noi dung nguyen ven.
    backup = tmp_path / "equity-state.backup-exness-111111.json"
    assert backup.exists()
    assert json.loads(backup.read_text(encoding="utf-8")) == old_state
    # Log ro rang (en) + KHONG di qua nhanh neo > 5% (khong co backup
    # o nhanh do — backup la bang chung nhanh doi tai khoan da chay).
    out = capsys.readouterr().out
    assert "MT5 account changed" in out
    assert "exness / 111111" in out
    assert "ftmo / 222222" in out
    assert "Guard capital basis changed" not in out
    # Idempotent: save state moi roi load lai cung tai khoan B ->
    # giu nguyen, backup cu khong bi ghi de bang state moi.
    save_guard_and_positions(guard, positions)
    guard2, positions2 = load_guard_and_positions(
        _cfg(), fund_total=10000.0, desk_capitals={"xauusd": 10000.0},
        account_key=KEY_B)
    assert guard2.fund_curve == [pytest.approx(10000.0)]
    assert positions2 == []
    assert json.loads(backup.read_text(encoding="utf-8")) == old_state


# ---------------- (b) cung tai khoan -> giu nguyen ---------------

def test_same_account_preserves_state(monkeypatch, tmp_path, capsys):
    _patch_state(monkeypatch, tmp_path)
    _save_state(10000.0, KEY_B, pnl=50.25)
    guard, positions = load_guard_and_positions(
        _cfg(), fund_total=10000.0, desk_capitals=CAPS,
        account_key=KEY_B)
    assert guard.fund_curve == [pytest.approx(10000.0),
                                pytest.approx(10050.25)]
    assert positions == [POS]
    assert guard.account_key == KEY_B
    assert list(tmp_path.glob("*.backup-*.json")) == []
    assert "MT5 account changed" not in capsys.readouterr().out


# ---------------- (c) state truoc v65 (khong dau) -> nhan nuoi ---

def test_legacy_state_without_stamp_is_adopted(monkeypatch, tmp_path,
                                               capsys):
    _patch_state(monkeypatch, tmp_path)
    old_state = _save_state(10000.0, KEY_B, pnl=25.0)
    # Bo khoa "account" khoi guard state = dung hinh dang truoc v65.
    del old_state["guard"]["account"]
    save_equity_state(old_state)
    guard, positions = load_guard_and_positions(
        _cfg(), fund_total=10000.0, desk_capitals=CAPS,
        account_key=KEY_B)
    # Giu nguyen duong cong + vi the, khong backup, khong reset.
    assert guard.fund_curve == [pytest.approx(10000.0),
                                pytest.approx(10025.0)]
    assert positions == [POS]
    assert list(tmp_path.glob("*.backup-*.json")) == []
    assert "MT5 account changed" not in capsys.readouterr().out
    # Dong dau: sau 1 vong save, file state co dau tai khoan B.
    save_guard_and_positions(guard, positions)
    saved = decisions.load_equity_state()
    assert saved["guard"]["account"] == KEY_B


# ---------------- (d) doi tai khoan, so du lech < 5% -------------

def test_account_change_within_5pct_still_resets(monkeypatch, tmp_path):
    """Truong hop that cua Phu: 10.000,39 (Exness) -> 10.000,00
    (FTMO) lech 0,004% — nhanh neo > 5% khong kich hoat, nhung doi
    tai khoan van phai reset."""
    _patch_state(monkeypatch, tmp_path)
    _save_state(10000.39, KEY_A, pnl=0.39)
    guard, positions = load_guard_and_positions(
        _cfg(), fund_total=10000.0, desk_capitals={"xauusd": 10000.0},
        account_key=KEY_B)
    assert guard.fund_capital == pytest.approx(10000.0)
    assert guard.fund_curve == [pytest.approx(10000.0)]
    assert positions == []
    assert (tmp_path / "equity-state.backup-exness-111111.json").exists()


# ---------------- account_identity -------------------------------

def test_account_identity_prefers_connected_account():
    account = SimpleNamespace(login=222222, server="FTMO-Server")
    key = account_identity(_cfg(), account, server="Cfg-Server")
    # account_info that thang cfg; login so nguyen -> chuoi;
    # broker cfg "ftmo" (active_broker_id da lower-case).
    assert key == KEY_B


def test_account_identity_falls_back_to_cfg():
    assert account_identity(_cfg(), None) == KEY_B
    # Khong account, cfg khong co login/server -> khong xac dinh
    # duoc tai khoan nao -> None (nguoi goi bo qua kiem tra).
    assert account_identity({"language": "en", "mt5": {}}, None) is None
    assert account_identity({}, None) is None


def test_guard_state_roundtrip_carries_account_key():
    guard = DrawdownGuard(10000, CAPS, 10.0, 5.0, account_key=KEY_A)
    restored = DrawdownGuard.from_state(guard.to_state())
    assert restored.account_key == KEY_A
    plain = DrawdownGuard(10000, CAPS, 10.0, 5.0)
    assert plain.to_state()["account"] is None
    assert DrawdownGuard.from_state(plain.to_state()).account_key is None
