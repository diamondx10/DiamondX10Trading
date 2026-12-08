"""Test hanh vi i18n terminal (quy tac 67) — bo sung cho
tests/test_i18n.py, KHONG lap lai:

- tests/test_i18n.py da co: parity khoa ca 2 ngon ngu
  (test_every_key_exists_in_both_languages), term()/tprint() co ban,
  vong live HOLD theo config (test_live_loop_output_follows_config_
  language), CLI LUON tieng Anh ke ca khi config la vi (quy tac 68,
  test_main_forces_english_even_with_vi_config_file).
- tests/test_report.py da co: format_report ca 2 ngon ngu
  (test_format_report_english_from_config).
- tests/test_quickstart.py da co: quickstart --check-only tieng Anh
  (test_step1_check_only_english_when_config_is_english).
- tests/test_test_run.py da co: test_run main() tieng Anh e2e
  (test_main_uses_config_language_english) + DiagLogger tieng Anh
  (test_diag_logger_error_details_english).

File nay them:
  (a) am: output vong live EN khong lan tieng Viet (khong dau) va
      khong co dau tieng Viet; VI co dau day du — chi xet cac dong
      dich bang term.* (xem ghi chu ve dong `Signal:` o duoi).
  (b) ma trang thai (TRADED / RECOMMENDED / BLOCKED-* / CLOSE /
      PASS / FAIL / SKIP) giong nhau o ca 2 ngon ngu.
  (c) config thieu `language` mac dinh en; CLI LUON tieng Anh ke ca
      khi config la vi (quy tac 68), co --lang da bi bo.
  (d) so khoa term.* that theo tung prefix (phan biet khoi so 103
      cua worker 1 / 218 cua worker 2 — xem test_term_key_counts).
  (e) bao cao ngay qua CLI `report` LUON tieng Anh (duong tieng Viet
      chi con khi goi build_report/format_report truc tiep).

Ghi chu ve gioi han da biet (honest limit, xem quy tac 67):
`term.live.signal` IN 1 dong gon tu muc 102 (v70: action + reason +
tom tat pattern, KHONG in nguyen dict tin hieu) — nhung ly do chien
luoc + tom tat pattern van bang tieng Viet khong dau (VD 'khong mo
lenh moi', 'mau hinh tang') nen output EN van lan tieng Viet o dong
do. Day la du lieu / ly do noi bo chua dich, khong phai template
term.* — test o day khang dinh hanh vi hien tai de viec sua sau nay
nhin thay duoc, KHONG coi do la dat.
"""
import csv
import importlib.util
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, killswitch
from diamondx10.config import load_config
from diamondx10.i18n import STRINGS, get_language
from diamondx10.live import process_symbol, run_live_loop
from diamondx10.report import build_report
from diamondx10.risk import DrawdownGuard

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_test_run():
    spec = importlib.util.spec_from_file_location(
        "test_run_under_test", REPO_ROOT / "test_run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Fixture feed gia -------------------------------------------------
# Ban sao thu gon tu tests/test_i18n.py (_FlatFeed) va
# tests/test_recommend.py (FakeMT5Live / FakeLiveFeed / trend_bars /
# FakePendingStore) — tu chua de file nay chay doc lap.

class _FlatFeed:
    """Feed gia cho vong live: nen di ngang -> HOLD, khong lenh."""

    def __init__(self):
        self._bars = [
            {"time": 1700000000 + i * 900, "open": 103.2,
             "high": 103.7, "low": 102.7, "close": 103.2}
            for i in range(60)]

    def bars(self, n=60):
        return list(self._bars[-n:])

    def latest_price(self, symbol=None):
        return 103.2

    def account_info(self):
        # So du demo 10.000 USD (muc 75: live giai von tu balance —
        # config cu khong co capital.active_desks nen chia 4 desk =
        # 2.500/desk, giu nguyen ky vong HOLD cua test nay).
        return SimpleNamespace(trade_mode=0, server="Exness-MT5Trial7",
                               demo=True, balance=10000.0)

    def close(self):
        return True


def _trend_bars(pattern=(0.2, 0.2, -0.25), n=60, start=100.0):
    """Nen theo mau tang lap lai — cho tin hieu BUY that."""
    closes, c = [], start
    for i in range(n):
        c += pattern[i % len(pattern)]
        closes.append(round(c, 2))
    return [{"time": 1700000000 + i * 900, "open": cl - 0.05,
             "high": cl + 0.5, "low": cl - 0.5, "close": cl}
            for i, cl in enumerate(closes)]


class _FakeMT5Live:
    """MT5 gia cho live: tai khoan demo, khong dat lenh that."""

    TIMEFRAME_M15 = 15
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 1

    def __init__(self, trade_mode=0, server="Exness-MT5Trial7"):
        self._trade_mode = trade_mode
        self._server = server
        self.sent_orders = []

    def initialize(self, path=None):
        return True

    def login(self, login, password=None, server=None):
        return True

    def last_error(self):
        return (0, "ok")

    def symbol_info(self, symbol):
        return SimpleNamespace(name=symbol)

    def symbol_select(self, symbol, enable):
        return True

    def copy_rates_from_pos(self, symbol, timeframe, start, count):
        return [{"time": 1700000000 + i * 900, "open": 100.0,
                 "high": 100.5, "low": 99.5, "close": 100.0}
                for i in range(count)]

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=103.0, ask=103.1)

    def account_info(self):
        return SimpleNamespace(trade_mode=self._trade_mode,
                               server=self._server, demo=True)

    def history_deals_get(self, *args, **kwargs):
        return []

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(request)
        return SimpleNamespace(retcode=10009, order=777001,
                               comment="Done")

    def shutdown(self):
        return True


