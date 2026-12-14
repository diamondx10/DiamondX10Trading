"""Phase D decision-replay parity (VM-side proof).

Identical bar sequences run through three decision paths:

(a) native engine path — UtcNormalizingMT5 over a fake MT5 whose
    copy_rates returns SERVER-WALL epochs (FTMO EET/EEST), like
    the real Windows terminal;
(b) bridge path — MT5BridgeAdapter over the real rpyc whitelist
    bridge (phone-ta/bridge_server.py) with the same fake;
(c) the Dukascopy-validated backtest engine (_run_segment).

Assertions: (a) and (b) produce cycle-by-cycle identical TA
records (indicators, ta_signal + reason, D1/H1 context, status,
levels); live trades from (a)/(b) match backtest trades (entry
bar, direction, exit bar, exit price, exit cause, R multiple).
The fake broker fills at the signal-bar close and applies
intrabar SL/TP exactly like MT5 server-side stops, so any
residual difference is a decision divergence, not fill noise.

Live-only safety overlays that the backtest does not model (FA
gate sizing, fund daily-loss gate, drawdown guard) are set to
non-binding values in the replay config, and max open positions
is 1 (the backtest's one-position model; live default allows 2
per desk — an entry-multiplicity policy difference, documented
in rule 109, not a per-decision divergence).

Also covered: portfolio-review parity and rule-104 parity on
synthetic open positions, and a legacy-semantics quantification
(pre-Phase-D live: server-epoch bar times, 60-bar window,
forming H1 included, server-date D1) counting signal
divergences against the fixed path.
"""
import csv
import random
import socket
import sys
import threading
import time as time_mod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "phone-ta"))

import bridge_server  # noqa: E402
from diamondx10 import adoption as adoption_mod  # noqa: E402
from diamondx10 import decisions, killswitch  # noqa: E402
from diamondx10.backtest import _run_segment  # noqa: E402
from diamondx10.config import load_config  # noqa: E402
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter  # noqa: E402
from diamondx10.data.mt5_feed import MT5Feed  # noqa: E402
from diamondx10.data.mt5_time_wrapper import UtcNormalizingMT5  # noqa: E402
from diamondx10.data.server_time import utc_epoch_to_server_epoch  # noqa: E402
from diamondx10.live import process_symbol  # noqa: E402
from diamondx10.long_break_flat import run_long_break_flat  # noqa: E402
from diamondx10.multitimeframe import (  # noqa: E402
    D1QuantitiesIndex, D1RegimeIndex, resample_daily)
from diamondx10.portfolio_review import run_portfolio_review  # noqa: E402
from diamondx10.risk import DrawdownGuard  # noqa: E402
from diamondx10.strategies import build_strategy  # noqa: E402

SECRET = "phase-d-replay-secret"
WARMUP = 400


# ------------------------------------------------------------ data
def gen_dataset(seed=42):
    """Deterministic M15+H1 series: range, trends, range, trends.

    Weekday bars from Mon 2026-02-23 (crosses US DST 2026-03-08
    and EU DST 2026-03-29). H1 aggregated from M15 so the two
    timeframes are mutually consistent.
    """
    rng = random.Random(seed)
    regimes = [(500, 0.0, 0.55), (650, 0.24, 1.0), (650, -0.24, 1.0),
               (500, 0.0, 0.55), (650, 0.24, 1.0), (650, -0.24, 1.0)]
    closes = []
    price = 3800.0
    for n, drift, sigma in regimes:
        for _ in range(n):
            price += drift + rng.gauss(0, sigma)
            closes.append(price)
    bars = []
    t = datetime(2026, 2, 23, tzinfo=timezone.utc)
    prev = 3800.0
    for c in closes:
        while t.weekday() >= 5:
            t += timedelta(days=1)
        o = prev
        bars.append({
            "time": int(t.timestamp()), "open": o,
            "high": max(o, c) + abs(rng.gauss(0, 0.35)),
            "low": min(o, c) - abs(rng.gauss(0, 0.35)),
            "close": c, "volume": 10.0})
        prev = c
        t += timedelta(minutes=15)
    h1 = []
    for i in range(0, len(bars) - 3, 4):
        chunk = bars[i:i + 4]
        if chunk[0]["time"] % 3600 != 0:
            continue
        h1.append({"time": chunk[0]["time"], "open": chunk[0]["open"],
                   "high": max(b["high"] for b in chunk),
                   "low": min(b["low"] for b in chunk),
                   "close": chunk[-1]["close"], "volume": 40.0})
    return bars, h1


