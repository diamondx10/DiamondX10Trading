"""Test muc 99 (v67) — quan ly danh muc vi the mo.

Ghim block `portfolio:` trong config ship (config.example.yaml) +
tich hop chu ky live: review danh muc duoc goi sau moi chu ky (ghi
log PORTFOLIO-REVIEW + gui WATCH), loi review bi co lap khong lam
hong chu ky. Dung feed/MT5 gia nhu test_live.py.
"""
import csv
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from diamondx10 import decisions, live, portfolio_review
from diamondx10.config import load_config
from diamondx10.live import run_live_cycle
from diamondx10.portfolio_review import PendingCloseStore, portfolio_cfg

REPO_ROOT = Path(__file__).resolve().parents[1]


def _shipped_cfg():
    return load_config(str(REPO_ROOT / "config.example.yaml"))


# ---------------- ghim config ship ----------------

def test_shipped_portfolio_block():
    cfg = _shipped_cfg()
    block = cfg.get("portfolio")
    assert block == {"enabled": True, "close_on_ta_flip": True,
                     "close_on_fa_strong_opposite": True,
                     "watch_loss_r": 0.5, "watch_age_frac": 0.75,
                     "telegram_ttl_min": 15,
                     "contradiction_cycles": 2,
                     "daily_loss_escalate_usd": 350,
                     "daily_loss_close_all_usd": 425}
    assert portfolio_cfg(cfg) == {
        "enabled": True, "close_on_ta_flip": True,
        "close_on_fa_strong_opposite": True, "watch_loss_r": 0.5,
        "watch_age_frac": 0.75, "telegram_ttl_min": 15.0,
        "daily_loss_escalate_usd": 350.0,
        "daily_loss_close_all_usd": 425.0,
        "contradiction_cycles": 2}


def test_shipped_live_set_still_xauusd_only_ftmo1():
    # Muc 99 khong doi tap live / tham so FTMO1 (muc 98 giu nguyen).
    # Tu v77 (muc 108) rule ship la XA-AW1 (SMA 12/34).
    cfg = _shipped_cfg()
    # Muc 110 (v127): tap live them EURUSD/AUDUSD tham do; XA-AW1
    # va risk 1,5% cua XAUUSD giu nguyen.
    assert cfg["live"]["enabled_symbols"] == ["XAUUSD", "EURUSD", "AUDUSD"]
    assert cfg["capital"]["active_desks"] == ["xauusd", "forex"]
    params = cfg["strategy"]["per_symbol"]["XAUUSD"]
    assert params["sma_fast"] == 12 and params["sma_slow"] == 34
    assert params["adx_min"] == 35
    assert cfg["risk"]["per_symbol_pct"]["XAUUSD"] == 1.5


# ---------------- tich hop chu ky live ----------------

def flat_bars(n=60, close=103.2):
    return [{"time": 1700000000 + i * 900, "open": close,
             "high": close + 0.5, "low": close - 0.5, "close": close}
            for i in range(n)]


class FakeMT5Live:
    """MT5 gia cho live (nhu test_live.py) + positions_get tuy chinh."""

    TIMEFRAME_M15 = 15
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    TRADE_ACTION_DEAL = 1
    TRADE_RETCODE_DONE = 10009
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 1

    def __init__(self, positions=None, positions_error=None):
        self._positions = list(positions or [])
        self._positions_error = positions_error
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
        return SimpleNamespace(trade_mode=0, server="Exness-MT5Trial7",
                               demo=True, balance=10000.0)

    def history_deals_get(self, *args, **kwargs):
        return []

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent_orders.append(request)
        return SimpleNamespace(retcode=10009, order=777001,
                               comment="Done")

    def positions_get(self, symbol=None, ticket=None):
        if self._positions_error is not None:
            raise self._positions_error
        out = list(self._positions)
        if ticket is not None:
            out = [p for p in out if p.ticket == ticket]
        if symbol is not None:
            out = [p for p in out if p.symbol == symbol]
        return out

    def shutdown(self):
        return True


class FakeLiveFeed:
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


@pytest.fixture
def tmp_decisions(monkeypatch, tmp_path):
    # Test quickstart co the de lai DIAMONDX10_TEST_MODE=1 trong
    # os.environ (thu tu chay test thay doi la chu ky nay gui them
    # khuyen nghi TEST) — xoa de test tat dinh.
    monkeypatch.delenv("DIAMONDX10_TEST_MODE", raising=False)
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


def _cycle_cfg():
    cfg = load_config()
    cfg["language"] = "en"
    cfg["telegram"] = {"enabled": True, "chat_id": "1234567890",
                       "bot_token_env": "DIAMONDX10_TELEGRAM_TOKEN"}
    cfg["portfolio"] = {"enabled": True, "close_on_ta_flip": True,
                        "close_on_fa_strong_opposite": True,
                        "watch_loss_r": 0.5, "watch_age_frac": 0.75,
                        "telegram_ttl_min": 15,
                        "contradiction_cycles": 2,
                        "daily_loss_escalate_usd": 350,
                        "daily_loss_close_all_usd": 425}
    return cfg