class _FakeLiveFeed:
    """Feed gia: bars/latest thay doi duoc, co mt5 + account_info demo."""

    def __init__(self, bars_data, latest, mt5=None):
        self.bars_data = bars_data
        self._latest = latest
        self.mt5 = mt5

    def bars(self, n=60):
        return list(self.bars_data[-n:])

    def latest_price(self, symbol=None):
        return self._latest

    def account_info(self):
        return self.mt5.account_info() if self.mt5 is not None else None

    def close(self):
        return True


class _FakePendingStore:
    """PendingOrderStore gia, dung hop dong that (create/get)."""

    def __init__(self, path=None):
        self.path = path
        self.orders = {}
        self._n = 0

    def create(self, order, ttl_min=15):
        self._n += 1
        pid = f"{self._n:08x}"
        rec = dict(order)
        rec["id"] = pid
        rec["ttl_min"] = float(ttl_min)
        rec["expires_at"] = (
            datetime.now(timezone.utc)
            + timedelta(minutes=float(ttl_min))).isoformat()
        rec["status"] = "PENDING"
        self.orders[pid] = rec
        return pid

    def get(self, pid):
        return self.orders.get(pid)


_DESKS = {"forex": 2500, "xauusd": 2500, "crypto": 2500,
          "us_securities": 2500}


def _make_guard():
    return DrawdownGuard(10000, _DESKS, max_drawdown_pct=10.0,
                         desk_warning_pct=5.0)


@pytest.fixture
def _tmp_decisions(monkeypatch, tmp_path):
    """LOG + equity state tam de test khong dong vao decisions/ that."""
    log_path = tmp_path / "decisions-log.csv"
    state_path = tmp_path / "equity-state.json"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    return log_path, state_path


def _log_rows(log_path):
    if not log_path.exists():
        return []
    with open(log_path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _run_flat_loop(monkeypatch, tmp_path, language):
    """1 chu ky live HOLD tren feed phang; tra stdout."""
    import diamondx10.live as live_mod

    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / "equity-state.json")
    monkeypatch.setattr(live_mod, "is_engaged",
                        lambda: False)
    cfg = load_config()
    if language is None:
        cfg.pop("language", None)
    else:
        cfg["language"] = language
    cfg["telegram"] = {"enabled": False}
    run_live_loop(cfg, "forex", symbols=["EURUSD"], max_cycles=1,
                  feed_factory=lambda s: _FlatFeed(),
                  sleep_fn=lambda s: None)