# ------------------------------------------------------- fake broker
class FakeBrokerMT5:
    """MT5-shaped fake serving server-wall epochs + broker fills.

    Bars come from the true-UTC dataset; every time leaving the
    fake is converted UTC->server (EET/EEST), every range arg is
    read as server wall — exactly the real terminal's contract.
    order_send fills at the request price; intrabar SL/TP are
    applied on advance_to() like server-side stops.
    """

    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_D1 = 16408
    TRADE_ACTION_DEAL = 1
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_DONE_PARTIAL = 10010
    ACCOUNT_TRADE_MODE_DEMO = 0
    ACCOUNT_TRADE_MODE_REAL = 2

    def __init__(self, m15, h1):
        self.m15 = m15
        self.h1 = h1
        self.cursor = 0
        self.positions = {}   # ticket -> dict
        self.deals = []       # closing + opening deal dicts
        self.closing = []     # (ticket, bar_index, price, kind)
        self._next_ticket = 1000
        self.sent = []

    # --- helpers
    def cursor_close_epoch(self):
        return self.m15[self.cursor]["time"] + 900

    def _srv(self, utc_epoch):
        return utc_epoch_to_server_epoch(int(utc_epoch))

    def _rate(self, bar, forming=False):
        return SimpleNamespace(
            time=self._srv(bar["time"]), open=bar["open"],
            high=bar["high"], low=bar["low"], close=bar["close"],
            tick_volume=10.0, spread=2, real_volume=0.0)

    def _h1_upto_cursor(self):
        """H1 series through the cursor bar (last hour may form)."""
        out = []
        bars = self.m15[:self.cursor + 1]
        for i in range(0, len(bars), 4):
            chunk = bars[i:i + 4]
            if chunk[0]["time"] % 3600 != 0:
                continue
            out.append({"time": chunk[0]["time"],
                        "open": chunk[0]["open"],
                        "high": max(b["high"] for b in chunk),
                        "low": min(b["low"] for b in chunk),
                        "close": chunk[-1]["close"]})
        return out

    def advance_to(self, index):
        self.cursor = index
        bar = self.m15[index]
        for ticket, pos in list(self.positions.items()):
            hit = None
            if pos["type"] == 0:  # BUY
                if pos["sl"] and bar["low"] <= pos["sl"]:
                    hit = (pos["sl"], "SL")
                elif pos["tp"] and bar["high"] >= pos["tp"]:
                    hit = (pos["tp"], "TP")
            else:
                if pos["sl"] and bar["high"] >= pos["sl"]:
                    hit = (pos["sl"], "SL")
                elif pos["tp"] and bar["low"] <= pos["tp"]:
                    hit = (pos["tp"], "TP")
            if hit:
                self._close(ticket, hit[0], hit[1], index)

    def _close(self, ticket, price, kind, bar_index):
        pos = self.positions.pop(ticket)
        direction = 1 if pos["type"] == 0 else -1
        profit = direction * (price - pos["price_open"]) \
            * pos["volume"] * 100.0
        self.deals.append({
            "ticket": ticket * 10 + 1, "order": ticket,
            "position_id": ticket, "symbol": "XAUUSD",
            "type": 1 - pos["type"], "entry": 1,
            "volume": pos["volume"], "price": price,
            "profit": profit, "swap": 0.0, "commission": 0.0,
            "time": self._srv(self.cursor_close_epoch()),
            "magic": 20261126})
        self.closing.append((ticket, bar_index, price, kind))

    # --- MT5 surface
    def initialize(self, *a, **k):
        return True

    def login(self, *a, **k):
        return True

    def shutdown(self):
        return True

    def last_error(self):
        return (0, "ok")

    def account_info(self):
        return SimpleNamespace(
            login=987654321, server="FTMO-Server", balance=10000.0,
            equity=10000.0, trade_mode=0, currency="USD")

    def terminal_info(self):
        return SimpleNamespace(trade_allowed=True, connected=True)

    def symbol_info(self, name):
        if name != "XAUUSD":
            return None
        return SimpleNamespace(name=name, digits=2, point=0.01,
                               trade_contract_size=100.0,
                               volume_min=0.01, volume_max=100.0,
                               volume_step=0.01)

    def symbol_select(self, name, enable):
        return True

    def symbol_info_tick(self, name):
        # Fresh vs the real clock (the market-closed gate reads
        # time.time()); price = cursor bar close.
        price = self.m15[self.cursor]["close"]
        return SimpleNamespace(
            bid=price, ask=price, last=price, volume=1.0,
            time=self._srv(int(time_mod.time())))

    def copy_rates_from_pos(self, symbol, tf, start_pos, count):
        if int(tf) == self.TIMEFRAME_H1:
            series = self._h1_upto_cursor()
            return [self._rate(b) for b in series[-int(count):]]
        end = self.cursor + 1  # exclusive index of last closed bar
        window = list(self.m15[max(0, end - int(count) + 1):end])
        if end < len(self.m15):
            nxt = self.m15[end]
            forming = dict(nxt)
            forming["close"] = window[-1]["close"] + 0.1
            forming["high"] = max(forming["open"], forming["close"]) + 0.2
            forming["low"] = min(forming["open"], forming["close"]) - 0.2
            window.append(forming)
        return [self._rate(b) for b in window[-int(count):]]

    def copy_rates_range(self, symbol, tf, date_from, date_to):
        def _srv_epoch(value):
            if hasattr(value, "timetuple"):
                import calendar
                return int(calendar.timegm(value.timetuple()))
            return int(value)

        lo, hi = _srv_epoch(date_from), _srv_epoch(date_to)
        if int(tf) == self.TIMEFRAME_H1:
            series = self._h1_upto_cursor()
        else:
            series = self.m15[:self.cursor + 1]
        return [self._rate(b) for b in series
                if lo <= self._srv(b["time"]) <= hi]

    def positions_get(self, *args, **kwargs):
        ticket = kwargs.get("ticket")
        out = []
        for t, pos in self.positions.items():
            if ticket is not None and int(ticket) != t:
                continue
            out.append(SimpleNamespace(
                ticket=t, symbol="XAUUSD", type=pos["type"],
                volume=pos["volume"], price_open=pos["price_open"],
                price_current=self.m15[self.cursor]["close"],
                sl=pos["sl"], tp=pos["tp"], profit=pos["profit"],
                time=pos["time"], magic=20261126, comment=""))
        return tuple(out)

    def history_deals_get(self, *args, **kwargs):
        position = kwargs.get("position")
        out = []
        for deal in self.deals:
            if position is not None \
                    and deal["position_id"] != int(position):
                continue
            out.append(SimpleNamespace(**deal))
        return tuple(out)

    def order_check(self, request):
        return SimpleNamespace(retcode=0)

    def order_send(self, request):
        self.sent.append(dict(request))
        if request.get("position"):
            ticket = int(request["position"])
            if ticket in self.positions:
                self._close(ticket, float(request["price"]),
                            "engine", self.cursor)
            return SimpleNamespace(
                retcode=10009, order=ticket, deal=ticket * 10 + 1,
                price=float(request["price"]),
                volume=float(request["volume"]), comment="Done")
        ticket = self._next_ticket
        self._next_ticket += 1
        self.positions[ticket] = {
            "type": int(request["type"]),
            "volume": float(request["volume"]),
            "price_open": float(request["price"]),
            "sl": float(request.get("sl") or 0.0),
            "tp": float(request.get("tp") or 0.0),
            "profit": 0.0,
            "time": self._srv(self.cursor_close_epoch())}
        self.deals.append({
            "ticket": ticket * 10, "order": ticket,
            "position_id": ticket, "symbol": "XAUUSD",
            "type": int(request["type"]), "entry": 0,
            "volume": float(request["volume"]),
            "price": float(request["price"]), "profit": 0.0,
            "swap": 0.0, "commission": 0.0,
            "time": self._srv(self.cursor_close_epoch()),
            "magic": 20261126})
        return SimpleNamespace(
            retcode=10009, order=ticket, deal=ticket * 10,
            price=float(request["price"]),
            volume=float(request["volume"]), comment="Done")