def _eurusd_long_losing():
    # Long EURUSD 0.01 @ 1.10, SL 1.09: rui ro ke hoach
    # 0.01 USD * 0.01 lot * 100000 = 10 USD; lo -8 USD = -0.8R -> WATCH.
    return SimpleNamespace(
        ticket=777001, symbol="EURUSD", type=0, volume=0.01,
        price_open=1.10, price_current=1.095, sl=1.09, tp=1.13,
        profit=-8.0, time=1700000000)


def test_cycle_reviews_open_position_and_sends_watch(tmp_decisions,
                                                     tmp_path):
    log_path, _state = tmp_decisions
    cfg = _cycle_cfg()
    mt5 = FakeMT5Live(positions=[_eurusd_long_losing()])
    sent = []
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    closes = PendingCloseStore(path=tmp_path / "pending-closes.json")
    summary = run_live_cycle(
        cfg, "forex", symbols=["EURUSD"], feed_factory=lambda s: feed,
        telegram=sent.append, pending_close_store=closes,
        review_state_path=tmp_path / "portfolio-review-state.json",
        verdict_store=tmp_path / "no-verdicts.json")
    assert summary["errors"] == []
    assert summary["results"][0]["status"] == "HELD"
    rows = [r for r in _log_rows(log_path)
            if r["action"] == "PORTFOLIO-REVIEW"]
    assert len(rows) == 1
    assert "777001" in rows[0]["reason"]
    assert "WATCH" in rows[0]["reason"]
    assert len(sent) == 1
    assert "PORTFOLIO WATCH" in sent[0]
    # Watch khong tao khuyen nghi dong.
    assert closes.pending_for_ticket(777001) is None


def test_cycle_review_failure_isolated_from_cycle(tmp_decisions,
                                                  tmp_path):
    log_path, _state = tmp_decisions
    cfg = _cycle_cfg()
    # positions_get loi -> review no-op, chu ky van sach.
    mt5 = FakeMT5Live(positions_error=RuntimeError("positions loi"))
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    summary = run_live_cycle(
        cfg, "forex", symbols=["EURUSD"], feed_factory=lambda s: feed,
        verdict_store=tmp_path / "no-verdicts.json")
    assert summary["errors"] == []
    assert summary["results"][0]["status"] == "HELD"


def test_cycle_review_exception_never_breaks_cycle(tmp_decisions,
                                                   tmp_path,
                                                   monkeypatch):
    _log_path, _state = tmp_decisions
    cfg = _cycle_cfg()

    def boom(*args, **kwargs):
        raise RuntimeError("review hong")

    monkeypatch.setattr(portfolio_review, "run_portfolio_review", boom)
    mt5 = FakeMT5Live(positions=[_eurusd_long_losing()])
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    summary = run_live_cycle(
        cfg, "forex", symbols=["EURUSD"], feed_factory=lambda s: feed,
        verdict_store=tmp_path / "no-verdicts.json")
    assert summary["errors"] == []
    assert summary["results"][0]["status"] == "HELD"


def test_run_portfolio_review_glue_close_on_ta_flip(tmp_decisions,
                                                    tmp_path):
    # Diem dan live._run_portfolio_review: TA SELL cua chu ky + vi
    # the long. Muc 100: chu ky dau chi contradiction-WATCH; chu ky
    # thu 2 lien tuc moi tao khuyen nghi dong + gui tin kem ban phim.
    log_path, _state = tmp_decisions
    cfg = _cycle_cfg()
    mt5 = FakeMT5Live(positions=[_eurusd_long_losing()])
    feed = FakeLiveFeed(flat_bars(), latest=103.2, mt5=mt5)
    sent = []

    def send(text, reply_markup=None):
        sent.append((text, reply_markup))
        return True

    closes = PendingCloseStore(path=tmp_path / "pending-closes.json")
    result = {"status": "HELD", "action": "HOLD",
              "ta_sync": {"ta_signal": "SELL"}}

    def _glue():
        live._run_portfolio_review(
            cfg, "forex", "EURUSD", feed=feed, mt5=mt5, result=result,
            manager="Yuling Pan", telegram=send,
            verdict_store=tmp_path / "no-verdicts.json",
            close_store=closes,
            state_path=tmp_path / "portfolio-review-state.json")

    _glue()
    assert closes.pending_for_ticket(777001) is None
    assert len(sent) == 1
    assert "PORTFOLIO WATCH" in sent[0][0]
    assert sent[0][1] is None
    _glue()
    pending = closes.pending_for_ticket(777001)
    assert pending is not None
    assert pending["side"] == "BUY"
    assert pending["kinds"] == ["ta_flip"]
    assert len(sent) == 2
    text, markup = sent[1]
    assert "PORTFOLIO REVIEW" in text
    buttons = markup["inline_keyboard"][0]
    assert buttons[0]["callback_data"] == f"cls:{pending['id']}"
    assert buttons[1]["callback_data"] == f"keep:{pending['id']}"
    rows = [r for r in _log_rows(log_path)
            if r["action"] == "PORTFOLIO-REVIEW"]
    assert len(rows) == 2
    assert "WATCH" in rows[0]["reason"]
    assert "CLOSE" in rows[1]["reason"]