# Cac ky tu co dau tieng Viet — khong duoc xuat hien trong output EN
# (dong dich bang term.*).
_VI_DIACRITICS = set(
    "àáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủ"
    "ứừửữựỳỵỷỹđ"
    "ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦ"
    "ỨỪỬỮỰỲỴỶỸ")

# Manh tieng Viet khong dau dac trung cho cac dong live tieng Viet —
# khong duoc xuat hien trong output EN.
_VI_NODIACRITIC_FRAGMENTS = [
    "Chu ky live", "Gia moi nhat", "Tin hieu HOLD", "khong dat lenh",
    "lenh DEMO", "khuyen nghi cho xac nhan", "bi chan", "rui ro",
]


def _translated_lines(out):
    """Chi cac dong terminal dich bang term.*: bo dong `Signal:` gon
    (du lieu chien luoc chua dich, xem ghi chu dau file) — tien to
    cua no cung dich theo ngon ngu (Signal: / Tín hiệu:)."""
    return "\n".join(
        line for line in out.splitlines()
        if not line.startswith(("Signal:", "Tín hiệu:")))


# --- (a) Vong live: EN sach tieng Viet, VI co dau --------------------

def test_live_loop_en_output_has_no_vietnamese(monkeypatch, tmp_path,
                                               capsys):
    """EN: cac dong term.* toan tieng Anh — khong dau tieng Viet, khong
    manh tieng Viet khong dau."""
    _run_flat_loop(monkeypatch, tmp_path, "en")
    out = _translated_lines(capsys.readouterr().out)
    assert "=== Live cycle 1 — desk forex ===" in out
    assert "Latest price EURUSD: 103.2" in out
    assert "HOLD signal — no order placed." in out
    assert ("Cycle forex M15: 0 DEMO orders, 0 recommendations "
            "awaiting confirmation, 0 blocked, 0 errors.") in out
    assert not (set(out) & _VI_DIACRITICS), (
        "output EN lan dau tieng Viet")
    for frag in _VI_NODIACRITIC_FRAGMENTS:
        assert frag not in out, f"output EN lan manh tieng Viet: {frag}"


def test_live_loop_vi_output_has_diacritics(monkeypatch, tmp_path, capsys):
    """VI: cac dong term.* co dau day du."""
    _run_flat_loop(monkeypatch, tmp_path, "vi")
    out = _translated_lines(capsys.readouterr().out)
    assert "=== Chu kỳ live 1 — desk forex ===" in out
    assert "Giá mới nhất EURUSD: 103.2" in out
    assert "Tín hiệu HOLD — không đặt lệnh." in out
    assert ("Chu kỳ forex M15: 0 lệnh DEMO, 0 khuyến nghị chờ xác "
            "nhận, 0 bị chặn, 0 lỗi.") in out
    assert set(out) & _VI_DIACRITICS


# --- (c) Mac dinh vi / --lang ghi de ---------------------------------

def test_live_loop_defaults_to_english_without_language_key(
        monkeypatch, tmp_path, capsys):
    """Config khong co khoa `language` -> mac dinh en (quy tac 68)."""
    assert get_language({}) == "en"
    _run_flat_loop(monkeypatch, tmp_path, None)
    out = capsys.readouterr().out
    assert "=== Live cycle 1 — desk forex ===" in out
    assert "HOLD signal — no order placed." in out