class ReplayFeed(MT5Feed):
    """MT5Feed with bars_for_days anchored at the replay cursor.

    Production bars_for_days anchors at real now (live cycles run
    at real now); replay cycles are historical, so the range end
    anchors at the fake's cursor close instead. Range/chunk logic
    itself is MT5Feed's, identical on both paths.
    """

    def bars_for_days(self, timeframe=None, days=30, end=None):
        end = datetime.fromtimestamp(
            self.mt5.cursor_close_epoch()
            if hasattr(self.mt5, "cursor_close_epoch")
            else self._fake.cursor_close_epoch(), tz=timezone.utc)
        return self.bars_range(timeframe, end - timedelta(days=int(days)),
                               end)


def _make_feed(mt5_obj, fake):
    feed = ReplayFeed("XAUUSD", mt5_module=mt5_obj)
    feed._fake = fake
    return feed


def _replay_cfg(tmp_path):
    cfg = load_config(str(REPO_ROOT / "config.example.yaml"))
    cfg["backtest"]["fee_pct"] = 0.0
    cfg["risk"]["fund_daily_loss_pct"] = 100.0
    cfg["risk"]["max_open_positions_fund"] = 1
    cfg["risk"]["max_open_positions_desk"] = 1
    cfg.setdefault("trading", {})["require_confirmation"] = False
    cfg.setdefault("ai", {})["models_dir"] = str(tmp_path / "no-models")
    return cfg


def _run_live_replay(mt5_obj, fake, cfg, tmp_path, monkeypatch,
                     log_name):
    log_path = tmp_path / log_name
    monkeypatch.setattr(decisions, "LOG", log_path)
    monkeypatch.setattr(decisions, "EQUITY_STATE",
                        tmp_path / f"{log_name}.state.json")
    monkeypatch.setattr(killswitch, "KILL_SWITCH_FILE",
                        tmp_path / "kill-switch.json")
    monkeypatch.setattr(adoption_mod, "ADOPTION_STATE",
                        tmp_path / "adoption-state.json")
    feed = _make_feed(mt5_obj, fake)
    guard = DrawdownGuard(10000.0, {"xauusd": 10000.0},
                          max_drawdown_pct=1000.0,
                          desk_warning_pct=1000.0)
    positions = []
    account = mt5_obj.account_info()
    records = []
    entries = {}
    for i in range(WARMUP, len(fake.m15)):
        fake.advance_to(i)
        cycle_now = datetime.fromtimestamp(
            fake.m15[i]["time"] + 900, tz=timezone.utc)
        result = process_symbol(
            cfg, "xauusd", "XAUUSD", feed=feed, mt5=mt5_obj,
            account=account, server="FTMO-Server", manager="Yumi",
            guard=guard, positions=positions, per_symbol_cap=10000.0,
            now=cycle_now,
            verdict_store=str(tmp_path / "verdicts.json"),
            recommend_only=False)
        ta = result.get("ta_sync") or {}
        ind = ta.get("indicators") or {}
        records.append((
            ta.get("stamp"), ta.get("ta_signal"), ta.get("ta_reason"),
            result.get("status"),
            None if ind.get("sma10") is None else round(ind["sma10"], 9),
            None if ind.get("sma30") is None else round(ind["sma30"], 9),
            None if ind.get("rsi") is None else round(ind["rsi"], 9),
            None if ind.get("adx") is None else round(ind["adx"], 9),
            None if ind.get("atr_pct") is None
            else round(ind["atr_pct"], 12),
            ind.get("h1_trend"), ind.get("d1_trend"),
            None if ind.get("d1_adx") is None else round(ind["d1_adx"], 9),
            result.get("volume"), result.get("sl"), result.get("tp"),
            result.get("price")))
        if result.get("status") == "TRADED":
            entries[result["order"]] = {
                "index": i, "time": fake.m15[i]["time"],
                "direction": result["action"],
                "entry": result["price"], "sl": result["sl"],
                "tp": result["tp"], "volume": result["volume"]}
    # Pair entries with fake closing deals; engine-close causes
    # (reversal/time_exit) come from the book CLOSE rows in the
    # decisions log, in chronological order.
    engine_causes = []
    if log_path.exists():
        with open(log_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                reason = row.get("reason") or ""
                if row.get("action") == "CLOSE" \
                        and reason.startswith("Dong "):
                    if "(time_exit)" in reason:
                        engine_causes.append("time_exit")
                    elif "(dao chieu)" in reason:
                        engine_causes.append("reversal")
    trades = []
    engine_idx = 0
    for ticket, bar_index, price, kind in fake.closing:
        entry = entries.get(ticket)
        if entry is None:
            continue
        cause = kind
        if kind == "engine":
            cause = engine_causes[engine_idx] \
                if engine_idx < len(engine_causes) else "reversal"
            engine_idx += 1
        direction = 1 if entry["direction"] == "BUY" else -1
        pnl = direction * (price - entry["entry"]) \
            * entry["volume"] * 100.0
        r_mult = pnl / (entry["volume"] * 100.0
                        * abs(entry["entry"] - entry["sl"]))
        trades.append({
            "entry_index": entry["index"], "entry_time": entry["time"],
            "direction": entry["direction"], "entry": entry["entry"],
            "exit_index": bar_index,
            "exit_time": fake.m15[bar_index]["time"],
            "exit": price, "cause": cause, "r": r_mult, "pnl": pnl})
    trades.sort(key=lambda t: t["entry_index"])
    return records, trades


@pytest.fixture(scope="module")
def dataset():
    return gen_dataset()


@pytest.fixture(scope="module")
def bridge_server_handle(dataset):
    m15, h1 = dataset
    fake = FakeBrokerMT5(m15, h1)
    server = bridge_server.make_server(mt5_module=fake, secret=SECRET,
                                       port=0)
    thread = threading.Thread(target=server.start, daemon=True)
    thread.start()
    deadline = time_mod.time() + 5
    while time_mod.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", server.port),
                                          timeout=0.2):
                break
        except OSError:
            time_mod.sleep(0.05)
    yield fake, server.port
    server.close()