def test_main_forces_english_even_with_vi_config_file(
        monkeypatch, tmp_path, capsys):
    """Quy tac 68: CLI LUON tieng Anh — config.yaml ghi language: vi
    hay gia tri la (fr) thi main() van ep ve en; co --lang da bi bo
    (go --lang thi argparse loi, exit 2)."""
    from diamondx10.__main__ import main

    monkeypatch.chdir(tmp_path)
    for value in ("vi", "fr"):
        (tmp_path / "config.yaml").write_text(f"language: {value}\n",
                                              encoding="utf-8")
        assert main(["telegram-test"]) == 1
        out = capsys.readouterr().out
        assert "Telegram is NOT READY" in out
        assert "CHƯA SẴN SÀNG" not in out
    with pytest.raises(SystemExit) as exc:
        main(["--lang", "en", "telegram-test"])
    assert exc.value.code == 2


# --- (b) Ma trang thai giong nhau o ca 2 ngon ngu --------------------

def _run_recommend(monkeypatch, log_path, language):
    import diamondx10.live as live_mod

    monkeypatch.setattr(live_mod, "is_engaged", lambda: False)
    cfg = load_config()
    cfg["language"] = language
    cfg["telegram"] = {"enabled": False}
    cfg["trading"] = {"require_confirmation": True}
    mt5 = _FakeMT5Live()
    feed = _FakeLiveFeed(_trend_bars(), latest=103.0, mt5=mt5)
    store = _FakePendingStore()
    before = len(_log_rows(log_path))
    result = process_symbol(
        cfg, "forex", "EURUSD", feed=feed, mt5=mt5,
        account=mt5.account_info(), server="Exness-MT5Trial7",
        manager="Yuling Pan", guard=_make_guard(), positions=[],
        volume=0.01, per_symbol_cap=2500.0, pending_store=store)
    # Chi cac dong log do CHINH lan chay nay ghi (2 lan chay dung
    # chung 1 file log trong test).
    return result, _log_rows(log_path)[before:]


def test_recommended_marker_identical_both_languages(
        monkeypatch, _tmp_decisions, capsys):
    """RECOMMENDED: status tra ve + dong log giong nhau o ca 2 ngon
    ngu; dong terminal dich theo ngon ngu (RECOMMENDED: / KHUYẾN
    NGHỊ:), so lieu / symbol / action giu nguyen."""
    log_path, _ = _tmp_decisions
    result_vi, rows_vi = _run_recommend(monkeypatch, log_path, "vi")
    out_vi = capsys.readouterr().out
    result_en, rows_en = _run_recommend(monkeypatch, log_path, "en")
    out_en = capsys.readouterr().out
    for result in (result_vi, result_en):
        assert result["status"] == "RECOMMENDED"
        assert result["action"] == "BUY"
    assert [r["action"] for r in rows_vi] == ["RECOMMENDED"]
    assert [r["action"] for r in rows_en] == ["RECOMMENDED"]
    assert "KHUYẾN NGHỊ: BUY EURUSD 0.01 lot @ 103.0" in out_vi
    assert "RECOMMENDED: BUY EURUSD 0.01 lot @ 103.0" in out_en


def test_blocked_kill_switch_marker_identical_both_languages(
        monkeypatch, _tmp_decisions, capsys):
    """BLOCKED-KILL-SWITCH: status tra ve + dong log giong nhau o ca
    2 ngon ngu; nhan terminal dich (CHẶN: / BLOCKED:)."""
    import diamondx10.live as live_mod

    log_path, _ = _tmp_decisions
    monkeypatch.setattr(live_mod, "is_engaged", lambda: True)
    for language, marker in (("vi", "CHẶN:"), ("en", "BLOCKED:")):
        cfg = load_config()
        cfg["language"] = language
        cfg["telegram"] = {"enabled": False}
        mt5 = _FakeMT5Live()
        feed = _FakeLiveFeed(_trend_bars(), latest=103.0, mt5=mt5)
        result = process_symbol(
            cfg, "forex", "EURUSD", feed=feed, mt5=mt5,
            account=mt5.account_info(), server="Exness-MT5Trial7",
            manager="Yuling Pan", guard=_make_guard(), positions=[],
            volume=0.01, per_symbol_cap=2500.0,
            pending_store=_FakePendingStore())
        assert result["status"] == "BLOCKED-KILL-SWITCH"
        assert marker in capsys.readouterr().out
    actions = [r["action"] for r in _log_rows(log_path)]
    assert actions == ["BLOCKED-KILL-SWITCH", "BLOCKED-KILL-SWITCH"]