def test_replay_native_bridge_backtest_parity(dataset,
                                              bridge_server_handle,
                                              tmp_path, monkeypatch):
    m15, h1 = dataset
    cfg = _replay_cfg(tmp_path)

    # (a) native path
    fake_native = FakeBrokerMT5(m15, h1)
    native = UtcNormalizingMT5(fake_native)
    records_native, trades_native = _run_live_replay(
        native, fake_native, cfg, tmp_path, monkeypatch, "native.csv")

    # (b) bridge path (fresh fake behind the real rpyc bridge)
    fake_bridge, port = bridge_server_handle
    fake_bridge.__init__(m15, h1)  # reset state
    adapter = MT5BridgeAdapter(port=port, secret=SECRET)
    try:
        records_bridge, trades_bridge = _run_live_replay(
            adapter, fake_bridge, cfg, tmp_path, monkeypatch,
            "bridge.csv")
    finally:
        adapter.shutdown()

    # Cycle-by-cycle identical decisions.
    assert len(records_native) == len(records_bridge)
    mismatches = [(i, a, b) for i, (a, b) in enumerate(
        zip(records_native, records_bridge)) if a != b]
    assert mismatches == [], mismatches[:5]
    assert trades_native == trades_bridge

    # (c) backtest engine on the same bars.
    daily = resample_daily(h1)
    d1idx = {"regimes": {20: D1RegimeIndex(daily, 20)},
             "quant": D1QuantitiesIndex(daily)}
    strat = build_strategy("xauusd", symbol="XAUUSD", cfg=cfg)
    res = _run_segment(
        strat, m15, symbol="XAUUSD", capital=10000.0, risk_pct=1.5,
        contract_size=100, fee_pct=0.0, slippage_pct=0.0, cfg=cfg,
        desk="xauusd", trend_bars=h1, d1_indexes=d1idx)
    bt_trades = [t for t in res["trades"]
                 if t["entry_index"] >= WARMUP]
    assert len(bt_trades) >= 8
    assert len(trades_native) == len(bt_trades), (
        trades_native, bt_trades)
    cause_map = {"SL": "SL", "TP": "TP", "reversal": "reversal",
                 "time_exit": "time_exit"}
    for live_trade, bt in zip(trades_native, bt_trades):
        assert live_trade["entry_time"] == bt["entry_time"]
        assert live_trade["direction"] == bt["direction"]
        assert live_trade["exit_time"] == bt["exit_time"]
        assert live_trade["exit"] == pytest.approx(bt["exit"], abs=1e-9)
        assert live_trade["cause"] == cause_map[bt["exit_reason"]]
        bt_r = bt["pnl"] / (bt["units"]
                            * abs(bt["entry"] - bt["sl_initial"]))
        assert live_trade["r"] == pytest.approx(bt_r, abs=1e-6)
    causes = {t["cause"] for t in trades_native}
    assert {"SL", "TP", "time_exit"} <= causes


# ------------------------------------------- review + rule 104 parity
def _review_fake(dataset, opened_hours_ago=30):
    m15, h1 = dataset
    fake = FakeBrokerMT5(m15, h1)
    fake.cursor = 1000
    opened_utc = fake.m15[1000]["time"] - opened_hours_ago * 3600
    fake.positions[555] = {
        "type": 0, "volume": 0.02, "price_open": 3800.0,
        "sl": 3790.0, "tp": 3830.0, "profit": -80.0,
        "time": fake._srv(opened_utc)}
    return fake


def _review_decisions(mt5_obj, cfg, tmp_path, tag, now_epoch):
    now = datetime.fromtimestamp(now_epoch, tz=timezone.utc)
    store = _ListCloseStore()
    decisions_out = []
    for _ in range(2):  # contradiction persistence: 2 cycles
        out = run_portfolio_review(
            cfg, "xauusd", "XAUUSD", mt5=mt5_obj, ta_signal="SELL",
            manager="Yumi", now=now, close_store=store,
            state_path=str(tmp_path / f"review-{tag}.json"),
            send=None, max_hold_bars=72, bar_minutes=15,
            contract_size=100, realized_today=0.0,
            log_fn=lambda *a, **k: None)
        decisions_out.append([
            (d.get("ticket"), d.get("action"),
             None if d.get("age_frac") is None
             else round(d["age_frac"], 9),
             None if d.get("pnl_r") is None else round(d["pnl_r"], 9),
             tuple(sorted(c.get("kind") for c in
                          (d.get("contradictions") or ()))))
            for d in out])
    return decisions_out, store.created


class _ListCloseStore:
    def __init__(self):
        self.created = []

    def pending_for_ticket(self, ticket, now=None):
        return None

    def create(self, record, ttl_min=15):
        self.created.append(record)
        return f"close-{len(self.created)}"