def test_report_cli_english_only(monkeypatch, tmp_path, capsys):
    """Quy tac 68: bao cao ngay qua CLI `report` LUON tieng Anh, ke
    ca khi config.yaml ghi language: vi; ma BLOCKED-DAILY-LIMIT +
    so lieu dong/mo/chan giong nhau. Duong tieng Viet chi con khi
    goi build_report truc tiep voi language="vi" (kiem tra o duoi)."""
    from datetime import date

    from diamondx10.__main__ import main

    # build_report mac dinh lay ngay hom nay that — fixture phai dung
    # cung ngay thi tieu de + trades_today moi khop.
    today = date.today().isoformat()
    log_path = tmp_path / "decisions-log.csv"
    with open(log_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=decisions.HEADER)
        w.writeheader()
        w.writerows([
            {"date": today, "desk": "forex", "symbol": "EURUSD",
             "action": "BUY", "reason": "lenh 1",
             "manager": "Yuling Pan"},
            {"date": today, "desk": "crypto", "symbol": "BTCUSD",
             "action": "BLOCKED-DAILY-LIMIT",
             "reason": "da dat 1 lenh hom nay", "manager": "Rich"},
            {"date": today, "desk": "forex", "symbol": "EURUSD",
             "action": "CLOSE",
             "reason": "Dong BUY EURUSD @ 1.10 P&L 25.00 USD (TP)",
             "manager": "Yuling Pan"},
        ])
    state_path = tmp_path / "equity-state.json"
    state_path.write_text(json.dumps({
        "guard": {"fund_capital": 10000.0,
                  "desk_capitals": {"forex": 2500.0, "xauusd": 2500.0,
                                    "crypto": 2500.0,
                                    "us_securities": 2500.0},
                  "max_drawdown_pct": 10.0, "desk_warning_pct": 5.0,
                  "fund_curve": [10000.0, 10000.0],
                  "desk_curves": {"forex": [2500.0],
                                  "xauusd": [2500.0], "crypto": [2500.0],
                                  "us_securities": [2500.0]}},
        "positions": []}), encoding="utf-8")
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE", state_path)
    # So lieu CLOSE dem giong nhau o ca 2 ngon ngu (muc du lieu).
    assert build_report(dict(load_config(), language="vi"),
                        log_path=log_path, state_path=state_path,
                        today=today)["totals"]["closes"] == 1
    assert build_report(dict(load_config(), language="en"),
                        log_path=log_path, state_path=state_path,
                        today=today)["totals"]["closes"] == 1
    # CLI ep ve en ngay ca khi config.yaml ghi language: vi.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text("language: vi\n",
                                          encoding="utf-8")
    assert main(["report"]) is None
    out_en = capsys.readouterr().out
    assert f"DAILY REPORT {today}" in out_en
    assert "BÁO CÁO NGÀY" not in out_en
    assert "BLOCKED-DAILY-LIMIT" in out_en
    assert "Total: 1 orders placed, 1 orders closed, 1 times blocked." \
        in out_en


def test_testrun_markers_identical_both_languages(tmp_path, capsys):
    """test_run: PASS / FAIL / SKIP la ma cung, giong nhau o ca 2
    ngon ngu; chi dong 'Chi tiet loi:' / 'Error details:' la dich.
    Muc unit (khong chay lai e2e main() cua test_test_run.py)."""
    tr = _load_test_run()
    for lang, details in (("vi", "Chi tiết lỗi:"),
                          ("en", "Error details:")):
        path = tmp_path / f"t-{lang}.log"
        log = tr.DiagLogger(path, lang=lang)

        def _bad():
            raise ValueError("loi test")

        assert log.check("buoc ok", lambda: "xong") is True
        assert log.check("buoc fail", _bad) is False
        log.skip("buoc bo", "khong chay tren Linux")
        log.close()
        text = path.read_text(encoding="utf-8")
        assert "  PASS: xong" in text
        assert "  FAIL: ValueError: loi test" in text
        assert "  SKIP: khong chay tren Linux" in text
        assert details in text
    capsys.readouterr()  # DiagLogger in ca ra stdout