def test_review_parity_native_bridge(dataset, bridge_server_handle,
                                     tmp_path):
    cfg = _replay_cfg(tmp_path)
    now_epoch = dataset[0][1000]["time"] + 900

    fake_native = _review_fake(dataset)
    native = UtcNormalizingMT5(fake_native)
    dec_native, created_native = _review_decisions(
        native, cfg, tmp_path, "native", now_epoch)

    fake_bridge, port = bridge_server_handle
    fake_bridge.__init__(*dataset)
    fake_bridge.cursor = 1000
    opened_utc = dataset[0][1000]["time"] - 30 * 3600
    fake_bridge.positions[555] = {
        "type": 0, "volume": 0.02, "price_open": 3800.0,
        "sl": 3790.0, "tp": 3830.0, "profit": -80.0,
        "time": fake_bridge._srv(opened_utc)}
    adapter = MT5BridgeAdapter(port=port, secret=SECRET)
    try:
        dec_bridge, created_bridge = _review_decisions(
            adapter, cfg, tmp_path, "bridge", now_epoch)
    finally:
        adapter.shutdown()

    assert dec_native == dec_bridge
    # Age derives from the converted opened_epoch: opened 30h
    # before bar 1000, reviewed at bar 1000's close (+900s) ->
    # 30.25h of a 72-bar (18h) max hold -> age_frac > 1 -> watch
    # by age; the SELL contradiction persists 2 cycles ->
    # close-early created.
    assert dec_native[0][0][2] == pytest.approx(
        (30 * 3600 + 900) / (72 * 900), abs=1e-6)
    assert len(created_native) == len(created_bridge) >= 1


def test_rule104_parity_native_bridge(dataset, bridge_server_handle,
                                      tmp_path, monkeypatch):
    cfg = _replay_cfg(tmp_path)
    monkeypatch.setattr(decisions, "LOG", tmp_path / "rule104.csv")
    monkeypatch.setattr(killswitch, "KILL_SWITCH_FILE",
                        tmp_path / "kill-switch.json")
    # Friday 2026-12-18 16:50 ET = 21:50 UTC: inside the weekly
    # long-break flat window (16:45-17:00 ET).
    now = datetime(2026, 12, 18, 21, 50, tzinfo=timezone.utc)
    results = {}
    for tag, make in (
            ("native", lambda f: UtcNormalizingMT5(f)),
            ("bridge", None)):
        fake = FakeBrokerMT5(*dataset)
        fake.cursor = 1000
        fake.positions[777] = {
            "type": 0, "volume": 0.02, "price_open": 3800.0,
            "sl": 3790.0, "tp": 3830.0, "profit": 5.0,
            "time": fake._srv(dataset[0][1000]["time"])}
        if tag == "bridge":
            fake_b, port = bridge_server_handle
            fake_b.__init__(*dataset)
            fake_b.cursor = 1000
            fake_b.positions[777] = dict(fake.positions[777])
            mt5_obj = MT5BridgeAdapter(port=port, secret=SECRET)
            fake = fake_b
        else:
            mt5_obj = make(fake)
        try:
            out = run_long_break_flat(
                cfg, "xauusd", "XAUUSD", mt5=mt5_obj, manager="Yumi",
                now=now, send=None,
                account_info=mt5_obj.account_info(),
                server="FTMO-Server", log_fn=lambda *a, **k: None)
        finally:
            if tag == "bridge":
                mt5_obj.shutdown()
        results[tag] = [(o.get("ticket"), o.get("status"))
                        for o in out]
        assert 777 not in fake.positions  # closed on the broker
    assert results["native"] == results["bridge"]
    assert results["native"] and results["native"][0][1] == "CLOSED"


# -------------------------------------- legacy divergence quantification
def test_legacy_semantics_diverge_from_fixed(dataset, tmp_path):
    """Pre-Phase-D live semantics vs fixed semantics, signal level.

    Legacy = 60-bar window, server-epoch bar times into the
    awake gate, H1 window including the forming H1 bar's final
    close, D1 from server-date daily bars. Fixed = 300-bar
    window, true-UTC times, closed-H1 window, UTC-date D1.
    Counts printed for the Phase D report; assertion: legacy
    diverges (the bug was real), fixed matches backtest windows.
    """
    from diamondx10.signals import generate_signals

    m15, h1 = dataset
    cfg = _replay_cfg(tmp_path)

    def _server_bars(bars):
        return [dict(b, time=utc_epoch_to_server_epoch(b["time"]))
                for b in bars]

    m15_srv = _server_bars(m15)
    h1_srv = _server_bars(h1)
    daily_utc = resample_daily(h1)
    # Server-date daily bars: group H1 by server-wall date.
    daily_srv = []
    by_day = {}
    for b in h1_srv:
        day = datetime.fromtimestamp(b["time"],
                                     tz=timezone.utc).date()
        cur = by_day.setdefault(day, dict(b))
        cur["high"] = max(cur["high"], b["high"])
        cur["low"] = min(cur["low"], b["low"])
        cur["close"] = b["close"]
    daily_srv = [by_day[d] for d in sorted(by_day)]

    def _d1(daily, epoch):
        quant = D1QuantitiesIndex(daily)
        regimes = {20: D1RegimeIndex(daily, 20).state_at(epoch)}
        return regimes, quant.adx_at(epoch), quant.persist_at(epoch)

    from diamondx10.multitimeframe import compute_htf_trend

    diffs = 0
    gate_only_diffs = 0
    total = 0
    for i in range(WARMUP, len(m15)):
        bar = m15[i]
        # Fixed path windows.
        window = m15[max(0, i - 299):i + 1]
        h1_closed = [b for b in h1
                     if b["time"] + 3600 <= bar["time"] + 900][-60:]
        trend = compute_htf_trend(h1_closed, cfg, timeframe="H1",
                                  desk="xauusd", symbol="XAUUSD")
        regimes, d1_adx, d1_persist = _d1(daily_utc, bar["time"])
        fixed = generate_signals(
            "xauusd", window, symbol="XAUUSD", cfg=cfg,
            htf_trend=trend, d1_regimes=regimes, d1_adx=d1_adx,
            d1_persist=d1_persist)
        # Legacy path windows.
        window60 = m15_srv[max(0, i - 59):i + 1]
        h1_legacy = [b for b in h1_srv
                     if b["time"] <= m15_srv[i]["time"]][-60:]
        trend_l = compute_htf_trend(h1_legacy, cfg, timeframe="H1",
                                    desk="xauusd", symbol="XAUUSD")
        regimes_l, d1_adx_l, d1_persist_l = _d1(
            daily_srv, m15_srv[i]["time"])
        legacy = generate_signals(
            "xauusd", window60, symbol="XAUUSD", cfg=cfg,
            htf_trend=trend_l, d1_regimes=regimes_l,
            d1_adx=d1_adx_l, d1_persist=d1_persist_l)
        total += 1
        if fixed["action"] != legacy["action"]:
            diffs += 1
        # Gate-only: same fixed windows, server-epoch bar time.
        window_srv = [dict(b) for b in window]
        window_srv[-1] = dict(window[-1],
                              time=utc_epoch_to_server_epoch(
                                  bar["time"]))
        gate_only = generate_signals(
            "xauusd", window_srv, symbol="XAUUSD", cfg=cfg,
            htf_trend=trend, d1_regimes=regimes, d1_adx=d1_adx,
            d1_persist=d1_persist)
        if fixed["action"] != gate_only["action"]:
            gate_only_diffs += 1
    print(f"legacy divergences: {diffs}/{total} cycles; "
          f"awake-gate-only: {gate_only_diffs}/{total}")
    assert diffs > 0
    assert gate_only_diffs > 0