# --- (d) So khoa term.* that theo prefix ------------------------------
# Dem bang code tu STRINGS (khong phai uoc luong): worker 1 noi 103
# khoa moi la SAI — khoi live/cli/listener/muse cua worker 1 co 218
# khoa (37 + 111 + 17 + 53), worker 2 dung o so nay. Khoi
# quickstart/testrun/report cua worker 2 co 202 khoa (98 + 69 + 35).
# Tong term.* = 420 / ngon ngu; tong khoa = 509 / ngon ngu.
# v50 (muc 87 — A3): +1 khoa term.live.d1_missing -> live 46,
# term.* 464, tong khoa 555 / ngon ngu.
# v61 (muc 95 — chon broker): +7 khoa term.quickstart.* (chon
# terminal + funded) -> quickstart 115; +1 term.testrun
# .account_non_demo_accepted -> testrun 70; +1 term.live
# .non_demo_accepted -> live 47; term.* 473, tong khoa 564.
# v65 (muc 97 — reset state khi doi tai khoan): +1 term.live
# .account_state_reset -> live 48; term.* 474, tong khoa 565.
# v67 (muc 99 — quan ly danh muc): +1 term.live
# .portfolio_review_warn -> live 49; term.* 475, tong khoa 592
# (+13 khoa tg.portfolio*/tg.close_button/tg.keep_button + 13 khoa
# listener.position_*/listener.close_* ngoai nhom term.*).

EXPECTED_TERM_COUNTS = {
    "live": 50,
    "cli": 133,
    "listener": 23,
    "muse": 53,
    "quickstart": 121,
    "testrun": 70,
    "report": 35,
}


def test_term_key_counts_per_prefix():
    """Khoa so khoa term.* that theo prefix + tong khoa / ngon ngu."""
    for lang in ("vi", "en"):
        term_keys = [k for k in STRINGS[lang]
                     if k.startswith("term.")]
        assert len(term_keys) == 485, (
            f"{lang}: term.* = {len(term_keys)}, khong phai 485")
        assert len(STRINGS[lang]) == 602, (
            f"{lang}: tong khoa = {len(STRINGS[lang])}, "
            "khong phai 602")
        for prefix, expected in EXPECTED_TERM_COUNTS.items():
            got = len([k for k in term_keys
                       if k.startswith(f"term.{prefix}.")])
            assert got == expected, (
                f"{lang}: term.{prefix}.* = {got}, "
                f"khong phai {expected}")
    assert set(STRINGS["vi"]) == set(STRINGS["en"])


# --- (e) Gioi han da biet: payload chua dich -------------------------

def test_known_untranslated_payloads_documented(
        monkeypatch, tmp_path, capsys):
    """KHANG DINH hanh vi hien tai (gioi han da biet, quy tac 67):
    - Dong `Signal:` tu muc 102 (v70) chi la 1 dong gon (action +
      reason + tom tat pattern) — KHONG con in nguyen dict tin hieu,
      KHONG con chi tiet pattern bang tieng Viet khong dau o CA 2
      ngon ngu (pattern "detail" trong patterns.py khong bao gio len
      terminal nua, va cung KHONG nam trong result['reason'] nen KHONG
      bao gio len Telegram).
    - Ly do cung `Kill switch is on — no new orders` trong live.py da
      dich sang tieng Anh (muc 85, v47): dong EN khong con manh tieng
      Viet nao tu ly do chan.
    Sua chi tiet pattern can dich cac mo ta trong patterns.py — ngoai
    pham vi v47 (chi dich nhung gi cham toi Telegram); test nay de viec
    sua sau nhin thay duoc."""
    import diamondx10.live as live_mod

    _run_flat_loop(monkeypatch, tmp_path, "en")
    out_en = capsys.readouterr().out
    signal_en = [ln for ln in out_en.splitlines()
                 if ln.startswith(("Signal:", "Tín hiệu:"))]
    assert len(signal_en) == 1
    assert "khong mo lenh moi" not in signal_en[0]
    # Muc 102 (v70): khong dump dict, khong chi tiet pattern.
    assert "{" not in signal_en[0]
    assert "doji: gia mo va gia dong gan bang nhau" not in signal_en[0]
    assert "| patterns: " in signal_en[0]
    assert "(score " in signal_en[0]
    _run_flat_loop(monkeypatch, tmp_path, "vi")
    out_vi = capsys.readouterr().out
    signal_vi = [ln for ln in out_vi.splitlines()
                 if ln.startswith(("Signal:", "Tín hiệu:"))]
    assert "khong mo lenh moi" not in signal_vi[0]
    assert "{" not in signal_vi[0]
    assert "doji: gia mo va gia dong gan bang nhau" not in signal_vi[0]

    log_path = tmp_path / "decisions-log.csv"
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(live_mod, "is_engaged", lambda: True)
    cfg = load_config()
    cfg["language"] = "en"
    cfg["telegram"] = {"enabled": False}
    mt5 = _FakeMT5Live()
    feed = _FakeLiveFeed(_trend_bars(), latest=103.0, mt5=mt5)
    result = process_symbol(
        cfg, "forex", "EURUSD", feed=feed, mt5=mt5,
        account=mt5.account_info(), server="Exness-MT5Trial7",
        manager="Yuling Pan", guard=_make_guard(), positions=[],
        volume=0.01, per_symbol_cap=2500.0,
        pending_store=_FakePendingStore())
    assert result["status"] == "BLOCKED-KILL-SWITCH"
    out = capsys.readouterr().out
    blocked_en = [ln for ln in out.splitlines()
                  if ln.startswith("BLOCKED:")]
    assert len(blocked_en) == 1
    assert "Kill switch is on" in blocked_en[0]


# --- Loi Windows cp1252 (2026-11-29) ----------------------------------
# test_run buoc [7] chay `report` voi capture_output (pipe) — tren
# Windows, stdout cua tien trinh con lay ma hoa tu locale (cp1252),
# print('quỹ') crash UnicodeEncodeError vi 'ỹ' U+1EF9 khong co
# trong cp1252. Fix: ensure_utf8_output() ep stdout/stderr sang
# UTF-8 o dau main() + doc output tien trinh con bang UTF-8.


def test_ensure_utf8_output_reconfigures_cp1252_stream(monkeypatch):
    """Stream cp1252 + in 'ỹ' phai duoc ep sang UTF-8, khong crash."""
    from diamondx10.i18n import ensure_utf8_output

    buf = io.BytesIO()
    stream = io.TextIOWrapper(buf, encoding="cp1252", write_through=True)
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", stream)
    ensure_utf8_output()
    assert stream.encoding == "utf-8"
    stream.write("quỹ ỹ\n")
    stream.flush()
    assert buf.getvalue().decode("utf-8") == "quỹ ỹ\n"


def test_report_cli_survives_non_utf8_pipe(tmp_path):
    """`report` chay that voi stdout la pipe + locale khong phai
    UTF-8 (mo phong cp1252 Windows bang locale C): phai exit 0 va
    tra bao cao tieng Anh dang UTF-8 (quy tac 68), khong
    UnicodeEncodeError."""
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["PYTHONCOERCECLOCALE"] = "0"
    env["PYTHONUTF8"] = "0"
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    r = subprocess.run(
        [sys.executable, "-m", "diamondx10", "report"],
        cwd=tmp_path, env=env,
        capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert "DAILY REPORT" in r.stdout.decode("utf-8")
