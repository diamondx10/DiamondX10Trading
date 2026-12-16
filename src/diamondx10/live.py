"""Vong lap live (Phase D): 1 chu ky M15 -> xu ly tung symbol -> canh bao Telegram.

Luan chay:
  run_live_cycle() — 1 chu ky: voi moi symbol, mo MT5Feed (60 nen M15),
  goi process_symbol() (dung trinh tu gate nhu lenh mt5-trade), luu state
  sau moi symbol, gui canh bao Telegram khi co tin hieu / lenh / bi chan.
  run_live_loop() — lap chu ky, ngu toi bien nen M15 tiep theo.

Quy tac giu nguyen (khong doi): demo-only tuyet doi (moi duong dat lenh
qua place_demo_order co chan demo-only + margin check), drawdown quy 10% + canh bao desk 5%, no-trade windows,
crypto cap USD, MT5 cho tat ca (khong Binance). Loi 1 symbol khong crash
ca chu ky; loi lay feed thi ghi log + bo qua symbol/chu ky do.
"""
import math
import time
from datetime import datetime, timezone

from . import audit as audit_mod
from . import long_break_flat
from . import outcomes as outcomes_mod
from . import portfolio_review
from . import ta_raw_post
from . import ta_sync
from . import telegram as telegram_mod
from .ai import live_hook as ai_hook
from .data.providers import build_feed
from .decisions import (
    backup_equity_state,
    load_equity_state,
    log_decision,
    save_equity_state,
)
from .execution import (
    CONTRACT_SIZES,
    account_gate,
    account_is_demo,
    active_broker_id,
    check_margin,
    place_demo_order,
    position_size_lots,
)
from . import adoption as adoption_mod
from .killswitch import is_engaged, status as kill_switch_status
from .node_guard import build_node_guard, set_active_guard, wait_for_active
from .observe import log_would_be, observe_banner, observe_enabled
from .i18n import term, tprint
from .multitimeframe import (D1QuantitiesIndex, compute_htf_trend,
                             d1_regimes_for_periods, peer_symbols_for,
                             resample_daily, resolve_timeframes,
                             trend_enabled_for)
from .portfolio import Portfolio
from .positions import new_position, realize_deals, reconcile_positions
from .risk import (
    DrawdownGuard,
    check_fund_limits,
    in_no_trade_window,
    today_pnl_from_log,
)
from .signals import format_signal_line, generate_signals
from .strategies import build_strategy, build_strategies
from .synthesis import (
    _verdict_age_hours,
    load_verdict,
    load_verdict_for_symbol,
    synthesize,
)

# Khung nen ho tro (giong __main__.SUPPORTED_TIMEFRAMES).
SUPPORTED_TIMEFRAMES = {"M1", "M5", "M15", "H1", "D1"}
DEFAULT_LIVE = {"timeframe": "M15", "interval_min": 15}
# Phase D parity: cua so M15 live = 300 bar (truoc: 60). SMA/RSI/
# ATR cua so xac dinh, nhung ADX dung EWM adjust=True (models.
# quant) — cat ngan 60 bar lam ADX lech ~1% trong so duoi so voi
# backtest chay toan bo lich su, du de dao cong ADX>=35 o bien.
# 300 bar (trong so duoi (13/14)^300 ~ 3e-10) khop backtest den
# muc khong do duoc; phone TA cung lay 300 M15.
DEFAULT_BARS = 300

# Thi truong coi nhu DONG neu khong co tick moi nao trong 30 phut
# (2 nen M15): cuoi tuan / ngay le / feed dung. Kiem tra bang tuoi
# cua tick moi nhat (symbol_info_tick().time, epoch UTC) — khong
# dung bang lich co dinh vi moi symbol co gio rieng (crypto chay
# 24/7, chung khoan My chi mo phien New York, forex nghi cuoi tuan).
MARKET_CLOSED_TICK_STALE_SECONDS = 1800


def _recommend_mode(cfg, recommend_only=False):
    """True khi che do khuyen nghi (cho xac nhan) dang bat.

    Bat khi config trading.require_confirmation = true HOAC khi lan chay
    truyen recommend_only=True (co `live --recommend-only` /
    `mt5-trade --recommend-only`). recommend_only=False khong tat che
    do da bat trong config — no chi ep BAT khi True.
    """
    if recommend_only:
        return True
    return bool(((cfg or {}).get("trading") or {}).get(
        "require_confirmation", False))


def _ai_fields(sig):
    """Cac khoa AI gan vao ket qua live (chi khi co du doan).

    Du doan AI la boi canh — ket qua TRADED/RECOMMENDED mang theo
    de Telegram/outcomes thay; khong co AI thi dict rong (ket qua
    giu nguyen nhu cu).
    """
    if not isinstance(sig, dict) or sig.get("ai_win_prob") is None:
        return {}
    return {"ai_win_prob": sig.get("ai_win_prob"),
            "ai_probs": sig.get("ai_probs"),
            "ai_model_version": sig.get("ai_model_version")}


def _log_outcome(result, sig, cfg, desk, symbol, outcome_store=None):
    """Ghi 1 ban ghi outcome cho tin hieu TRADED/RECOMMENDED.

    Goi TRUOC khi tra ket qua ve cho run_live_cycle (noi gui canh bao
    Telegram sau) — log-first. KHONG BAO GIO raise: loi ghi log chi
    canh bao trong outcomes, vong live chay tiep.
    outcome_store: duong dan file JSONL (de test); None thi dung
    decisions/signal-outcomes.jsonl mac dinh.
    """
    try:
        record = outcomes_mod.build_record(result, sig, cfg, desk, symbol)
        outcomes_mod.log_signal(outcome_store, record)
    except Exception as exc:  # noqa: BLE001 — ghi log khong duoc crash live
        tprint("term.live.outcome_write_warn", cfg, symbol=symbol, exc=exc)


def _pending_store(pending_store=None):
    """PendingOrderStore dung cho che do khuyen nghi.

    pending_store truyen vao (de test) duoc dung luon; khong truyen thi
    tao PendingOrderStore() theo duong dan mac dinh
    (decisions/pending-orders.json).
    """
    if pending_store is not None:
        return pending_store
    from .pending import PendingOrderStore
    return PendingOrderStore()


def _pending_ttl_min(cfg):
    """TTL lenh cho (phut) tu config telegram.pending_order_ttl_min."""
    try:
        return float(((cfg or {}).get("telegram") or {}).get(
            "pending_order_ttl_min") or 15)
    except (TypeError, ValueError):
        return 15.0


def split_desk_capital(desk_cap, n_symbols):
    """Chia von desk deu cho n symbol; moi symbol chi dung 1 phan von
    de tinh size, tranh dat qua tay khi nhieu symbol cung co tin hieu."""
    if n_symbols <= 0:
        return 0.0
    return desk_cap / n_symbols


def _fixed_lot_for(cfg, symbol):
    """Lot co dinh cua tang tham do (muc 110): risk.fixed_lot
    {symbol: lot}. Tra float > 0 hoac None (symbol thuong)."""
    table = ((cfg or {}).get("risk") or {}).get("fixed_lot") or {}
    if not isinstance(table, dict):
        return None
    try:
        lot = float(table.get(symbol))
    except (TypeError, ValueError):
        return None
    return lot if lot > 0 else None


def _probe_cfg(cfg):
    return ((cfg or {}).get("risk") or {}).get("probe") or {}


_PROBE_CURRENCIES = {
    "EURUSD": ("EUR", "USD"), "AUDUSD": ("AUD", "USD"),
    "USDJPY": ("USD", "JPY"), "EURGBP": ("EUR", "GBP"),
    "GBPUSD": ("GBP", "USD"),
}


def _probe_event_blackout(cfg, symbol, now):
    """Blackout su kien cho tang tham do (muc 110): chan lenh moi
    trong +-event_blackout_min phut quanh su kien impact trung
    binh/cao cua cac dong tien lien quan, doc tu file JSON
    risk.probe.event_blackout_file (events-probe.json do VM cap
    nhat hang tuan). Tra ten su kien neu bi chan, None neu khong.
    Thieu file / loi doc -> None (fail-open, lenh tham do rui ro
    ~1-2 USD; loi duoc ghi log o nguoi goi neu can)."""
    import json as _json
    from pathlib import Path as _Path
    pcfg = _probe_cfg(cfg)
    path = pcfg.get("event_blackout_file")
    if not path:
        return None
    minutes = float(pcfg.get("event_blackout_min", 30))
    currencies = _PROBE_CURRENCIES.get(symbol, ())
    if not currencies:
        return None
    try:
        events = _json.loads(_Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — fail-open co chu dich
        return None
    now_epoch = now.timestamp()
    for ev in events if isinstance(events, list) else []:
        if not isinstance(ev, dict):
            continue
        if str(ev.get("impact") or "").lower() not in ("medium", "high"):
            continue
        if str(ev.get("currency") or "").upper() not in currencies:
            continue
        try:
            ev_epoch = float(ev.get("epoch_utc"))
        except (TypeError, ValueError):
            continue
        if abs(now_epoch - ev_epoch) <= minutes * 60:
            return str(ev.get("event") or "event")
    return None


def _probe_intraday_block(cfg, symbol, now):
    """Cong trong-ngay cua tang tham do (muc 110, Phu chot
    2026-12-16): TP/SL phai phan giai trong ngay giao dich —
    chan lenh moi neu cua so giu toi da (max_hold_bars x 15
    phut) vuot qua moc phang trong ngay risk.probe.
    intraday_flat_sgt ("HH:MM" gio Singapore, mac dinh tat neu
    khong khai). Moc 05:45 SGT dung truoc rollover ngay FTMO ca
    hai mua (07:00 SGT dong / 06:00 SGT he). Tra reason neu
    chan, None neu qua."""
    pcfg = _probe_cfg(cfg)
    flat = pcfg.get("intraday_flat_sgt")
    if not flat:
        return None
    try:
        hh, mm = (int(x) for x in str(flat).split(":"))
    except (TypeError, ValueError):
        return None
    per_symbol = ((cfg or {}).get("strategy") or {}).get(
        "per_symbol") or {}
    try:
        max_hold = int((per_symbol.get(symbol) or {}).get(
            "max_hold_bars", 24))
    except (TypeError, ValueError):
        max_hold = 24
    from datetime import timedelta as _td
    from zoneinfo import ZoneInfo as _ZI
    sgt = _ZI("Asia/Singapore")
    now_sgt = now.astimezone(sgt)
    cutoff = now_sgt.replace(hour=hh, minute=mm, second=0,
                              microsecond=0)
    if cutoff <= now_sgt:
        cutoff += _td(days=1)
    exit_by = now_sgt + _td(minutes=max_hold * 15)
    if exit_by > cutoff:
        return (f"Probe tier: {symbol} max-hold window would "
                f"cross the {flat} SGT intraday flat — entries "
                "resolve within the trading day")
    return None


def _probe_guard(cfg, mt5, symbol, now):
    """Cong rieng cua tang tham do (muc 110), chi cho symbol
    fixed_lot: toi da 1 vi the mo/symbol, toi da
    max_trades_per_day lenh vao/ngay (UTC), cooldown sau deal
    gan nhat, blackout su kien, tran lo ngay gop
    daily_loss_cap_usd (Phu chot 2026-12-16: lo duoi 10 USD la
    gioi han), cong trong-ngay. Tra (action, reason) neu chan,
    None neu qua. Loi doc MT5 -> fail-open (ghi chu trong
    reason cua log o nguoi goi khong can — rui ro tham do nho)."""
    pcfg = _probe_cfg(cfg)
    max_day = int(pcfg.get("max_trades_per_day", 4))
    cooldown_min = float(pcfg.get("cooldown_min", 60))
    loss_cap = pcfg.get("daily_loss_cap_usd")
    probe_symbols = set(
        (((cfg or {}).get("risk") or {}).get("fixed_lot")
         or {}).keys())
    try:
        raws = mt5.positions_get(symbol=symbol) \
            if hasattr(mt5, "positions_get") else []
        for raw in raws or []:
            sym = raw.get("symbol") if isinstance(raw, dict) \
                else getattr(raw, "symbol", None)
            if sym == symbol:
                return ("BLOCKED-PROBE-OPEN",
                        f"Probe tier: {symbol} already has an open "
                        "position — one at a time")
    except Exception:  # noqa: BLE001 — fail-open
        pass
    try:
        day_start = now.replace(hour=0, minute=0, second=0,
                                microsecond=0)
        deals = mt5.history_deals_get(day_start, now) \
            if hasattr(mt5, "history_deals_get") else []
        entries = 0
        last_deal = None
        realized = 0.0
        for d in deals or []:
            get = (lambda k: d.get(k)) if isinstance(d, dict) \
                else (lambda k: getattr(d, k, None))
            dsym = get("symbol")
            if dsym in probe_symbols and int(get("entry") or 0) == 1:
                # DEAL_ENTRY_OUT: P&L da chot cua tang tham do
                # (gop moi symbol fixed_lot) cho tran lo ngay.
                for k in ("profit", "swap", "commission"):
                    try:
                        realized += float(get(k) or 0)
                    except (TypeError, ValueError):
                        pass
            if dsym != symbol:
                continue
            t = get("time")
            if t is not None:
                last_deal = max(last_deal or 0, float(t))
            if int(get("entry") or 0) == 0:  # DEAL_ENTRY_IN
                entries += 1
        if loss_cap is not None and realized <= -float(loss_cap):
            return ("BLOCKED-PROBE-LOSS-CAP",
                    f"Probe tier: realized probe P&L today "
                    f"{realized:.2f} USD hit the "
                    f"-{float(loss_cap):.0f} USD daily loss limit "
                    "— no new probe entries today")
        if entries >= max_day:
            return ("BLOCKED-PROBE-DAILY-CAP",
                    f"Probe tier: {symbol} already entered {entries} "
                    f"trades today (cap {max_day})")
        if last_deal and (now.timestamp() - last_deal) < cooldown_min * 60:
            return ("BLOCKED-PROBE-COOLDOWN",
                    f"Probe tier: {symbol} last deal "
                    f"{int((now.timestamp() - last_deal) // 60)} min "
                    f"ago — cooldown {int(cooldown_min)} min")
    except Exception:  # noqa: BLE001 — fail-open
        pass
    event = _probe_event_blackout(cfg, symbol, now)
    if event:
        return ("BLOCKED-PROBE-EVENT",
                f"Probe tier: event blackout around {event}")
    intraday = _probe_intraday_block(cfg, symbol, now)
    if intraday:
        return ("BLOCKED-PROBE-INTRADAY", intraday)
    return None


def risk_pct_for_symbol(cfg, symbol):
    """% rui ro moi lenh cho 1 symbol: lay trong bang per_symbol_pct neu co,
    khong thi dung muc chung max_risk_per_trade_pct."""
    risk_cfg = (cfg or {}).get("risk") or {}
    table = risk_cfg.get("per_symbol_pct") or {}
    if symbol in table:
        return float(table[symbol])
    return float(risk_cfg.get("max_risk_per_trade_pct", 1.0))


# --- Von live theo so du demo (muc 75 — Phu chot phuong an A 2026-12-03,
# dinh chinh 2026-12-03: chi co 1 desk xauusd chay live) ---
# Live tinh size theo SO DU DEMO MT5 that (account_info().balance)
# chia deu cho cac desk DANG CHAY LIVE (capital.active_desks), thay cho
# von mo phong 10.000 USD (2.500/desk) trong fund.desks. Hien chi co
# desk xauusd chay live -> von desk vang = TOAN BO so du demo (2.000 USD).
# Sau nay Phu bat them desk thi tu chia lai — khong hardcode so desk.
# Backtest/optimizer KHONG dung cac ham nay.
TEST_MODE_ENV = "DIAMONDX10_TEST_MODE"


def active_live_desks(cfg):
    """Danh sach desk dang chay live (muc 75).

    Doc `capital.active_desks` (vd ["xauusd"]); neu config cu chua co
    khoa nay hoac de rong thi dung tat ca desk trong fund.desks
    (hanh vi cu — chia deu cho 4 desk). Khong bao gio hardcode so
    desk: them/bot desk chi can sua config, khong sua code.
    """
    capital_cfg = (cfg or {}).get("capital") or {}
    active = capital_cfg.get("active_desks")
    if active:
        return [str(d) for d in active]
    desks_cfg = (cfg.get("fund") or {}).get("desks") or {}
    return list(desks_cfg)


def use_demo_balance(cfg):
    """True neu live tinh von theo so du demo (muc capital.use_demo_balance).

    Mac dinh True (theo quyet dinh cua Phu) — ca khi config cu chua
    co muc capital. Tat bang `capital: {use_demo_balance: false}`
    thi live dung lai von mo phong trong fund.desks.
    """
    capital_cfg = (cfg or {}).get("capital") or {}
    return bool(capital_cfg.get("use_demo_balance", True))


def _account_balance(account):
    """So du tu account_info (MT5 AccountInfo.balance); None neu
    khong doc duoc (account None, khong co balance, khong phai so,
    hoac <= 0). Best-effort, khong bao gio raise."""
    if account is None:
        return None
    raw = getattr(account, "balance", None)
    if raw is None and isinstance(account, dict):
        raw = account.get("balance")
    try:
        value = float(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None
    if value is None or value <= 0:
        return None
    return value


def resolve_live_capital(cfg, account=None):
    """(fund_total, desk_caps) dung cho live, hoac (None, None).

    - capital.use_demo_balance bat: doc balance tu account; khong doc
      duoc thi tra (None, None) — nguoi goi phai GIU (hold), KHONG
      duoc tu roi ve von mo phong.
    - Tat: dung von mo phong trong fund.desks (hanh vi cu).
    desk_caps: balance chia deu cho cac desk DANG CHAY LIVE
    (capital.active_desks — hien chi ["xauusd"] nen desk vang nhan
    toan bo balance; them desk thi tu chia lai).
    """
    fund_cfg = (cfg or {}).get("fund") or {}
    desks_cfg = fund_cfg.get("desks") or {}
    if not use_demo_balance(cfg):
        total = float(fund_cfg.get("total_capital_usd", 10000))
        desk_caps = {d: float(v.get("capital_usd", 0))
                     for d, v in desks_cfg.items()}
        return total, desk_caps
    balance = _account_balance(account)
    if balance is None:
        return None, None
    active = active_live_desks(cfg)
    # Desk tham do (muc 110): capital.probe_desks chay live nhung
    # KHONG chia von — desk chinh (xauusd) giu nguyen co so von
    # de risk/lenh khong doi khi bat tang tham do. Desk tham do
    # nhan von danh nghia capital.probe_desk_capital_usd (mac
    # dinh 1000) chi de canh bao drawdown desk co y nghia; size
    # lenh tham do co dinh theo risk.fixed_lot, khong theo von.
    capital_cfg = (cfg or {}).get("capital") or {}
    probe_desks = [d for d in (capital_cfg.get("probe_desks") or [])
                   if d in active]
    main_desks = [d for d in active if d not in probe_desks]
    per_desk = balance / max(1, len(main_desks))
    caps = {d: per_desk for d in main_desks}
    probe_cap = float(capital_cfg.get("probe_desk_capital_usd", 1000))
    for d in probe_desks:
        caps[d] = probe_cap
    return balance, caps


def test_mode_enabled(test_mode=False):
    """True khi che do TEST dang bat: flag --test-mode / tham so
    test_mode=True, HOAC bien moi truong DIAMONDX10_TEST_MODE=1
    (quickstart.bat test dat cho ca cay tien trinh con)."""
    if test_mode:
        return True
    import os
    return os.environ.get(TEST_MODE_ENV) == "1"


def _live_cfg(cfg):
    """Muc `live:` trong config, gop voi mac dinh Phase D."""
    merged = dict(DEFAULT_LIVE)
    merged.update((cfg or {}).get("live") or {})
    return merged


# So phut moi nen theo khung (dung de uoc luong so ngay can lay khi
# doc nen khung trend qua MT5Feed.bars_for_days).
_TF_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60, "D1": 1440}

# So bar H1 lay de dung D1 cho loc regime D1 (muc 87 — A3; muc
# 89 — R2; Phase D): D1 live dung tu H1 bang resample_daily (UTC
# date) y het backtest — truoc Phase D live lay bar D1 cua MT5
# (dong cua theo ngay SERVER EET/EEST) nen regime/ADX/persist
# lech 2-3h so voi backtest. SMA20 can 20 close ngay; ~100 bar
# D1 de ADX14 D1 on dinh (do 2026-12-05: cua so 40 bar dao
# ADX>=20 tren 92/1.917 bar, cua so 100 thi 0). 3400 bar H1
# (~142 ngay lich, ~100 ngay giao dich) du cho 100 bar D1.
_D1_H1_BARS_N = 3400
_D1_BARS_N = 100  # so bar D1 toi thieu mong doi sau resample (log)


def _closed_bars_only(bars, bar_seconds, cycle_now_epoch):
    """Bo bar dang chay (chua dong cua tai thoi diem chu ky).

    Phase D parity: backtest chi phat tin hieu tren bar DA DONG;
    copy_rates_from_pos(0, n) cua MT5 gom ca bar dang chay voi
    gia dong tam thoi. Bar duoc giu khi time + bar_seconds <=
    cycle_now_epoch. Bar khong co time hop le thi giu nguyen
    (feed gia/test cu khong bi anh huong).
    """
    if not bars:
        return bars
    kept = []
    for bar in bars:
        try:
            t = int(bar["time"])
        except (KeyError, TypeError, ValueError):
            kept.append(bar)
            continue
        if t + int(bar_seconds) <= int(cycle_now_epoch):
            kept.append(bar)
    return kept


def _fetch_d1_bars(feed, cycle_now_epoch):
    """Bar D1 (UTC date) dung tu H1 — y het duong backtest.

    Lay H1 qua _fetch_trend_bars, bo bar H1 dang chay, roi
    resample_daily. Tra None khi feed khong ho tro lay nen khung
    khac; tra [] khi lay loi (loc D1 fail-open nhu cu).
    """
    h1_bars = _fetch_trend_bars(feed, "H1", _D1_H1_BARS_N)
    if h1_bars is None:
        return None
    h1_bars = _closed_bars_only(h1_bars, 3600, cycle_now_epoch)
    if not h1_bars:
        return []
    return resample_daily(h1_bars)


def _fetch_trend_bars(feed, trend_tf, n):
    """Lay n nen khung trend tu feed (MTF v1 — muc 64).

    Tra list bar (co the ngan); tra None khi feed KHONG ho tro lay nen
    khung khac (vd SimulatedFeed / feed gia chi co bars(n)) — luc do
    loc HTF tat lang le, chay M15-only nhu cu. Loi lay nen thi tra []
    (thieu du lieu — loc khong ap dung, chi ghi chu trong reason).
    """
    if getattr(feed, "timeframe", None) == trend_tf:
        try:
            return list(feed.bars(n))
        except Exception:  # noqa: BLE001 — thieu du lieu, khong crash
            return []
    fn = getattr(feed, "bars_for_days", None)
    if not callable(fn):
        return None
    minutes = _TF_MINUTES.get(trend_tf, 60)
    days = max(1, math.ceil(n * minutes / 1440) + 2)
    try:
        bars = list(fn(timeframe=trend_tf, days=days))
    except Exception:  # noqa: BLE001 — thieu du lieu, khong crash
        return []
    return bars[-n:] if len(bars) > n else bars


# So bar M15 peer lay cho cot macro AI (v32): chuoi du doan can
# 81 bar symbol (50 cua so + 32 chuoi - 1); hang dau chuoi can
# peer close truoc 20 bar nua — 100 bar (~25 gio) du do phong
# gap / nghi phien, van re (2 lan goi copy_rates_from_pos).
_AI_PEER_BARS = 100


def _fetch_peer_bars(feed, symbol, n=_AI_PEER_BARS):
    """Lay bar M15 cua 2 peer cho cot macro AI (v32).

    Tra dict {peer: [bar]} hoac None khi: feed KHONG ho tro lay
    bar symbol khac (vd SimulatedFeed / feed gia chi co bars(n)
    — luc do hook AI suy giam ve khong AI, live chay tiep quy
    tac thuan), lay loi, hoac 1 peer khong co bar. Chi goi khi
    symbol co file mo hinh (bars_needed != None) — khong ton
    them lan goi MT5 cho symbol khong co AI.
    """
    fn = getattr(feed, "bars_for_symbol", None)
    if not callable(fn):
        return None
    out = {}
    for peer in peer_symbols_for(symbol):
        try:
            bars = list(fn(peer, n))
        except Exception:  # noqa: BLE001 — thieu du lieu, khong crash
            return None
        if not bars:
            return None
        out[peer] = bars
    return out


def live_enabled_symbols(cfg):
    """Tap symbol DUOC chay live (muc 91, v56) — config
    `live.enabled_symbols`. Tra None khi config khong khai bao khoa
    nay (hoac de rong): khong loc — moi symbol trong data.symbols
    deu chay live nhu cu (tuong thich nguoc). Co khai bao thi chi
    symbol trong danh sach moi vao chu ky live (phat khuyen nghi +
    tinh von); symbol ngoai danh sach van nam trong
    data/news/verdict nhung KHONG chay live.
    """
    raw = _live_cfg(cfg).get("enabled_symbols")
    if not raw:
        return None
    return {str(s) for s in raw}


def _filter_live_symbols(cfg, symbols):
    """Loc danh sach symbol theo live.enabled_symbols (muc 91);
    khong khai bao thi tra nguyen danh sach."""
    enabled = live_enabled_symbols(cfg)
    if enabled is None:
        return list(symbols)
    return [s for s in symbols if s in enabled]


def _desk_symbols(cfg, desk, symbol=None):
    """Tat ca symbol LIVE cua desk; --symbol thi chi lay 1 symbol do.

    Danh sach desk da loc qua live.enabled_symbols (muc 91) — symbol
    khong duoc live thi khong vao chu ky. --symbol chi ro thi giu
    nguyen (lenh tay cua nguoi van hanh).
    """
    if symbol:
        return [symbol]
    symbols = (cfg.get("data", {}).get("symbols", {}) or {}).get(desk) or []
    if not symbols:
        raise ValueError(f"Chua cau hinh symbol cho desk {desk!r} trong config.yaml")
    return _filter_live_symbols(cfg, list(symbols))


def account_identity(cfg, account=None, server=None):
    """Dinh danh tai khoan MT5 dang ket noi (muc 97): dict
    {"broker", "login", "server"} — moi gia tri la chuoi da trim
    (broker da lower-case qua active_broker_id).

    broker lay tu cfg mt5.broker (muc 95); login/server UU TIEN
    account_info (tai khoan THAT dang dang nhap o terminal), thieu
    moi roi ve tham so server va cfg mt5.login/server. Login MT5
    la so nguyen con config co the la so hoac chuoi nen chuan hoa
    het thanh chuoi de so sanh nhat quan. Tra None neu khong xac
    dinh duoc gi (khong login va khong server) — nguoi goi khi do
    bo qua kiem tra doi tai khoan vi khong the ket luan.
    """
    mt5_cfg = (cfg or {}).get("mt5") or {}
    if not isinstance(mt5_cfg, dict):
        mt5_cfg = {}

    def _field(obj, name):
        if obj is None:
            return None
        value = getattr(obj, name, None)
        if value is None and isinstance(obj, dict):
            value = obj.get(name)
        return value

    login = _field(account, "login")
    if login is None:
        login = mt5_cfg.get("login")
    acct_server = _field(account, "server")
    if acct_server is None:
        acct_server = server if server is not None else mt5_cfg.get("server")
    key = {
        "broker": active_broker_id(cfg),
        "login": str(login).strip() if login not in (None, "") else "",
        "server": (str(acct_server).strip()
                   if acct_server not in (None, "") else ""),
    }
    if not key["login"] and not key["server"]:
        return None
    return key


def _normalise_account_key(raw):
    """Chuan hoa 1 dinh danh tai khoan tho (muc 97) thanh dict
    {"broker", "login", "server"} toan chuoi (broker lower-case,
    trim) de so sanh nhat quan giua dau trong state va tai khoan
    dang ket noi. Tra None neu khong phai dict hoac rong ca login
    lan server (khong the ket luan la tai khoan nao)."""
    if not isinstance(raw, dict):
        return None
    key = {}
    for field in ("broker", "login", "server"):
        value = raw.get(field)
        key[field] = (str(value).strip()
                      if value not in (None, "") else "")
    key["broker"] = key["broker"].lower()
    if not key["login"] and not key["server"]:
        return None
    return key


def _stored_account_key(state):
    """Dinh danh tai khoan da dong dau trong state (muc 97): doc tu
    guard state (khoa "account") roi chuan hoa. Tra None neu state
    khong co dau (state truoc v65) hoac dau rong — do la state
    'vo chu': NHAN NUOI + dong dau tai khoan hien tai o lan save
    ke tiep, KHONG BAO GIO reset vi thieu dau."""
    guard_state = (state or {}).get("guard") or {}
    return _normalise_account_key(guard_state.get("account"))


def _format_account_key(key):
    """'ftmo / 12345 @ FTMO-Server' — chi dung de in log (muc 97);
    chi chua broker/login/server, khong chua bi mat nao."""
    if not key:
        return "?"
    return (f"{key.get('broker') or '?'} / {key.get('login') or '?'}"
            f" @ {key.get('server') or '?'}")


def load_guard_and_positions(cfg, fund_total=None, desk_capitals=None,
                             account_key=None):
    """Doc trang thai von/vi the tu decisions/equity-state.json; neu chua
    co thi tao guard moi tu von trong config. Gioi han drawdown luon lay
    theo config hien tai (nguon that).

    fund_total/desk_capitals: von co so de xay guard (muc 75 — live
    truyen von giai tu so du demo; None thi dung von mo phong trong
    fund.desks nhu cu). State cu neo tren co so von khac qua nhieu
    (> 5% — vd 10.000 mo phong -> 2.000 demo) thi XAY LAI guard moi
    tu von hien tai, khong dung duong cong cu (neo sai co so lam
    gioi han drawdown vo nghia); lech nho (loi/loi nhuan thuc hien)
    thi giu state cu.

    account_key (muc 97 — dinh danh tai khoan MT5 dang ket noi, xem
    account_identity; None = nguoi goi khong xac dinh duoc / khong
    quan ly state nay nhu CLI dry-run/trade -> bo qua kiem tra):
    - State da co dau tai khoan KHAC tai khoan hien tai -> DOI TAI
      KHOAN: sao luu file state cu (equity-state.backup-<broker cu>-
      <login cu>.json), xay guard moi tu von hien tai, bo vi the
      cu, in log ro rang. Kiem tra nay chay TRUOC ca neo > 5%:
      doi tai khoan cung co so du (vd 10.000,39 Exness ->
      10.000,00 FTMO) van reset.
    - State CHUA co dau (truoc v65): nhan nuoi — giu nguyen duong
      cong/vi the, dong dau tai khoan hien tai len guard de lan
      save ke tiep ghi xuong file. Nang cap cung tai khoan khong
      bao gio mat state.
    """
    state = load_equity_state()
    fund_cfg = cfg.get("fund") or {}
    if fund_total is None:
        fund_total = float(fund_cfg.get("total_capital_usd", 10000))
    if desk_capitals is None:
        desks_cfg = fund_cfg.get("desks") or {}
        desk_capitals = {d: float(v.get("capital_usd", 0))
                         for d, v in desks_cfg.items()}
    risk_cfg = cfg.get("risk") or {}
    max_dd = float(risk_cfg.get("max_drawdown_pct", 10.0))
    warn = float(risk_cfg.get("desk_warning_pct", 5.0))
    current_key = _normalise_account_key(account_key)
    if state and state.get("guard"):
        stored_key = _stored_account_key(state)
        stored_total = float(
            (state["guard"] or {}).get("fund_capital") or 0)
        if (stored_key is not None and current_key is not None
                and stored_key != current_key):
            suffix = "-".join(
                p for p in (stored_key["broker"], stored_key["login"])
                if p) or stored_key["server"] or "unknown"
            backup_path = backup_equity_state(suffix)
            tprint("term.live.account_state_reset", cfg,
                   old=_format_account_key(stored_key),
                   new=_format_account_key(current_key),
                   backup=(backup_path.name if backup_path else "?"))
            guard = DrawdownGuard(fund_total, desk_capitals, max_dd, warn)
            positions = []
        elif stored_total and abs(stored_total - fund_total) > 0.05 * fund_total:
            tprint("term.live.demo_balance_reanchored", cfg,
                   old=f"{stored_total:.0f}", new=f"{fund_total:.0f}")
            guard = DrawdownGuard(fund_total, desk_capitals, max_dd, warn)
            positions = []
        else:
            guard = DrawdownGuard.from_state(state["guard"])
            guard.max_drawdown_pct = max_dd
            guard.desk_warning_pct = warn
            positions = list(state.get("positions") or [])
    else:
        guard = DrawdownGuard(fund_total, desk_capitals, max_dd, warn)
        positions = []
    if current_key is not None:
        # Dong dau tai khoan hien tai: state moi / sau reset / nhan
        # nuoi state truoc v65 — dau di theo guard va duoc ghi
        # xuong file o lan save ke tiep (save_guard_and_positions).
        guard.account_key = current_key
    return guard, positions


def save_guard_and_positions(guard, positions):
    """Ghi trang thai von/vi the xuong decisions/equity-state.json."""
    save_equity_state({"guard": guard.to_state(), "positions": positions})


def _make_broker_close_fn(cfg, desk, symbol, mt5, manager):
    """Ham dong vi the tren broker cho reconcile (Phase D).

    Tra fn(position, cause, bar) -> (ok, fill_price|None, note),
    hoac None khi khong co MT5 that (mo phong — ghi so nhu cu).
    - Vi the khong ticket (ban ghi cu/mo phong): ok, ghi so nhu
      cu (adoption se gan ticket o lan khoi dong sau).
    - Ticket khong con mo tren MT5: SL/TP da dong o server — ok.
    - Con mo: dong that bang execution.close_position (observe
      mode tu ghi OBSERVE-WOULD-CLOSE va tra gia would-be).
    - Dong that bai: (False, ...) — reconcile giu vi the mo,
      chu ky sau thu lai; khong bao gio ghi so dong ao.
    """
    if mt5 is None or not hasattr(mt5, "order_send") \
            or not hasattr(mt5, "positions_get"):
        return None
    from .execution import DX10_MAGIC, close_position
    from .positions import position_pnl

    account_info = None
    server = None
    try:
        account_info = mt5.account_info()
        server = getattr(account_info, "server", None)
    except Exception:  # noqa: BLE001 — close_position tu kiem lai
        account_info = None

    def _fn(position, cause, bar):
        ticket = position.get("ticket")
        if ticket is None:
            return True, None, "unticketed book entry — book close only"
        magic = position.get("magic")
        if magic is not None:
            try:
                if int(magic) != DX10_MAGIC:
                    return True, None, (
                        "foreign magic — broker close refused, "
                        "book close only")
            except (TypeError, ValueError):
                pass
        try:
            raws = mt5.positions_get(ticket=int(ticket))
        except TypeError:
            try:
                raws = [r for r in (mt5.positions_get() or [])
                        if portfolio_review._field(r, "ticket")
                        == int(ticket)]
            except Exception as exc:  # noqa: BLE001
                return False, None, f"positions_get failed: {exc}"
        except Exception as exc:  # noqa: BLE001
            return False, None, f"positions_get failed: {exc}"
        if not raws:
            return True, None, "already closed on broker"
        raw = raws[0]
        pos_norm = portfolio_review.normalize_position(raw)
        if pos_norm is None:
            pos_norm = {
                "ticket": int(ticket),
                "side": position["direction"],
                "volume": float(position["volume"]),
                "profit": position_pnl(position, float(bar["close"])),
            }
        broker_symbol = portfolio_review._field(raw, "symbol") or symbol
        try:
            result = close_position(
                mt5, symbol=symbol, position=pos_norm, desk=desk,
                manager=manager, cfg=cfg, account_info=account_info,
                server=server, broker_symbol=broker_symbol,
                reason_label=f"engine exit ({cause}), Phase D "
                             "broker close")
        except Exception as exc:  # noqa: BLE001 — giu vi the mo
            return False, None, str(exc)
        return True, result.get("price"), result.get("status") or "closed"

    return _fn


def reconcile_symbol_positions(cfg, desk, symbol, bars, strat, guard,
                               positions, mt5, manager):
    """Doi chieu vi the mo cua (desk, symbol) truoc tin hieu moi.

    O che do MT5 that: thu history_deals_get truoc de thuc hien cac deal
    MT5 da dong; vi the nao khong khop deal (hoac khong lay duoc deal)
    thi doi chieu theo nen (SL/TP/trailing/dao chieu/time_exit —
    Phase D: dong trailing/dao chieu/time_exit tren broker truoc
    khi ghi so). Loi o buoc deal khong lam hong buoc nen — luon
    co fallback.
    """
    fee_pct = float((cfg.get("backtest") or {}).get("fee_pct", 0) or 0)
    if mt5 is not None and hasattr(mt5, "history_deals_get"):
        try:
            deals = mt5.history_deals_get(0, int(time.time()))
        except Exception as exc:  # noqa: BLE001 — fallback sang doi chieu nen
            tprint("term.live.history_deals_warn", cfg, exc=exc)
            deals = None
        if deals:
            closed, _rest = realize_deals(guard, positions, deals,
                                          manager=manager)
            for item in closed:
                tprint("term.live.position_closed_deal", cfg, symbol=item['position']['symbol'], pnl=f"{item['pnl']:.2f}")
    broker_close_fn = _make_broker_close_fn(cfg, desk, symbol, mt5,
                                            manager)
    closed, _open = reconcile_positions(
        guard, positions, desk, symbol, bars, strat, fee_pct,
        manager, broker_close_fn=broker_close_fn)
    for item in closed:
        tprint("term.live.position_closed", cfg, symbol=item['position']['symbol'], cause=item['cause'], pnl=f"{item['pnl']:.2f}")


def _verdict_pull_at_cycle_start(cfg):
    """Keo verdict o dau moi chu ky live (mac dinh bat).

    Canh theo lich FA (ong chu 2026-12-16): vong FA co dinh chay
    HH:05, FA kich hoat boi tin hieu TA xong sau tin hieu khoang
    15 phut; keo o dau chu ky M15 ke tiep de verdict toi engine
    trong vong mot chu ky thay vi cho moc :00/:30. Tat bang
    verdict.pull_at_cycle_start: false trong config.
    """
    verdict_cfg = (cfg or {}).get("verdict") or {}
    return bool(verdict_cfg.get("pull_at_cycle_start", True))


def _verdict_versions(cfg, desk, symbols, verdict_store=None):
    """Phien ban verdict hien tai theo symbol (created_utc).

    Dung de phat hien verdict moi toi giua hai chu ky: phien ban
    khac lan truoc nghia la FA vua len verdict moi cho symbol do.
    """
    versions = {}
    for symbol in symbols or []:
        try:
            verdict = load_verdict_for_symbol(verdict_store, symbol, desk)
        except Exception:  # noqa: BLE001 — doc loi thi coi nhu chua co
            verdict = None
        versions[symbol] = (verdict or {}).get("created_utc")
    return versions


def _mini_cycle_eligible(last_results, symbol):
    """Symbol du dieu kien chay mini-cycle khi verdict moi toi?

    Chi khi chu ky gan nhat co tin hieu nhung bi FA chan (BLOCKED-
    FA-* / BLOCKED-PROBE-FA-*) — verdict moi co the mo cong. Da
    khuyen nghi hoac HOLD thi khong chay lai, tranh trung tin.
    """
    result = (last_results or {}).get(symbol) or {}
    status = str(result.get("status") or "")
    return status.startswith("BLOCKED-FA") or \
        status.startswith("BLOCKED-PROBE-FA")


def _has_active_pending(store, symbol, signal_bar_time):
    """Da co lenh cho dang song cho symbol + nen tin hieu nay chua?

    Chong trung khuyen nghi khi mini-cycle chay lai cung mot nen
    tin hieu ma chu ky chinh da phat khuyen nghi.
    """
    try:
        store.reload()
        orders = store._orders
    except Exception:  # noqa: BLE001 — khong doc duoc thi khong chan
        return False
    for record in (orders or {}).values():
        if record.get("symbol") != symbol:
            continue
        if record.get("status") != "pending":
            continue
        if signal_bar_time is not None and \
                record.get("signal_bar_time") != signal_bar_time:
            continue
        return True
    return False


def _verdict_fields(verdict):
    """Truong verdict gan vao ket qua khuyen nghi (Rule 112 sua
    2026-12-16): Zenith nhan verdict trong tin khuyen nghi khi
    du dieu kien. Drivers lay toi da 2 dong, cat ngan."""
    if not isinstance(verdict, dict):
        return {}
    drivers = [str(d)[:160] for d in (verdict.get("drivers") or [])][:2]
    return {"verdict_direction": verdict.get("direction"),
            "verdict_confidence": verdict.get("confidence"),
            "verdict_drivers": drivers,
            "verdict_created_utc": verdict.get("created_utc")}


def _apply_fa_gate(cfg, desk, ta_action, verdict_store=None, symbol=None):
    """Doc nhan dinh PTCB cho symbol (muc 90: verdict rieng cua
    symbol truoc, roi ve verdict cap desk) va tong hop voi PTKT.

    Tra (synthesis_dict, fa_note, verdict). synthesis_dict la ket qua
    cua synthesize(); fa_note la chuoi ngan ghi vao ket qua/log:
    "FA: buy 0.8", "FA: chua co", "FA: cu". verdict la dict nhan dinh
    goc (hoac None) — de TA sync ghi huong/do tin cay PTCB. Kho nhan
    dinh loi hoac khong doc duoc thi coi nhu chua co PTCB — khong bao
    gio crash vong live vi loi PTCB.
    """
    try:
        if symbol:
            verdict = load_verdict_for_symbol(verdict_store, symbol, desk)
        else:
            verdict = load_verdict(verdict_store, desk)
    except (ValueError, OSError) as exc:
        tprint("term.live.fa_store_warn", cfg, desk=desk, exc=exc)
        verdict = None
    if verdict is None:
        return synthesize(ta_action, None, None, cfg), "FA: chua co", None
    age = _verdict_age_hours(verdict)
    synth = synthesize(ta_action, verdict.get("direction"),
                       verdict.get("confidence"), cfg,
                       verdict_age_hours=age)
    if synth.get("fa_status") == "stale":
        note = "FA: cu"
    else:
        note = (f"FA: {verdict.get('direction')} "
                f"{verdict.get('confidence')}")
    return synth, note, verdict


def _market_closed_by_tick(mt5, broker_symbol):
    """(True, tuoi_tick_giay) neu thi truong dong — khong co tick moi
    nao trong MARKET_CLOSED_TICK_STALE_SECONDS. (False, None) neu
    tick con tuoi HOAC khong doc duoc tick (feed gia / mt5 gia
    khong co symbol_info_tick hoac tick khong co time — luc do
    khong chan, de cac gate khac quyet dinh; lenh that van bi
    MT5 tu choi retcode 10018 MARKET_CLOSED neu thi truong dong).
    Best-effort: khong bao gio raise.
    """
    try:
        tick_fn = getattr(mt5, "symbol_info_tick", None)
        if not callable(tick_fn):
            return False, None
        tick = tick_fn(broker_symbol)
        tick_time = getattr(tick, "time", None) if tick is not None else None
        if tick_time is None:
            return False, None
        age = time.time() - float(tick_time)
    except Exception:  # noqa: BLE001 — khong doc duoc thi khong chan
        return False, None
    if age > MARKET_CLOSED_TICK_STALE_SECONDS:
        return True, age
    return False, age


def process_symbol(cfg, desk, symbol, *, feed, mt5, account, server,
                   manager, guard, positions, volume=None,
                   per_symbol_cap=None, strategies=None, bars=None,
                   now=None, verdict_store=None, recommend_only=False,
                   pending_store=None, outcome_store=None,
                   htf_bars=None, peer_bars=None, d1_bars=None,
                   node_guard=None):
    """Xu ly 1 symbol: dung trinh tu gate nhu lenh mt5-trade.

    (1) doi chieu vi the mo, (1b) thi truong dong (tick cu — muc 69:
    tra HELD lang le, khong log/khong Telegram), (2) chan drawdown,
    (2b) kill switch, (2c) gioi han quy Phase F (lo ngay + so vi the
    mo), (3) chan no-trade window, (4) tin hieu
    (HOLD thi dung), (4b) du doan AI outcome — CHI LA BOI CANH
    (muc 65: gan ai_win_prob/ai_probs/ai_model_version vao tin hieu;
    khong co mo hinh thi bo qua), (5) tinh levels/SL/TP theo ATR +
    sizing (volume 0 thi dung), (5b) hop nhat PTCB: nhan dinh co ban
    moi nhat cua desk tong hop voi PTKT (chan khi mau thuan manh —
    BLOCKED-FA-CONFLICT), (5c) chan AI opt-in (chi khi
    ai.block_on_low_win_prob bat — mac dinh TAT),
    (6) place_demo_order (demo-only + margin check nam trong do) —
    TRU KHI che do khuyen nghi bat (config trading.require_confirmation
    hoac recommend_only=True): luc do KHONG dat lenh ma tao lenh cho
    xac nhan trong PendingOrderStore, ghi log RECOMMENDED roi tra
    status RECOMMENDED (action van la BUY/SELL — huong tin hieu).
    Tra dict {symbol, action, status, reason, volume?, price?, sl?, tp?}
    voi status TRADED | RECOMMENDED | HELD | BLOCKED-<ly do> | ERROR.
    Len nao dat duoc thi ghi vi the moi vao `positions` (nguoi goi luu
    state sau do); lenh RECOMMENDED thi KHONG ghi vi the (chua dat
    lenh). Loi o 1 symbol chi tra ERROR, khong raise — khong crash
    chu ky.
    verdict_store: duong dan kho nhan dinh PTCB (de test); khong truyen
    thi dung decisions/fundamental-verdicts.json.
    recommend_only: True thi ep che do khuyen nghi cho lan chay nay
    (co `live --recommend-only` / `mt5-trade --recommend-only`).
    pending_store: PendingOrderStore truyen vao (de test); khong truyen
    thi tao moi theo duong dan mac dinh.
    outcome_store: duong dan file JSONL ghi outcome (de test); None
    thi dung decisions/signal-outcomes.jsonl mac dinh.
    htf_bars: nen khung trend (vd H1) truyen vao (de test); khong truyen
    thi tu lay tu feed khi `timeframes.trend_enabled` bat (chi MT5Feed
    ho tro lay nen khung khac; feed khong ho tro thi loc tat lang le).
    d1_bars: nen D1 truyen vao (de test); khong truyen thi tu lay tu
    feed KHI symbol co rule d1_countertrend (muc 87 — A3). Thieu bar
    D1 thi regime 'flat' (khong chan lenh nguoc trend D1) + 1 dong
    canh bao, live chay tiep — khong bao gio doan mo.
    peer_bars: dict {peer: [bar M15]} truyen vao (de test); khong
    truyen thi tu lay tu feed KHI symbol co file mo hinh (chi
    MT5Feed ho tro bars_for_symbol; feed khong ho tro thi hook AI
    suy giam ve khong AI, live chay tiep quy tac thuan).
    """
    # TA sync (muc 83): tich luy trang thai de ghi ban ghi TA cho chu ky
    # nay. Moi return deu gan result["ta_sync"] qua _ta_result() — ke ca
    # loi som (chi bao null, quyet dinh ERROR). Day len GitHub nam o
    # run_live_cycle, NGOAI duong quyet dinh giao dich.
    _ta = {"indicators": None, "ta_signal": None, "ta_reason": None,
           "h1_trend": None, "d1_trend": None, "d1_adx": None,
           "ai": None, "fa": None,
           "gates": {"kill_switch": None, "session": None,
                     "market_closed": None, "margin": None,
                     "trade_allowed": None}}
    _cycle_now = now or datetime.now(timezone.utc)

    def _ta_result(result):
        result["ta_sync"] = ta_sync.build_record(
            cfg=cfg, desk=desk, symbol=symbol, cycle_time=_cycle_now,
            state=_ta, result=result)
        return result

    strat = build_strategy(desk, symbol=symbol, cfg=cfg)
    # AI outcome (muc 65) can 81 bar M15 (50 cua so feature + 32
    # chuoi) — chi lay them khi co file mo hinh cho symbol; khong
    # co file thi lay 60 bar nhu cu (bars_needed tra None). `needed`
    # dung lai o duoi de quyet dinh co lay bar peer khong.
    needed = ai_hook.bars_needed(cfg, symbol)
    if bars is None:
        # +1: bar dang chay bi bo o duoi (Phase D), cua so con
        # lai dung DEFAULT_BARS bar da dong.
        n_bars = DEFAULT_BARS + 1
        if needed is not None:
            n_bars = max(n_bars, needed + 1)
        try:
            bars = feed.bars(n_bars)
        except (ConnectionError, ValueError) as exc:
            tprint("term.live.bars_error", cfg, symbol=symbol, exc=exc)
            return _ta_result({"symbol": symbol, "action": "ERROR", "status": "ERROR",
                    "reason": f"could not fetch bars: {exc}"})
    # Phase D parity: chi phat tin hieu tren bar DA DONG (backtest
    # khong bao gio thay bar dang chay). MT5 copy_rates_from_pos
    # gom bar dang chay o cuoi — bo no truoc moi tinh toan.
    _cycle_epoch = int(_cycle_now.timestamp())
    _bar_seconds = _TF_MINUTES.get(
        getattr(feed, "timeframe", None) or "M15", 15) * 60
    bars = _closed_bars_only(list(bars or []), _bar_seconds,
                             _cycle_epoch)
    # (1) Doi chieu vi the mo TRUOC khi xu ly tin hieu moi.
    try:
        reconcile_symbol_positions(cfg, desk, symbol, bars, strat, guard,
                                   positions, mt5, manager)
    except Exception as exc:  # noqa: BLE001 — giu vong lap chay
        tprint("term.live.reconcile_error", cfg, symbol=symbol, exc=exc)
        return _ta_result({"symbol": symbol, "action": "ERROR", "status": "ERROR",
                "reason": f"position reconciliation error: {exc}"})
    # (5) Loc xu huong khung cao (MTF v1 — muc 64): xu huong H1 dat
    # huong cho phep, M15 cho diem vao. htf_bars truyen vao thi dung
    # truc tiep; khong thi lay tu feed khi trend_enabled bat. Feed
    # khong ho tro lay nen khung khac (mo phong / gia) thi loc tat
    # lang le (htf_trend None) — chay M15-only nhu cu. Lay duoc it
    # nen thi compute_htf_trend tra "unknown" — loc khong ap dung,
    # chi ghi chu trong reason (kem 1 dong canh bao o day).
    tf_cfg = resolve_timeframes(cfg)
    htf_trend = None
    htf_bars_used = htf_bars
    # Ghi de rieng theo symbol (muc 91): NVDA tat loc thi ke ca khi
    # htf_bars truyen vao cung khong tinh trend va khong fetch bar
    # trend — chay M15-only cho symbol do. Khong co ghi de thi giu
    # hanh vi cu: bar truyen vao la cu tinh, con duong fetch moi
    # theo co trend_enabled (global hoac ghi de).
    per_symbol_tf = tf_cfg.get("per_symbol") or {}
    explicit_off = (per_symbol_tf.get(symbol) or {}).get(
        "trend_enabled") is False
    # Phase D parity: cua so trend chi gom bar DA DONG tai thoi
    # diem chu ky (backtest dung cung quy tac: trend bar vao cua
    # so khi time + trend_seconds <= thoi gian dong cua bar tin
    # hieu). Bar H1 dang chay (gia dong tam thoi) bi bo.
    _trend_seconds = _TF_MINUTES.get(tf_cfg["trend"], 60) * 60
    if htf_bars is not None:
        if not explicit_off:
            htf_bars_used = _closed_bars_only(
                list(htf_bars), _trend_seconds, _cycle_epoch)
            htf_bars_used = htf_bars_used[-tf_cfg["trend_bars"]:]
            htf_trend = compute_htf_trend(
                htf_bars_used, cfg, timeframe=tf_cfg["trend"],
                desk=desk, symbol=symbol)
    elif trend_enabled_for(tf_cfg, symbol):
        # Lay trend_bars + 1: bar dang chay bi bo o duoi, cua so
        # con lai dung trend_bars bar DA DONG nhu backtest.
        trend_bars = _fetch_trend_bars(
            feed, tf_cfg["trend"], tf_cfg["trend_bars"] + 1)
        if trend_bars is not None:
            trend_bars = _closed_bars_only(
                trend_bars, _trend_seconds, _cycle_epoch)
            trend_bars = trend_bars[-tf_cfg["trend_bars"]:]
            htf_bars_used = trend_bars
            htf_trend = compute_htf_trend(
                trend_bars, cfg, timeframe=tf_cfg["trend"], desk=desk,
                symbol=symbol)
    if htf_trend is not None and htf_trend["direction"] == "unknown":
        tprint("term.live.mtf_warn", cfg, trend=tf_cfg['trend'], symbol=symbol)
    # (5b) Loc regime D1 (muc 87 — A3) + luong D1 (follow-up hunt
    # 2026-12-05): chi khi symbol co rule d1_countertrend /
    # d1_adx_min / d1_persist_min. Lay bar D1 that tu MT5 (lazy —
    # khong ton lan goi khi khong co rule D1); bar ngay hien tai chua
    # dong nen regime / ADX / persist tinh qua D-1 (xem
    # multitimeframe.d1_regime_state / D1QuantitiesIndex). Thieu bar
    # D1 -> regime None + ADX/persist None (fail-open, chi canh bao)
    # — live chay tiep nhu khong co loc D1.
    d1_regimes = None
    d1_adx = d1_persist = None
    d1_periods = sorted({r["condition"]["sma_period"]
                         for r in strat.soft_rules
                         if r["condition"]["type"] == "d1_countertrend"})
    d1_quant_needed = any(
        r["condition"]["type"] in ("d1_adx_min", "d1_persist_min")
        for r in strat.soft_rules)
    if d1_periods or d1_quant_needed:
        d1_bars_used = d1_bars
        if d1_bars_used is None:
            # Phase D: D1 dung tu H1 (UTC date) nhu backtest,
            # khong lay bar D1 server-date cua MT5 nua.
            d1_bars_used = _fetch_d1_bars(feed, _cycle_epoch)
        if not d1_bars_used:
            tprint("term.live.d1_missing", cfg, symbol=symbol)
        else:
            if d1_periods:
                d1_regimes = d1_regimes_for_periods(
                    d1_bars_used,
                    bars[-1]["time"] if bars else None, d1_periods)
            if d1_quant_needed:
                _quant = D1QuantitiesIndex(d1_bars_used)
                _epoch = bars[-1]["time"] if bars else None
                d1_adx = _quant.adx_at(_epoch)
                d1_persist = _quant.persist_at(_epoch)
    try:
        sig = generate_signals(desk, bars, symbol=symbol, cfg=cfg,
                               strategies=strategies,
                               htf_trend=htf_trend,
                               d1_regimes=d1_regimes,
                               d1_adx=d1_adx, d1_persist=d1_persist)
        entry = feed.latest_price(symbol)
    except Exception as exc:  # noqa: BLE001 — tin hieu/gia loi thi bo symbol
        tprint("term.live.signal_error", cfg, symbol=symbol, exc=exc)
        return _ta_result({"symbol": symbol, "action": "ERROR", "status": "ERROR",
                "reason": f"could not compute signal/price: {exc}"})
    tprint("term.live.latest_price", cfg, symbol=symbol, entry=entry)
    # Quy tac 102 (v70): chi in 1 dong gon (action + reason + tom tat
    # pattern) — KHONG in nguyen dict tin hieu (dict `patterns` lam
    # dump log moi chu ky M15).
    tprint("term.live.signal", cfg, sig=format_signal_line(sig))
    # TA sync (muc 83): chi bao + tin hieu + trend H1 cua chu ky nay.
    _ctx = sig.get("context") if isinstance(sig.get("context"), dict) else {}
    _ta["indicators"] = {
        "sma_fast": _ctx.get("sma_fast"), "sma_slow": _ctx.get("sma_slow"),
        "rsi": _ctx.get("rsi"), "adx": _ctx.get("adx"),
        "atr_pct": _ctx.get("atr_pct")}
    _ta["ta_signal"] = sig.get("action")
    _ta["ta_reason"] = sig.get("reason")
    _htf = sig.get("htf_trend")
    _ta["h1_trend"] = _htf.get("direction") if isinstance(_htf, dict) else None
    # TA sync (muc 103, v72): phoi trang thai D1 live DA tinh o tren
    # cho cac soft rule D1 (d1_regimes + d1_adx) vao ban ghi — dung
    # lai gia tri, KHONG tinh lai lan hai. d1_regimes la dict theo
    # sma_period cua cac rule d1_countertrend; nhieu period thi lay
    # period nho nhat (XAUUSD chi co 1 rule: sma_period 20). Khong co
    # rule D1 / thieu bar D1 -> None -> ban ghi null (fail-open nhu
    # chinh cac soft rule).
    if isinstance(d1_regimes, dict) and d1_regimes:
        _ta["d1_trend"] = d1_regimes[sorted(d1_regimes)[0]]
    _ta["d1_adx"] = d1_adx
    _ta["gates"]["session"] = ta_sync.session_open(
        cfg, symbol, _ctx.get("hour_utc"), _ctx.get("bar_time"))
    # (5b) Du doan AI outcome (muc 65) — CHI LA BOI CANH: gan
    # ai_win_prob / ai_probs / ai_model_version vao dict tin hieu
    # (de outcomes log lai); khong doi gate nao o duoi. Khong co
    # mo hinh / het han / hong / chua cai torch / khong du bar /
    # thieu bar H1 (boi canh feature v3) / thieu bar peer (cot
    # macro feature v4) thi hook tra None, in toi da 1 canh bao,
    # tin hieu chay tiep nhu cu. Bar peer chi lay khi co file mo
    # hinh (needed != None) — khong ton lan goi MT5 thua.
    peer_bars_used = peer_bars
    if peer_bars_used is None and needed is not None:
        peer_bars_used = _fetch_peer_bars(feed, symbol)
    ai_pred = ai_hook.attach_ai_prediction(cfg, symbol, bars, sig,
                                          h1_bars=htf_bars_used,
                                          peer_bars=peer_bars_used)
    if ai_pred is not None:
        tprint("term.live.ai_outcome", cfg, symbol=symbol, prob=f"{ai_pred['ai_win_prob']:.0%}", model=ai_pred['ai_model_version'])
        # TA sync (muc 83): xac suat thang AI cua chu ky nay.
        _ta["ai"] = {"win_prob": ai_pred.get("ai_win_prob"),
                     "blocked": False}
    # Ten tren broker (vd 'EURUSDm' tren server Trial): feed MT5Feed
    # giai quyet qua broker_symbol(); feed gia khong co ham do thi
    # dung ten chuan. Ten noi bo / log van giu ten chuan.
    broker_symbol = symbol
    _broker_fn = getattr(feed, "broker_symbol", None)
    if callable(_broker_fn):
        try:
            _resolved = _broker_fn(symbol)
        except Exception:  # noqa: BLE001 — roi xuong ten chuan
            _resolved = None
        if _resolved:
            broker_symbol = _resolved
    if sig.get("levels"):
        lv = sig["levels"]
        tprint("term.live.levels", cfg, entry=f"{lv['entry']:.4f}", sl=f"{lv['sl']:.4f}", tp=f"{lv['tp']:.4f}", atr=f"{lv['atr']:.4f}")
    # (1b) Thi truong dong (muc 69): khong co tick moi nao trong
    # 30 phut — cuoi tuan / ngay le / feed dung. Tra HELD lang le
    # (nhu HOLD): khong ghi decisions log, khong gui Telegram, khong
    # tinh audit — tranh spam moi 15 phut suot cuoi tuan. Crypto chay
    # 24/7 nen tick luon tuoi, gate nay khong chan crypto.
    market_closed, tick_age = _market_closed_by_tick(mt5, broker_symbol)
    if market_closed:
        _ta["gates"]["market_closed"] = True
        reason = (f"Market closed — no new {symbol} tick in "
                  f"{int(tick_age // 60)} min, no recommendation")
        tprint("term.live.market_closed", cfg, symbol=symbol,
               minutes=int(tick_age // 60))
        return _ta_result({"symbol": symbol, "action": "HOLD", "status": "HELD",
                "reason": reason})
    if tick_age is not None:
        _ta["gates"]["market_closed"] = False
    # (2) Chan drawdown — quy truoc, desk sau.
    ok, reason = guard.can_open(desk)
    if not ok:
        action = reason.split(":", 1)[0]  # BLOCKED-DRAWDOWN-FUND/DESK
        log_decision(symbol, action, reason, desk=desk, manager=manager)
        tprint("term.live.blocked_new", cfg, reason=reason, symbol=symbol)
        return _ta_result({"symbol": symbol, "action": action, "status": action,
                "reason": reason})
    # (2b) Kill switch (Phase F) — lop phong thu thu hai: vi the mo da
    # duoc doi chieu o buoc (1), nhung khong mo lenh moi nao nua.
    if is_engaged():
        _ta["gates"]["kill_switch"] = True
        reason = "Kill switch is on — no new orders"
        log_decision(symbol, "BLOCKED-KILL-SWITCH", reason,
                     desk=desk, manager=manager)
        tprint("term.live.blocked_symbol", cfg, reason=reason, symbol=symbol)
        return _ta_result({"symbol": symbol, "action": "BLOCKED-KILL-SWITCH",
                "status": "BLOCKED-KILL-SWITCH", "reason": reason})
    _ta["gates"]["kill_switch"] = False
    # (2c) Gioi han quy (Phase F): lo trong ngay + so vi the mo.
    # Phase C: cong baseline adoption (P/L thuc hien hom nay tren
    # MT5 ma log cua node nay chua co — sau chuyen node).
    ok, reason = check_fund_limits(
        guard, positions, cfg,
        adoption_mod.effective_realized_today(today_pnl_from_log()),
        desk=desk)
    if not ok:
        action = reason.split(":", 1)[0]  # BLOCKED-DAILY-LOSS-FUND /
        # BLOCKED-MAX-POSITIONS-FUND / BLOCKED-MAX-POSITIONS-DESK
        log_decision(symbol, action, reason, desk=desk, manager=manager)
        try:
            audit_mod.log_event(
                "FUND_LIMIT_BLOCKED",
                {"desk": desk, "symbol": symbol, "action": action,
                 "reason": reason})
        except OSError:  # noqa: BLE001 — audit loi khong crash chu ky
            pass
        tprint("term.live.blocked_new", cfg, reason=reason, symbol=symbol)
        return _ta_result({"symbol": symbol, "action": action, "status": action,
                "reason": reason})
    # (3) Cua so cam giao dich (tin tuc/earnings).
    in_window, event_name = in_no_trade_window(
        now or datetime.now(), cfg.get("no_trade_events") or [], symbol)
    if in_window:
        reason = (f"In no-trade window: {event_name} — "
                  "no new orders")
        log_decision(symbol, "BLOCKED-NO-TRADE-WINDOW", reason,
                     desk=desk, manager=manager)
        tprint("term.live.blocked_window", cfg, event=event_name)
        return _ta_result({"symbol": symbol, "action": "BLOCKED-NO-TRADE-WINDOW",
                "status": "BLOCKED-NO-TRADE-WINDOW", "reason": reason})
    # (4) Tin hieu.
    if sig["action"] == "HOLD":
        tprint("term.live.hold", cfg)
        return _ta_result({"symbol": symbol, "action": "HOLD", "status": "HELD",
                "reason": sig["reason"]})
    # (4b) Cong tang tham do (muc 110): chi symbol fixed_lot —
    # 1 vi the/symbol, tran lenh/ngay, cooldown, blackout su kien.
    fixed_lot = _fixed_lot_for(cfg, symbol)
    if fixed_lot is not None:
        blocked = _probe_guard(cfg, mt5, symbol,
                               now or datetime.now(timezone.utc))
        if blocked is not None:
            action, reason = blocked
            log_decision(symbol, action, reason, desk=desk,
                         manager=manager)
            tprint("term.live.blocked_symbol", cfg, reason=reason,
                   symbol=symbol)
            return _ta_result({"symbol": symbol, "action": action,
                    "status": action, "reason": reason})
    # (5) SL/TP theo ATR, tinh lai tu gia vao live.
    if not sig.get("levels"):
        tprint("term.live.no_levels", cfg)
        return _ta_result({"symbol": symbol, "action": sig["action"],
                "status": "BLOCKED-NO-LEVELS",
                "reason": "no levels from strategy"})
    # Che do TP ve trung binh (muc 110): duong trung binh lay tu
    # tin hieu (generate_signals dung instance rieng) — nap vao
    # strat cua chu ky nay de levels_for_entry neo TP dung SMA
    # luc phat tin hieu, SL tinh lai tu gia live nhu thuong.
    if str((strat.params or {}).get("tp_mode") or "mult") == "mean":
        strat._mr_mean = float(sig["levels"]["tp"])
    levels = strat.levels_for_entry(sig["action"], entry,
                                    sig["levels"]["atr"])
    if not levels:
        tprint("term.live.no_levels_atr", cfg)
        return _ta_result({"symbol": symbol, "action": sig["action"],
                "status": "BLOCKED-NO-LEVELS",
                "reason": "could not compute SL/TP from ATR"})
    sl, tp = levels["sl"], levels["tp"]
    if per_symbol_cap is None:
        # Nguoi goi khong chia von: giai von desk tu so du demo neu
        # muc 75 bat; khong doc duoc so du thi GIU (BLOCKED-NO-BALANCE)
        # — khong bao gio am tham dung von mo phong 2.500/desk.
        # Tat muc 75 thi dung ca von desk trong config (hanh vi cu).
        resolved_total, resolved_caps = resolve_live_capital(cfg, account)
        if resolved_total is None:
            tprint("term.live.demo_balance_unreadable", cfg, symbol=symbol)
            return _ta_result({"symbol": symbol, "action": sig["action"],
                    "status": "BLOCKED-NO-BALANCE",
                    "reason": ("Could not read MT5 account balance — holding, "
                               "no recommendation (retry next cycle)"),
                    "price": entry, "sl": sl, "tp": tp})
        per_symbol_cap = resolved_caps.get(
            desk, resolved_total / max(1, len(resolved_caps)))
    contract = CONTRACT_SIZES.get(desk, 100000)
    risk_pct = risk_pct_for_symbol(cfg, symbol)
    if fixed_lot is not None and volume is None:
        # Tang tham do (muc 110): lot co dinh, khong theo von/risk%
        # va khong bi soft-rule scale (scale 0.5 se lam tron 0.01
        # thanh 0). Rui ro thuc = khoang cach SL x contract x lot.
        vol = fixed_lot
    else:
        vol = volume or position_size_lots(
            per_symbol_cap, risk_pct, entry, sl, contract_size=contract)
    # Soft rule scale: size_scale trong tin hieu (<= 1.0) chi GIAM
    # volume — lam tron XUONG buoc 0.01 lot nhu position_size_lots.
    # volume truyen tay (tham so volume) KHONG bi scale: no la ghi de
    # thu cong cua nguoi chay, khong phai size cung da tinh.
    size_scale = float((sig.get("levels") or {}).get("size_scale", 1.0)
                       or 1.0)
    if volume is None and fixed_lot is None and size_scale < 1.0:
        vol = int(vol * size_scale * 100) / 100.0
    if vol <= 0:
        tprint("term.live.volume_zero", cfg)
        return _ta_result({"symbol": symbol, "action": sig["action"],
                "status": "BLOCKED-VOLUME-ZERO",
                "reason": "computed volume = 0 (check risk/entry/SL)",
                "price": entry, "sl": sl, "tp": tp})
    # (5b) Hop nhat PTCB (Yuling): nhan dinh co ban cua SYMBOL nay
    # (muc 90 — moi symbol an verdict rieng; thieu verdict symbol thi
    # roi ve verdict cap desk nhu cu). Chan khi tong hop bao KHONG
    # MUA (size 0); thieu/cu thi van chay nhung ghi ro vao ket qua
    # de log thay. Tang tham do (muc 110) BO QUA cong PTCB: khong
    # co verdict PTCB cho symbol tham do, FA-lite cua no la
    # blackout su kien o buoc (4b); he so size PTCB khong duoc
    # dong vao lot co dinh.
    if fixed_lot is not None:
        # Rule 112: tang tham do qua cong verdict cua symbol minh.
        # Chua co verdict tuoi (<= fa_max_age_hours) thi cho FA
        # (BLOCKED-PROBE-FA-PENDING — tin hieu kich hoat vong FA
        # qua hook); verdict tuoi ma nguoc huong manh thi chan
        # (BLOCKED-PROBE-FA-CONFLICT); con lai cho qua (lot co
        # dinh, he so size khong ap). Tat cong bang
        # risk.probe.fa_gate=false (hanh vi cu: chi blackout).
        probe_cfg = ((cfg.get("risk") or {}).get("probe") or {})
        if not probe_cfg.get("fa_gate", True):
            synth = {"size": 1.0, "blocked": False,
                     "fa_status": "probe-bypass",
                     "rationale": "Probe tier: FA gate off "
                                  "(event blackout only)"}
            fa_note = "FA: probe tier (event blackout only)"
            verdict = None
        else:
            synth, fa_note, verdict = _apply_fa_gate(
                cfg, desk, sig["action"],
                verdict_store=verdict_store, symbol=symbol)
            max_age = float(probe_cfg.get("fa_max_age_hours", 6))
            age = _verdict_age_hours(verdict) if verdict else None
            if verdict is None or age is None or age > max_age:
                reason = (f"Probe FA gate: no fresh {symbol} verdict "
                          f"(age={age if age is None else round(age, 2)}h, "
                          f"max {max_age:g}h) — waiting for FA round")
                log_decision(symbol, "BLOCKED-PROBE-FA-PENDING",
                             reason, desk=desk, manager=manager)
                tprint("term.live.blocked_symbol", cfg, reason=reason,
                       symbol=symbol)
                return _ta_result(
                    {"symbol": symbol, "action": "BLOCKED-PROBE-FA-PENDING",
                     "status": "BLOCKED-PROBE-FA-PENDING",
                     "reason": reason, "price": entry, "sl": sl,
                     "tp": tp, "volume": vol, "fa_note": fa_note})
            if synth.get("blocked"):
                reason = (synth.get("rationale")
                          or "FA conflicts with probe TA")
                log_decision(symbol, "BLOCKED-PROBE-FA-CONFLICT",
                             reason, desk=desk, manager=manager)
                tprint("term.live.blocked_symbol", cfg, reason=reason,
                       symbol=symbol)
                return _ta_result(
                    {"symbol": symbol,
                     "action": "BLOCKED-PROBE-FA-CONFLICT",
                     "status": "BLOCKED-PROBE-FA-CONFLICT",
                     "reason": reason, "price": entry, "sl": sl,
                     "tp": tp, "volume": vol, "fa_note": fa_note})
            synth = {"size": 1.0, "blocked": False,
                     "fa_status": synth.get("fa_status"),
                     "rationale": synth.get("rationale")}
    else:
        synth, fa_note, verdict = _apply_fa_gate(
            cfg, desk, sig["action"], verdict_store=verdict_store,
            symbol=symbol)
    # TA sync (muc 83): huong/do tin cay PTCB + he so tong hop.
    _ta["fa"] = {
        "direction": verdict.get("direction") if verdict else None,
        "confidence": verdict.get("confidence") if verdict else None,
        "factor": synth.get("size"),
        "blocked": bool(synth.get("blocked")),
        "status": synth.get("fa_status"),
    }
    if synth.get("blocked"):
        reason = synth.get("rationale") or "FA conflicts with TA"
        log_decision(symbol, "BLOCKED-FA-CONFLICT", reason,
                     desk=desk, manager=manager)
        tprint("term.live.blocked_symbol", cfg, reason=reason, symbol=symbol)
        return _ta_result({"symbol": symbol, "action": "BLOCKED-FA-CONFLICT",
                "status": "BLOCKED-FA-CONFLICT", "reason": reason,
                "price": entry, "sl": sl, "tp": tp, "volume": vol,
                "fa_note": fa_note})
    # (5c) Chan AI opt-in (muc 65) — CHI khi Phu bat tay
    # ai.block_on_low_win_prob (mac dinh TAT = khong chan). Dat SAU
    # moi gate cung (drawdown/kill switch/gioi han quy/no-trade/
    # PTCB) va TRUOC khi dat lenh, nen no chi chan them
    # lenh sap dat — khong bao gio mo duong cho lenh nao, khong doi
    # size/risk, khong ghi de tong hop TA+FA. Khong co du doan AI
    # thi khong chan gi ca.
    if ai_hook.should_block_ai(cfg, ai_pred, symbol):
        ai_cfg = ai_hook.resolve_ai_config(cfg)
        reason = (f"AI predicts a low win probability "
                  f"({ai_pred['ai_win_prob']:.0%} < "
                  f"{ai_cfg['min_win_prob']:.0%}) — blocked per "
                  "ai.block_on_low_win_prob")
        log_decision(symbol, "BLOCKED-AI-LOW-WIN-PROB", reason,
                     desk=desk, manager=manager)
        tprint("term.live.blocked_symbol", cfg, reason=reason, symbol=symbol)
        if _ta["ai"] is not None:
            _ta["ai"]["blocked"] = True
        blocked = {"symbol": symbol, "action": "BLOCKED-AI-LOW-WIN-PROB",
                   "status": "BLOCKED-AI-LOW-WIN-PROB", "reason": reason,
                   "price": entry, "sl": sl, "tp": tp, "volume": vol,
                   "fa_note": fa_note}
        blocked.update(_ai_fields(sig))
        return _ta_result(blocked)
    # (6) Dat lenh DEMO: chan demo-only + margin check nam TRONG
    # place_demo_order (sau chan demo-only, truoc order_send).
    # Che do khuyen nghi: moi gate tren da vuot qua giong het duong dat
    # lenh, nhung KHONG goi place_demo_order — tao lenh cho xac nhan.
    if fixed_lot is not None:
        risk_usd = round(abs(entry - sl) * contract * vol, 2)
    else:
        risk_usd = round(per_symbol_cap * risk_pct / 100.0, 2)
        if size_scale < 1.0:
            risk_usd = round(risk_usd * size_scale, 2)
    when = now or datetime.now(timezone.utc)
    # Node guard (Phase C): node dang nhuong / chua chung minh
    # duoc quyen so huu thi KHONG tao khuyen nghi, KHONG dat lenh
    # — tin hieu van duoc tinh + ghi TA (ban ghi local), duong
    # lenh bi chan tai day (execution con chan them 1 lop).
    if node_guard is not None and not node_guard.allows("orders"):
        reason = (f"Node guard: node {node_guard.node_id} is "
                  f"{node_guard.role} — another DX10 node owns "
                  "the active role; no recommendation or order "
                  "from this node")
        log_decision(symbol, "BLOCKED-NODE-GUARD", reason,
                     desk=desk, manager=manager)
        tprint("term.live.blocked_plain", cfg, reason=reason)
        return _ta_result({"symbol": symbol,
                "action": "BLOCKED-NODE-GUARD",
                "status": "BLOCKED-NODE-GUARD", "reason": reason,
                "price": entry, "sl": sl, "tp": tp, "volume": vol,
                "risk_usd": risk_usd, "fa_note": fa_note})
    if _recommend_mode(cfg, recommend_only):
        # Gate ky quy (nam trong place_demo_order o duong dat lenh):
        # kiem tra o day de khuyen nghi khong dua ra lenh khong dat
        # duoc; thieu ky quy thi BLOCKED-MARGIN nhu duong dat lenh.
        margin_ok, margin_msg = check_margin(mt5, symbol, vol, entry,
                                             account,
                                             broker_symbol=broker_symbol)
        if not margin_ok:
            reason = (f"Insufficient margin to place demo order {symbol} "
                      f"{sig['action']} {vol} lot @ {entry}: {margin_msg}")
            log_decision(symbol, "BLOCKED-MARGIN", reason,
                         desk=desk, manager=manager)
            tprint("term.live.blocked_plain", cfg, reason=reason)
            _ta["gates"]["margin"] = False
            return _ta_result({"symbol": symbol, "action": "BLOCKED-MARGIN",
                    "status": "BLOCKED-MARGIN", "reason": reason,
                    "price": entry, "sl": sl, "tp": tp, "volume": vol})
        # Observe mode (Android parity Phase B): tinh would-be
        # pending order y het duong that (gate ky quy o tren da
        # chay) nhung KHONG tao PendingOrderStore record, KHONG gui
        # Telegram — chi ghi would-be vao decisions log. Node chua
        # kiem chung khong bao gio phat khuyen nghi bam duoc.
        if observe_enabled(cfg):
            would_be = {"desk": desk, "manager": manager,
                        "symbol": symbol, "action": sig["action"],
                        "entry": entry, "sl": sl, "tp": tp,
                        "volume": vol, "risk_usd": risk_usd,
                        "signal_bar_time": bars[-1]["time"] if bars
                        else None,
                        "atr": (sig.get("levels") or {}).get("atr")}
            log_would_be(
                symbol, "OBSERVE-WOULD-RECOMMEND",
                f"WOULD RECOMMEND {sig['action']} {symbol} {vol} lot "
                f"@ {entry} (SL {sl}, TP {tp}) "
                "[observe: no pending order, no Telegram]",
                desk=desk, manager=manager)
            result = {"symbol": symbol, "action": sig["action"],
                      "status": "OBSERVE-RECOMMENDED",
                      "reason": sig["reason"],
                      "volume": vol, "price": entry, "sl": sl, "tp": tp,
                      "risk_usd": risk_usd, "manager": manager,
                      "time": when.isoformat(), "fa_note": fa_note,
                      "size_scale": size_scale, "observe": True,
                      "would_be": would_be}
            result.update(_ai_fields(sig))
            _ta["gates"]["margin"] = True
            return _ta_result(result)
        store = _pending_store(pending_store)
        # Chong trung: mini-cycle (verdict moi toi giua chu ky) co
        # the chay lai cung nen tin hieu — da co lenh cho dang song
        # cho nen nay thi khong phat khuyen nghi thu hai.
        _bar_time = bars[-1]["time"] if bars else None
        if _has_active_pending(store, symbol, _bar_time):
            return _ta_result({"symbol": symbol, "action": sig["action"],
                    "status": "RECOMMENDED", "reason": sig["reason"],
                    "price": entry, "sl": sl, "tp": tp,
                    "volume": vol, "risk_usd": risk_usd,
                    "fa_note": "duplicate suppressed: pending exists"})
        # Phase D: pending mang signal_bar_time + atr de listener
        # ghi ban ghi vi the dung (time_exit dem nen tu nen tin
        # hieu; atr cho trailing/adoption) khi lenh khop.
        pending_id = store.create(
            {"desk": desk, "manager": manager, "symbol": symbol,
             "action": sig["action"], "entry": entry, "sl": sl, "tp": tp,
             "volume": vol, "risk_usd": risk_usd,
             "signal_bar_time": bars[-1]["time"] if bars else None,
             "atr": (sig.get("levels") or {}).get("atr")},
            ttl_min=_pending_ttl_min(cfg))
        log_decision(
            symbol, "RECOMMENDED",
            f"RECOMMENDED {sig['action']} {symbol} {vol} lot @ {entry} "
            f"(SL {sl}, TP {tp}) [awaiting confirmation, pending {pending_id}]",
            desk=desk, manager=manager)
        tprint("term.live.recommended", cfg, action=sig['action'], symbol=symbol, vol=vol, entry=entry, sl=sl, tp=tp, pending_id=pending_id)
        result = {"symbol": symbol, "action": sig["action"],
                  "status": "RECOMMENDED", "reason": sig["reason"],
                  "volume": vol, "price": entry, "sl": sl, "tp": tp,
                  "risk_usd": risk_usd, "manager": manager,
                  "time": when.isoformat(), "fa_note": fa_note,
                  "size_scale": size_scale,
                  "pending_id": pending_id}
        result.update(_ai_fields(sig))
        result.update(_verdict_fields(verdict))
        _log_outcome(result, sig, cfg, desk, symbol, outcome_store)
        _ta["gates"]["margin"] = True
        return _ta_result(result)
    try:
        result = place_demo_order(
            mt5, symbol=symbol, action=sig["action"], volume=vol,
            price=entry, sl=sl, tp=tp, desk=desk, manager=manager,
            cfg=cfg, account_info=account, server=server,
            broker_symbol=broker_symbol)
    except RuntimeError as exc:
        if "margin" in str(exc):
            log_decision(symbol, "BLOCKED-MARGIN", str(exc),
                         desk=desk, manager=manager)
            tprint("term.live.blocked_plain", cfg, reason=str(exc))
            _ta["gates"]["margin"] = False
            return _ta_result({"symbol": symbol, "action": "BLOCKED-MARGIN",
                    "status": "BLOCKED-MARGIN", "reason": str(exc),
                    "price": entry, "sl": sl, "tp": tp, "volume": vol})
        tprint("term.live.order_error", cfg, symbol=symbol, exc=exc)
        return _ta_result({"symbol": symbol, "action": "ERROR", "status": "ERROR",
                "reason": f"order placement failed: {exc}",
                "price": entry, "sl": sl, "tp": tp, "volume": vol})
    # Observe mode: place_demo_order da chan order_send va ghi
    # OBSERVE-WOULD-PLACE — KHONG ghi vi the ao vao state (broker
    # khong co vi the that de doi chieu).
    if result.get("observe"):
        outcome = {"symbol": symbol, "action": sig["action"],
                   "status": "OBSERVE-WOULD-TRADE",
                   "reason": sig["reason"],
                   "volume": vol, "price": entry, "sl": sl, "tp": tp,
                   "order": None, "risk_usd": risk_usd,
                   "manager": manager, "time": when.isoformat(),
                   "fa_note": fa_note, "size_scale": size_scale,
                   "observe": True}
        outcome.update(_ai_fields(sig))
        _ta["gates"]["margin"] = True
        return _ta_result(outcome)
    # Ghi vi the moi mo vao state de lan chay sau doi chieu.
    # Phase D: ghi ticket + gia/khoi luong khop that (partial
    # fill) + opened_epoch + entry_bar_time de reconcile tinh
    # dung time_exit va adoption khop theo ticket.
    positions.append(new_position(
        desk, symbol, sig["action"],
        result.get("fill_price") or entry, sl, tp,
        result.get("filled_volume") or vol,
        contract, sig["levels"]["atr"],
        ticket=result.get("order"),
        opened_epoch=_cycle_epoch,
        entry_bar_time=bars[-1]["time"] if bars else None))
    tprint("term.live.order_sent", cfg, result=result)
    outcome = {"symbol": symbol, "action": sig["action"], "status": "TRADED",
               "reason": sig["reason"], "volume": vol, "price": entry,
               "sl": sl, "tp": tp, "order": result.get("order"),
               "risk_usd": risk_usd, "manager": manager,
               "time": when.isoformat(), "fa_note": fa_note,
               "size_scale": size_scale}
    outcome.update(_ai_fields(sig))
    outcome.update(_verdict_fields(verdict))
    _log_outcome(outcome, sig, cfg, desk, symbol, outcome_store)
    _ta["gates"]["margin"] = True
    return _ta_result(outcome)


def _close_feed(feed):
    """Dong feed neu co close() (MT5Feed.shutdown); loi dong thi bo qua."""
    close = getattr(feed, "close", None)
    if callable(close):
        try:
            close()
        except Exception:  # noqa: BLE001 — dong feed khong duoc thi thoi
            pass


def _open_mt5_feed(cfg, desk, symbol, timeframe, mt5_module, feed_factory):
    """Mo feed MT5 cho 1 symbol, tra (feed, mt5, account, server).

    feed_factory: ham (symbol) -> feed (chi dung cho test — truyen feed
    gia); khong truyen thi dung MT5Feed that (provider ep thanh 'mt5',
    khung nen theo `timeframe`). Tren may khong co goi MetaTrader5 thi
    ImportError voi huong dan ro rang (khong traceback) — giong lenh
    mt5-symbols.
    """
    if feed_factory is not None:
        opened = feed_factory(symbol)
        if isinstance(opened, tuple):
            feed, mt5, account, server = opened
            return feed, mt5, account, server
        feed = opened
        mt5 = getattr(feed, "mt5", None) or mt5_module
        account = (feed.account_info()
                   if hasattr(feed, "account_info") else None)
        server = (cfg.get("mt5") or {}).get("server") or ""
        return feed, mt5, account, server
    from .data.mt5_feed import load_mt5

    mt5 = load_mt5(mt5_module)
    cfg_mt5 = dict(cfg or {})
    data_cfg = dict((cfg or {}).get("data") or {})
    data_cfg["provider"] = "mt5"  # vong live luon lay gia that tu MT5
    cfg_mt5["data"] = data_cfg
    mt5_cfg = dict((cfg or {}).get("mt5") or {})
    mt5_cfg["timeframe"] = timeframe
    cfg_mt5["mt5"] = mt5_cfg
    feed = build_feed(cfg_mt5, desk, symbol=symbol, mt5_module=mt5_module)
    account = feed.account_info()
    return feed, mt5, account, mt5_cfg.get("server") or ""


def _maybe_send_alert(cfg, desk, result, telegram, node_guard=None):
    """Gui canh bao Telegram cho 1 ket qua (neu user bat telegram.enabled).

    - TRADED (tin hieu BUY/SELL + lenh da dat): format_signal_alert,
      thong bao thuong, KHONG kem ban phim.
    - RECOMMENDED (tin hieu BUY/SELL + lenh cho xac nhan): gui khuyen
      nghi KEM ban phim inline Dat lenh / Bo qua
      (format_signal_alert(..., recommended=True, pending_id=...),
      send_message(..., reply_markup=order_keyboard(...))).
    - BLOCKED-*: format_blocked_alert.
    - HELD / ERROR: khong gui (HOLD la binh thuong; loi da ghi vao
      errors[] cua chu ky).
    telegram: ham gui tuy chon (text) -> bool, chi dung cho test; o
    che do khuyen nghi no nhan them reply_markup (telegram(text,
    reply_markup=...)) — ham chi nhan 1 doi so thi goi lai dang cu.
    Khong truyen thi dung telegram.send_message(text, cfg=cfg). Loi gui
    khong bao gio raise (send_message da tu xu ly).
    """
    if not telegram_mod.telegram_enabled(cfg):
        return False
    status = result.get("status", "")
    # Node guard (Phase C): node nhuong khong gui canh bao nao —
    # node active la nguoi gui duy nhat (tranh 2 tin trung nhau).
    if node_guard is not None and not node_guard.allows("orders"):
        if status in ("RECOMMENDED", "TRADED") or status.startswith(
                "BLOCKED-"):
            log_decision(
                result.get("symbol") or "?", "NODE-GUARD-ALERT-SUPPRESSED",
                f"Telegram alert for status {status} suppressed: "
                f"node {node_guard.node_id} is {node_guard.role} "
                "(another node is active)",
                desk=desk, manager="")
        return False
    # Observe mode (Phase B): khong gui bat ky canh bao nao tu node
    # chua kiem chung — khuyen nghi/would-be da ghi decisions log
    # o process_symbol. Chi ghi 1 dong suppressed cho ket qua dang
    # le se gui (RECOMMENDED/TRADED/BLOCKED-*).
    if observe_enabled(cfg):
        if status in ("RECOMMENDED", "TRADED") or status.startswith(
                ("BLOCKED-", "OBSERVE-")):
            log_would_be(
                result.get("symbol") or "?", "OBSERVE-ALERT-SUPPRESSED",
                f"would send Telegram alert for status {status} "
                f"({result.get('action')}) "
                "[observe: alert suppressed]",
                desk=desk, manager="")
        return False
    # Rule 68: Telegram is ALWAYS English — never the web-UI language.
    lang = "en"
    manager = ((cfg or {}).get("fund") or {}).get("desks", {}).get(desk, {})
    manager = manager.get("manager") if isinstance(manager, dict) else None
    if status == "RECOMMENDED":
        pending_id = result.get("pending_id")
        text = telegram_mod.format_signal_alert(
            result, desk, manager=manager, recommended=True,
            pending_id=pending_id, lang=lang,
            test=bool(result.get("test")))
        keyboard = telegram_mod.order_keyboard(
            pending_id, result.get("action"), result.get("symbol"),
            result.get("volume"), lang=lang)
        if telegram is not None:
            try:
                return bool(telegram(text, reply_markup=keyboard))
            except TypeError:
                try:
                    return bool(telegram(text))
                except Exception as exc:  # noqa: BLE001
                    tprint("term.live.telegram_warn", cfg, exc=exc)
                    return False
        return telegram_mod.send_message(text, cfg=cfg,
                                         reply_markup=keyboard)
    if status == "TRADED":
        text = telegram_mod.format_signal_alert(result, desk,
                                                manager=manager, lang=lang)
    elif status.startswith("BLOCKED-"):
        if telegram_mod.zenith_signal_only(cfg):
            log_decision(
                result.get("symbol") or "?",
                "ZENITH-SIGNAL-ONLY-SUPPRESSED",
                f"Blocked alert {status} not sent to Zenith "
                "(signal-only routing; TA supervision via Aura)",
                desk=desk, manager=manager or "")
            return False
        text = telegram_mod.format_blocked_alert(result, desk,
                                                 manager=manager, lang=lang)
    else:
        return False
    if telegram is not None:
        try:
            return bool(telegram(text))
        except Exception as exc:  # noqa: BLE001 — Telegram loi khong crash chu ky
            tprint("term.live.telegram_warn", cfg, exc=exc)
            return False
    return telegram_mod.send_message(text, cfg=cfg)


# --- Che do TEST (muc 76): quickstart.bat test ---
# Live gui NGAY 1 khuyen nghi THU cho XAUUSD (0,01 lot) du khong co
# tin hieu nao vuot qua cac cua tieu chuan. Chi bypass cua TIN HIEU.
TEST_DESK = "xauusd"
TEST_SYMBOL = "XAUUSD"
TEST_VOLUME = 0.01  # lot co dinh cho lenh thu


def send_test_recommendation(cfg, *, feed_factory=None, mt5_module=None,
                             pending_store=None, telegram=None, now=None,
                             node_guard=None):
    """Gui 1 khuyen nghi THU cho XAUUSD (che do test — quickstart.bat test).

    Bypass cac CUA TIN HIEU (TA + FA synthesis + AI block + cong
    phien): huong theo tin hieu TA hien tai neu tinh duoc, khong thi
    BUY; SL/TP theo ATR nhu lenh thuong; volume co dinh 0,01 lot.
    KHONG bypass cac cua an toan: kill switch, demo-only, margin —
    listener van re-validate day du luc Phu bam Dat lenh (kill switch,
    demo, gia, ky quy, do lech entry <= 1%, TTL 15 phut, single-use,
    chi chat_id duoc uy quyen).

    Len thu van di qua Telegram: pending order luu co test=True, tin
    Telegram ghi ro "TEST ORDER", Phu bam [Place order] thi listener
    moi dat — KHONG dat lenh thang. Chi gui toi da 1 lenh thu dang
    cho (da co lenh thu pending thi bo qua). Khong ghi outcome log
    (lenh thu khong qua cua tin hieu, khong dua vao vong hoc TA).

    Tra dict ket qua RECOMMENDED (co test=True, pending_id) hoac None
    neu khong gui duoc (ghi log ly do). Khong bao gio raise.
    """
    symbol = TEST_SYMBOL
    desk = TEST_DESK
    # Observe mode (Phase B): lenh thu la khuyen nghi bam duoc —
    # node chua kiem chung khong gui. Lenh thu tu dien thoai chi
    # chay o Phase D sau khi arm.
    if observe_enabled(cfg):
        log_would_be(symbol, "OBSERVE-TEST-SUPPRESSED",
                     "test-mode recommendation suppressed in observe "
                     "mode [observe: no pending order, no Telegram]",
                     desk=desk, manager="")
        return None
    # Node guard (Phase C): node nhuong khong gui lenh thu.
    if node_guard is not None and not node_guard.allows("orders"):
        log_decision(symbol, "NODE-GUARD-TEST-SUPPRESSED",
                     f"Test recommendation suppressed: node "
                     f"{node_guard.node_id} is {node_guard.role} "
                     "(another node is active)",
                     desk=desk, manager="")
        return None
    try:
        if is_engaged():
            tprint("term.live.test_blocked", cfg, symbol=symbol,
                   reason="kill switch is on")
            return None
        store = _pending_store(pending_store)
        existing = store.pending_test_order()
        if existing is not None:
            tprint("term.live.test_skipped_existing", cfg,
                   pending_id=existing.get("id"))
            return None
        try:
            feed, mt5, account, server = _open_mt5_feed(
                cfg, desk, symbol, "M15", mt5_module, feed_factory)
        except (ImportError, ConnectionError, ValueError) as exc:
            tprint("term.live.test_blocked", cfg, symbol=symbol,
                   reason=str(exc))
            return None
        try:
            if account is not None:
                allowed, via_flag = account_gate(cfg, mt5, account,
                                                 server)
                if not allowed:
                    tprint("term.live.test_blocked", cfg, symbol=symbol,
                           reason="MT5 account is not a demo account")
                    return None
                if via_flag:
                    # Muc 95: tai khoan that duoc chap nhan qua
                    # allow_non_demo — canh bao LOUD + ghi log.
                    tprint("term.live.non_demo_accepted", cfg,
                           broker=active_broker_id(cfg) or "?")
                    _mgr = ((cfg.get("fund") or {}).get("desks", {})
                            .get(desk, {}) or {}).get("manager", "")
                    log_decision(
                        symbol, "NON-DEMO-ACCEPTED",
                        "WARNING: non-demo (funded/real) account "
                        "accepted via profile flag allow_non_demo "
                        f"— broker: {active_broker_id(cfg) or '?'}",
                        desk=desk, manager=_mgr)
            try:
                bars = feed.bars(DEFAULT_BARS)
            except (ConnectionError, ValueError) as exc:
                tprint("term.live.test_blocked", cfg, symbol=symbol,
                       reason=str(exc))
                return None
            # Phase D: lenh thu cung chi tinh tren bar da dong
            # nhu duong tin hieu that.
            bars = _closed_bars_only(
                list(bars or []),
                _TF_MINUTES.get(
                    getattr(feed, "timeframe", None) or "M15", 15) * 60,
                int(time.time()))
            try:
                entry = feed.latest_price(symbol)
            except Exception as exc:  # noqa: BLE001
                tprint("term.live.test_blocked", cfg, symbol=symbol,
                       reason=str(exc))
                return None
            if not bars or entry is None:
                tprint("term.live.test_blocked", cfg, symbol=symbol,
                       reason="could not fetch XAUUSD bars/price")
                return None
            strat = build_strategy(desk, symbol=symbol, cfg=cfg)
            try:
                sig_action, _sig_reason, levels = strat.signal(bars)
            except Exception as exc:  # noqa: BLE001 — tin hieu loi thi BUY
                sig_action, levels = "HOLD", None
            action = sig_action if sig_action in ("BUY", "SELL") else "BUY"
            if not levels:
                atr_val = (getattr(strat, "last_context", None)
                           or {}).get("atr")
                if atr_val is None:
                    # HOLD som (vd RSI cuc doan o thi truong di ngang):
                    # signal() tra ve truoc khi tinh context nen
                    # last_context khong co ATR — tinh ATR truc tiep
                    # tu nen de lenh THU van co SL/TP. Chi anh huong
                    # lenh thu; tin hieu thuong khong dung duong nay.
                    try:
                        from .models.quant import atr as _atr_fn
                        atr_val = _atr_fn(
                            [b["high"] for b in bars],
                            [b["low"] for b in bars],
                            [b["close"] for b in bars],
                            int(strat.params.get("atr_period", 14)))
                    except Exception:  # noqa: BLE001 — khong tinh duoc thi chan
                        atr_val = None
                levels = (strat.levels_for_entry(action, entry, atr_val)
                          if atr_val else None)
            if not levels:
                tprint("term.live.test_blocked", cfg, symbol=symbol,
                       reason="could not compute SL/TP from ATR")
                return None
            sl, tp = levels["sl"], levels["tp"]
            broker_symbol = symbol
            _broker_fn = getattr(feed, "broker_symbol", None)
            if callable(_broker_fn):
                try:
                    _resolved = _broker_fn(symbol)
                except Exception:  # noqa: BLE001 — roi xuong ten chuan
                    _resolved = None
                if _resolved:
                    broker_symbol = _resolved
            margin_ok, margin_msg = check_margin(
                mt5, symbol, TEST_VOLUME, entry, account,
                broker_symbol=broker_symbol)
            if not margin_ok:
                tprint("term.live.test_blocked", cfg, symbol=symbol,
                       reason=f"insufficient margin: {margin_msg}")
                return None
            contract = CONTRACT_SIZES.get(desk, 100)
            risk_usd = round(TEST_VOLUME * contract * abs(entry - sl), 2)
            manager = ((cfg.get("fund") or {}).get("desks", {})
                       .get(desk, {}).get("manager", ""))
            when = now or datetime.now(timezone.utc)
            pending_id = store.create(
                {"desk": desk, "manager": manager, "symbol": symbol,
                 "action": action, "entry": entry, "sl": sl, "tp": tp,
                 "volume": TEST_VOLUME, "risk_usd": risk_usd,
                 "test": True,
                 # Phase D: nhu pending thuong — de listener ghi
                 # so vi the dung khi lenh thu khop.
                 "signal_bar_time": bars[-1]["time"] if bars else None,
                 "atr": levels.get("atr")},
                ttl_min=_pending_ttl_min(cfg))
            log_decision(
                symbol, "RECOMMENDED",
                f"[TEST] RECOMMENDED {action} {symbol} {TEST_VOLUME} lot "
                f"@ {entry} (SL {sl}, TP {tp}) [test order, awaiting "
                f"confirmation, pending {pending_id}]",
                desk=desk, manager=manager)
            tprint("term.live.test_sent", cfg, action=action, symbol=symbol,
                   vol=TEST_VOLUME, entry=entry, pending_id=pending_id)
            result = {"symbol": symbol, "action": action,
                      "status": "RECOMMENDED",
                      "reason": ("TEST MODE — test recommendation, "
                                 "signal gates bypassed"),
                      "volume": TEST_VOLUME, "price": entry, "sl": sl,
                      "tp": tp, "risk_usd": risk_usd, "manager": manager,
                      "time": when.isoformat(), "fa_note": "TEST MODE",
                      "size_scale": 1.0, "pending_id": pending_id,
                      "test": True}
            _maybe_send_alert(cfg, desk, result, telegram,
                              node_guard=node_guard)
            return result
        finally:
            _close_feed(feed)
    except Exception as exc:  # noqa: BLE001 — lenh thu loi khong crash live
        tprint("term.live.test_blocked", cfg, symbol=symbol, reason=str(exc))
        return None


# --- Lich lech pha da symbol (muc 90 — live da symbol; muc 91 —
# chi tinh cac symbol DUOC live theo live.enabled_symbols) ---
# Moi desk chay 1 process live rieng; cac symbol live dung chung 1
# MT5 terminal, 1 file decisions/equity-state.json (guard + vi the),
# 1 file decisions/pending-orders.json va cung day TA-sync len
# GitHub.
# De cac symbol KHONG bat dau cung 1 thoi diem (tranh dung nhau o
# cac tai nguyen dung chung do), moi symbol co 1 offset co dinh
# trong chu ky M15: symbol thu i (theo thu tu desk trong
# capital.active_desks, roi thu tu symbol trong data.symbols — chi
# cac symbol duoc live, muc 91) chay o moc bien nen + i *
# live.stagger_step_seconds (mac dinh 60s). Offset la CO DINH theo
# config — khong lech theo thoi gian chay (no drift): vong lap luon
# can theo moc bien + offset tren dong ho tuong.
STAGGER_DEFAULT_STEP_SECONDS = 60


def symbol_schedule(cfg, desks=None):
    """Lich lech pha {symbol: offset_giay} (muc 90 + 91).

    Thu tu: desk theo `desks` (mac dinh capital.active_desks), symbol
    theo data.symbols[desk] — chi cac symbol DUOC live
    (live.enabled_symbols, muc 91) moi co moc. Khoa
    live.symbol_offsets_seconds trong config ghi de offset cua tung
    symbol. Offset am hoac >= chu ky (live.interval_min) la loi cau
    hinh — raise ValueError LOUD.
    """
    live_cfg = _live_cfg(cfg)
    try:
        step = int(live_cfg.get("stagger_step_seconds",
                                STAGGER_DEFAULT_STEP_SECONDS))
    except (TypeError, ValueError):
        step = STAGGER_DEFAULT_STEP_SECONDS
    overrides = live_cfg.get("symbol_offsets_seconds") or {}
    if desks is None:
        desks = active_live_desks(cfg)
    data_symbols = (cfg.get("data") or {}).get("symbols") or {}
    schedule = {}
    idx = 0
    for desk in desks:
        # Chi symbol DUOC live moi co moc lech pha (muc 91): symbol
        # ngoai live.enabled_symbols khong chay nen khong chiem moc.
        for symbol in _filter_live_symbols(
                cfg, data_symbols.get(desk) or []):
            if symbol in schedule:
                continue
            raw = overrides.get(symbol, idx * step)
            try:
                schedule[symbol] = int(raw)
            except (TypeError, ValueError):
                raise ValueError(
                    f"live.symbol_offsets_seconds[{symbol!r}] khong "
                    f"phai so giay: {raw!r}")
            idx += 1
    interval_s = int(live_cfg.get("interval_min", 15)) * 60
    for symbol, offset in schedule.items():
        if offset < 0 or offset >= interval_s:
            raise ValueError(
                f"Offset lech pha cua {symbol} la {offset}s — phai "
                f"nam trong [0, {interval_s}) giay cua chu ky "
                f"{live_cfg.get('interval_min', 15)} phut (muc 90)")
    return schedule


def desk_start_offset(cfg, desk, schedule=None):
    """Offset bat dau cua 1 desk = offset nho nhat trong cac symbol
    cua desk (0 neu desk khong co symbol trong lich)."""
    schedule = symbol_schedule(cfg) if schedule is None else schedule
    symbols = (cfg.get("data") or {}).get("symbols", {}).get(desk) or []
    offsets = [schedule[s] for s in symbols if s in schedule]
    return min(offsets) if offsets else 0


class _ObserveCloseStore:
    """PendingCloseStore gia cho observe mode (Phase B).

    Review danh muc van danh gia + dem ben vung mau thuan y het
    duong that, nhung create() KHONG ghi record bam duoc: chi ghi
    OBSERVE-WOULD-CLOSE-EARLY vao decisions log va giu ban ghi
    trong bo nho (de pending_for_ticket chan tao trung trong cung
    tien trinh, giong store that). Khong file, khong Telegram.
    """

    def __init__(self, desk="", manager="",
                 action="OBSERVE-WOULD-CLOSE-EARLY", tag="observe"):
        self._desk = desk
        self._manager = manager
        self._action = action
        self._tag = tag
        self._by_ticket = {}

    def pending_for_ticket(self, ticket, now=None):
        return self._by_ticket.get(str(ticket))

    def create(self, record, ttl_min=15):
        ticket = record.get("ticket")
        close_id = f"{self._tag}-{ticket}"
        self._by_ticket[str(ticket)] = dict(record, id=close_id)
        reasons = "; ".join(record.get("reasons") or [])
        log_would_be(
            record.get("symbol") or "?", self._action,
            f"WOULD RECOMMEND CLOSE ticket #{ticket} "
            f"{record.get('side')} {record.get('volume')} lot: "
            f"{reasons} [{self._tag}: no pending close, "
            "no Telegram]",
            desk=record.get("desk") or self._desk,
            manager=record.get("manager") or self._manager)
        return close_id


def _run_portfolio_review(cfg, desk, symbol, *, feed, mt5, result,
                          manager, telegram=None, now=None,
                          verdict_store=None, timeframe="M15",
                          close_store=None, state_path=None,
                          node_guard=None):
    """Review danh muc vi the mo sau chu ky cua 1 symbol (muc 99).

    Lay TA signal cua chu ky (result["ta_sync"]["ta_signal"], roi
    xuong result["action"]) + nhan dinh PTCB CON TUOI cho symbol
    (qua han verdict_max_age_hours thi coi nhu khong co FA — giong
    cong FA cua lenh moi), roi giao cho portfolio_review: doc vi the
    mo tren MT5, ghi decisions log PORTFOLIO-REVIEW tung vi the, gui
    Telegram dong som / watch theo canh. Gui Telegram dung ham tiem
    vao cua chu ky neu co (nhu _maybe_send_alert), khong thi
    telegram.send_message khi telegram.enabled bat. Loi o day chi
    duoc ghi log o diem goi — ham nay tu nuot loi doc verdict /
    dung chien luoc, con run_portfolio_review khong raise vi doc
    vi the.
    """
    ta_signal = (result.get("ta_sync") or {}).get("ta_signal") \
        or result.get("action")
    verdict = None
    try:
        candidate = load_verdict_for_symbol(verdict_store, symbol, desk)
    except (ValueError, OSError):
        candidate = None
    if candidate is not None:
        age = _verdict_age_hours(candidate)
        try:
            max_age = float(((cfg or {}).get("synthesis") or {}).get(
                "verdict_max_age_hours", 24))
        except (TypeError, ValueError):
            max_age = 24.0
        if age is None or age <= max_age:
            verdict = candidate
    try:
        strat = build_strategy(desk, symbol=symbol, cfg=cfg)
        max_hold = int((strat.params or {}).get("max_hold_bars") or 0)
    except Exception:  # noqa: BLE001 — khong lay duoc thi bo watch tuoi
        max_hold = 0
    send = None
    if telegram is not None:
        send = telegram
    elif telegram_mod.telegram_enabled(cfg):
        def send(text, reply_markup=None):
            return telegram_mod.send_message(
                text, cfg=cfg, reply_markup=reply_markup)
    # Observe mode (Phase B): review van chay + ghi PORTFOLIO-
    # REVIEW nhu that, nhung khong gui Telegram va khong tao
    # pending close bam duoc (store gia trong bo nho ghi would-be).
    if observe_enabled(cfg):
        send = None
        if close_store is None:
            close_store = _ObserveCloseStore(desk=desk, manager=manager)
    # Node guard (Phase C): node nhuong review chi de ghi log —
    # khong Telegram, khong pending close bam duoc (node active
    # la nguoi de xuat dong duy nhat).
    if node_guard is not None and not node_guard.allows("orders"):
        send = None
        if close_store is None:
            close_store = _ObserveCloseStore(
                desk=desk, manager=manager,
                action="NODE-GUARD-WOULD-CLOSE-EARLY",
                tag="node-guard")
    # Muc 100: P/L da thuc hien hom nay cho leo thang tong lo ngay —
    # CUNG nguon risk.today_pnl_from_log ma khoa lo ngay 3% dung
    # (khong dung tracker thu hai). Doc loi -> None -> review bo qua
    # leo thang lang le (dong log PORTFOLIO-REVIEW ghi ro).
    try:
        # Phase C: + baseline adoption (MT5 realized hom nay ma
        # log cua node nay chua co sau chuyen node).
        realized_today = adoption_mod.effective_realized_today(
            today_pnl_from_log())
    except Exception:  # noqa: BLE001 — nguon loi thi bo leo thang
        realized_today = None
    return portfolio_review.run_portfolio_review(
        cfg, desk, symbol, mt5=mt5, feed=feed, ta_signal=ta_signal,
        fa_verdict=verdict, manager=manager, now=now,
        close_store=close_store, state_path=state_path, send=send,
        max_hold_bars=max_hold,
        bar_minutes=portfolio_review.bar_minutes_for_timeframe(timeframe),
        contract_size=CONTRACT_SIZES.get(desk, 100000),
        realized_today=realized_today)


def _run_long_break_flat(cfg, desk, symbol, *, feed, mt5, account=None,
                         server=None, manager="", telegram=None,
                         now=None, node_guard=None):
    """Tat toan cuong buc truoc quang nghi dai cho 1 symbol (muc 104).

    Chay ngay sau review danh muc cua chu ky: neu thoi gian ET dang
    trong cua so dong truoc 1 quang nghi > 2 gio (dong cua Thu Sau /
    le My dong som / toi truoc ngay nghi ca ngay) thi dong MOI vi the
    mo cua symbol — TU DONG, khong cho bam nut (co che tuan thu luat
    funded Standard cua FTMO, khac dong som de xuat muc 99). Gui tin
    Telegram dung CUNG duong gui nhu review danh muc (ham tiem vao
    cua chu ky, khong thi telegram.send_message khi bat) — tin thong
    tin nhu WATCH, khong nut. Loi o day chi ghi log o diem goi —
    run_long_break_flat tu nuot loi dong tung vi the.
    """
    send = None
    if telegram is not None:
        send = telegram
    elif telegram_mod.telegram_enabled(cfg):
        def send(text, reply_markup=None):
            return telegram_mod.send_message(
                text, cfg=cfg, reply_markup=reply_markup)
    # Observe mode (Phase B): rule 104 van danh gia cua so tat toan,
    # close_position bi chan o execution (ghi OBSERVE-WOULD-CLOSE),
    # tin thong bao Telegram bi tat.
    if observe_enabled(cfg):
        send = None
    # Node guard (Phase C): node nhuong khong thuc thi rule 104 —
    # node active dong. Danh gia cua so + ghi log bo qua de audit
    # thay cua so da kich hoat.
    if node_guard is not None and not node_guard.allows("rule104"):
        pcfg = long_break_flat.long_break_cfg(cfg, symbol)
        brk = long_break_flat.flat_break_at(now, pcfg) \
            if pcfg["enabled"] else None
        if brk is not None:
            broker_symbol = symbol
            broker_fn = getattr(feed, "broker_symbol", None) \
                if feed else None
            if callable(broker_fn):
                try:
                    resolved = broker_fn(symbol)
                except Exception:  # noqa: BLE001
                    resolved = None
                if resolved:
                    broker_symbol = resolved
            open_positions = portfolio_review.read_open_positions(
                mt5, symbol, broker_symbol)
            if open_positions:
                log_decision(
                    symbol, "NODE-GUARD-RULE104-SKIPPED",
                    f"Rule 104 flat window active ({brk['label']}) "
                    f"with {len(open_positions)} open position(s), "
                    f"but node {node_guard.node_id} is "
                    f"{node_guard.role} — the active node performs "
                    "the closes.",
                    desk=desk, manager=manager)
        return []
    return long_break_flat.run_long_break_flat(
        cfg, desk, symbol, mt5=mt5, feed=feed, manager=manager,
        now=now, send=send, account_info=account, server=server)


def run_live_cycle(cfg, desk, *, symbols=None, timeframe="M15",
                   mt5_module=None, telegram=None, feed_factory=None,
                   volume=None, now=None, verdict_store=None,
                   recommend_only=False, pending_store=None,
                   pending_close_store=None, review_state_path=None,
                   raw_post_state_path=None,
                   test_mode=False, symbol_offsets=None,
                   cycle_epoch=None, sleep_fn=None, now_fn=None,
                   node_guard=None, adopt=False):
    """Chay 1 chu ky live: moi symbol cua desk, 60 nen M15.

    Tra tong ket {desk, timeframe, started_at, results[], n_traded,
    n_recommended, n_blocked, errors[]}. Loi 1 symbol (mo feed, lay nen,
    dat lenh) chi ghi vao errors[] + in log, khong crash chu ky. Tren may
    khong co MT5, moi symbol deu loi ImportError va chu ky tra ve errors
    (nguoi goi in loi sach, khong traceback).
    recommend_only: True thi ep che do khuyen nghi cho ca chu ky (co
    `live --recommend-only`); pending_store: PendingOrderStore truyen
    vao (de test). pending_close_store / review_state_path (muc 99):
    store khuyen nghi dong som + file state review danh muc truyen
    vao (de test); mac dinh file that trong decisions/.
    Von live (muc 75): khi capital.use_demo_balance bat, von desk
    giai tu SO DU DEMO doc duoc o lan mo feed dau tien — khong doc
    duoc thi GIU ca chu ky (khong phat khuyen nghi, ghi loi tung
    symbol, thu lai chu ky sau), KHONG roi ve von mo phong.
    test_mode: True thi gui 1 khuyen nghi THU cho XAUUSD o dau chu ky
    (xem send_test_recommendation); ket qua o khoa "test_recommendation"
    cua tong ket (None neu khong gui duoc).
    raw_post_state_path (muc 105): file state tin TA tho tuy chon
    (mac dinh decisions/ta-raw-post-state.json); de test.
    symbol_offsets / cycle_epoch (muc 90): lich lech pha — neu
    cycle_epoch (epoch giay cua moc bat dau chu ky da can chinh) va
    symbol_offsets {symbol: giay} duoc truyen, moi symbol cho toi
    cycle_epoch + offset cua no roi moi bat dau (sleep_fn / now_fn
    la diem tiem cho test; mac dinh time.sleep / time.time). Khong
    truyen thi chay ngay nhu cu.
    """
    timeframe = timeframe or _live_cfg(cfg).get("timeframe", "M15")
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError(
            f"Khung thoi gian khong ho tro: {timeframe!r} "
            f"(chon trong {sorted(SUPPORTED_TIMEFRAMES)})")
    symbols = _desk_symbols(cfg, desk) if symbols is None else list(symbols)
    if not symbols:
        raise ValueError(f"Chua cau hinh symbol cho desk {desk!r} trong config.yaml")
    started_at = datetime.now(timezone.utc).isoformat()
    if observe_enabled(cfg):
        print(f"[OBSERVE] {observe_banner(cfg)}", flush=True)
    # Node guard (Phase C): lam moi heartbeat dau chu ky (throttle
    # 60s trong guard). claimed_now -> adoption chay o chu ky nay.
    guard_decision = None
    if node_guard is not None:
        set_active_guard(node_guard)
        guard_decision = node_guard.refresh()
        if guard_decision.get("claimed_now"):
            adopt = True
        if guard_decision["role"] != "active":
            print(f"[node-guard] node {node_guard.node_id} is "
                  f"{guard_decision['role']}: "
                  f"{guard_decision['reason']} — trading functions "
                  "refused this cycle.", flush=True)
    # Che do TEST (muc 76): gui khuyen nghi thu TRUOC khi chay chu ky —
    # doc lap voi von desk (volume co dinh 0,01 lot) va voi ket qua
    # cua tung symbol.
    test_result = None
    if test_mode_enabled(test_mode):
        test_result = send_test_recommendation(
            cfg, feed_factory=feed_factory, mt5_module=mt5_module,
            pending_store=pending_store, telegram=telegram, now=now,
            node_guard=node_guard)
    # Von live (muc 75): muc capital.use_demo_balance TAT thi giai von
    # tu config ngay (hanh vi cu); BAT thi giai von tu so du demo o lan
    # mo feed dau tien trong vong lap (can account moi co balance).
    guard = positions = None
    per_symbol_cap = None
    capital_resolved = False
    resolved_total = resolved_caps = None
    if not use_demo_balance(cfg):
        desk_cap = Portfolio.from_config(cfg).desks[desk].capital_usd
        per_symbol_cap = split_desk_capital(desk_cap, len(symbols))
        capital_resolved = True
    strategies = build_strategies(cfg.get("strategy"))
    manager = cfg["fund"]["desks"][desk]["manager"]
    # Kill switch (Phase F): kiem tra DAU chu ky. Neu bat thi chu ky van
    # chay — moi symbol van duoc doi chieu vi the mo (process_symbol
    # buoc 1) — nhung khong mo lenh moi nao (gate 2b trong
    # process_symbol). Ghi log + audit de truy vet.
    ks_engaged = is_engaged()
    if ks_engaged:
        ks = kill_switch_status()
        tprint("term.live.kill_switch_on", cfg, reason=ks['reason'] or term("term.live.unknown_reason", cfg), by=ks['by'] or term("term.live.unknown_by", cfg), at=ks['engaged_at'])
        log_decision("LIVE", "KILL-SWITCH-ENGAGED",
                     f"Kill switch on (reason: {ks['reason'] or '?'}) — "
                     "cycle only reconciles open positions, no new orders",
                     desk=desk, manager=manager)
    try:
        audit_mod.log_event(
            "LIVE_CYCLE_STARTED",
            {"desk": desk, "timeframe": timeframe,
             "kill_switch_engaged": ks_engaged})
    except OSError:  # noqa: BLE001 — audit loi khong crash chu ky
        pass
    results, errors = [], []
    # Keo verdict dau chu ky (ong chu 2026-12-16: canh timing theo
    # lich FA — vong co dinh HH:05 + FA kich hoat boi tin hieu TA;
    # keo o dau moi chu ky M15 de verdict vua len GitHub duoc dung
    # ngay chu ky ke tiep, thay vi cho moc :00/:30 cua verdict-watch).
    # Loi keo khong crash chu ky: kho cu + cong tuoi verdict xu ly.
    if _verdict_pull_at_cycle_start(cfg):
        try:
            from .verdict_auto import cmd_verdict_pull_all
            cmd_verdict_pull_all(cfg)
        except Exception as exc:  # noqa: BLE001 — pull loi thi dung kho cu
            print(f"[verdict-pull] cycle-start pull failed: {exc}",
                  flush=True)
    for symbol in symbols:
        # Lech pha theo symbol (muc 90): cho toi moc cua symbol nay
        # trong chu ky (cycle_epoch + offset) neu chua toi — cac
        # symbol/desk khac nhau khong bat dau cung 1 thoi diem,
        # tranh dung nhau o MT5 va cac file state dung chung.
        if cycle_epoch is not None and symbol_offsets:
            target = cycle_epoch + float(symbol_offsets.get(symbol, 0))
            now_s = (now_fn or time.time)()
            if now_s < target:
                (sleep_fn or time.sleep)(target - now_s)
        tprint("term.live.symbol_header", cfg, symbol=symbol, risk=f"{risk_pct_for_symbol(cfg, symbol):g}")
        try:
            feed, mt5, account, server = _open_mt5_feed(
                cfg, desk, symbol, timeframe, mt5_module, feed_factory)
        except (ImportError, ConnectionError, ValueError) as exc:
            tprint("term.live.symbol_error", cfg, symbol=symbol, exc=exc)
            errors.append({"symbol": symbol, "error": str(exc)})
            continue
        try:
            if account is not None:
                allowed, via_flag = account_gate(cfg, mt5, account,
                                                 server)
                if not allowed:
                    reason = ("REFUSED: the logged-in MT5 account is NOT a demo "
                              f"(server={server!r}). Demo only.")
                    tprint("term.live.symbol_error", cfg, symbol=symbol, exc=reason)
                    errors.append({"symbol": symbol, "error": reason})
                    continue
                if via_flag:
                    # Muc 95: tai khoan that duoc chap nhan qua
                    # allow_non_demo cua ho so broker dang dung —
                    # canh bao LOUD tren terminal + ghi decisions log.
                    tprint("term.live.non_demo_accepted", cfg,
                           broker=active_broker_id(cfg) or "?")
                    log_decision(
                        symbol, "NON-DEMO-ACCEPTED",
                        "WARNING: non-demo (funded/real) account "
                        "accepted via profile flag allow_non_demo "
                        f"— broker: {active_broker_id(cfg) or '?'}",
                        desk=desk, manager=manager)
            # Von live (muc 75): giai von tu so du demo o lan mo feed
            # dau tien; khong doc duoc thi GIU symbol nay (khong phat
            # khuyen nghi), thu lai o symbol/chu ky sau.
            if not capital_resolved:
                resolved_total, resolved_caps = resolve_live_capital(
                    cfg, account)
                if resolved_total is None:
                    tprint("term.live.demo_balance_unreadable", cfg,
                           symbol=symbol)
                    errors.append({
                        "symbol": symbol,
                        "error": ("khong doc duoc so du tai khoan MT5 — "
                                  "giu, khong phat khuyen nghi")})
                    continue
                desk_cap = resolved_caps.get(
                    desk, resolved_total / max(1, len(resolved_caps)))
                per_symbol_cap = split_desk_capital(desk_cap, len(symbols))
                capital_resolved = True
                tprint("term.live.demo_balance", cfg,
                       balance=f"{resolved_total:.0f}",
                       desk_cap=f"{desk_cap:.0f}", n=len(resolved_caps))
            # State von/vi the MO NHAT truoc moi symbol (muc 90):
            # nhieu process desk chay song song cung ghi
            # decisions/equity-state.json — doc lai ngay truoc khi xu
            # ly de thay thay doi process khac vua luu, thay vi ghi
            # de len no bang snapshot tu dau chu ky khi save.
            if use_demo_balance(cfg):
                guard, positions = load_guard_and_positions(
                    cfg, fund_total=resolved_total,
                    desk_capitals=resolved_caps,
                    account_key=account_identity(cfg, account, server))
            else:
                guard, positions = load_guard_and_positions(
                    cfg, account_key=account_identity(cfg, account, server))
            # Startup adoption (Phase C): node vua claim (hoac chu
            # ky dau cua vong lap) dung lai so vi the tu MT5 —
            # vi the node kia mo duoc nhan vao book, guard neo lai
            # theo so du that, baseline lo ngay gieo tu deal MT5.
            if adopt:
                broker_symbol = symbol
                broker_fn = getattr(feed, "broker_symbol", None)
                if callable(broker_fn):
                    try:
                        resolved_broker = broker_fn(symbol)
                    except Exception:  # noqa: BLE001
                        resolved_broker = None
                    if resolved_broker:
                        broker_symbol = resolved_broker
                try:
                    report = adoption_mod.adopt_symbol_positions(
                        cfg, desk, symbol, mt5=mt5,
                        broker_symbol=broker_symbol, guard=guard,
                        positions=positions, now=now)
                except Exception as exc:  # noqa: BLE001 — adoption loi khong hong chu ky
                    tprint("term.live.symbol_error_skip", cfg,
                           symbol=symbol, exc=f"adoption: {exc}")
                    report = None
                if report and report.get("changed"):
                    if adoption_mod.reanchor_guard(
                            guard, report.get("balance"),
                            resolved_caps):
                        log_decision(
                            symbol, "ADOPT-GUARD-REANCHORED",
                            f"Drawdown guard re-anchored to live "
                            f"balance {report.get('balance'):.2f} "
                            "USD at startup adoption.",
                            desk=desk, manager=manager)
                    adoption_mod.write_day_loss_baseline(
                        report.get("realized_today_usd"),
                        today_pnl_from_log(), now=now)
                    try:
                        save_guard_and_positions(guard, positions)
                    except Exception as exc:  # noqa: BLE001
                        tprint("term.live.state_save_warn", cfg,
                               symbol=symbol, exc=exc)
            result = process_symbol(
                cfg, desk, symbol, feed=feed, mt5=mt5, account=account,
                server=server, manager=manager, guard=guard,
                positions=positions, volume=volume,
                per_symbol_cap=per_symbol_cap, strategies=strategies,
                now=now, verdict_store=verdict_store,
                recommend_only=recommend_only,
                pending_store=pending_store, node_guard=node_guard)
            results.append(result)
            # TA sync (muc 83): day ket qua TA cua chu ky nay len GitHub
            # (latest moi chu ky, file dated khi su kien quyet dinh).
            # NGOAI duong quyet dinh giao dich — sync loi khong bao gio
            # lam hong chu ky (sync_result tu bat het loi).
            try:
                # Node guard (Phase C): node nhuong khong ghi TA
                # record len GitHub (local mirror van ghi).
                ta_sync.sync_result(
                    cfg, desk, result,
                    push_allowed=(node_guard is None
                                  or node_guard.allows("ta_write")))
            except Exception:  # noqa: BLE001 — phong thu lop cuoi
                pass
            # Tin TA tho len Telegram: ban ghi tung symbol da vao
            # local mirror qua TA sync o tren; tin tong hop 3
            # symbol (Rule 112) dang 1 lan sau vong lap symbol cua
            # desk vang (xem cuoi run_live_cycle).
            # Quan ly danh muc (muc 99): Yuling review vi the dang mo
            # ngay sau khi tong hop TA+FA cua chu ky — de xuat dong
            # som khi tin hieu mau thuan voi vi the. NGOAI duong quyet
            # dinh: loi review khong bao gio lam hong chu ky.
            try:
                _run_portfolio_review(
                    cfg, desk, symbol, feed=feed, mt5=mt5, result=result,
                    manager=manager, telegram=telegram, now=now,
                    verdict_store=verdict_store, timeframe=timeframe,
                    close_store=pending_close_store,
                    state_path=review_state_path, node_guard=node_guard)
            except Exception as exc:  # noqa: BLE001 — phong thu lop cuoi
                tprint("term.live.portfolio_review_warn", cfg,
                       symbol=symbol, exc=exc)
            # Tat toan truoc quang nghi dai (muc 104): dong cuong buc
            # moi vi the mo khi dang trong cua so truoc quang nghi
            # > 2 gio (cuoi tuan / nghi le dai) — tuan thu luat FTMO
            # funded Standard, TU DONG khong cho duyet. NGOAI duong
            # quyet dinh: loi o day khong bao gio lam hong chu ky.
            try:
                _run_long_break_flat(
                    cfg, desk, symbol, feed=feed, mt5=mt5,
                    account=account, server=server, manager=manager,
                    telegram=telegram, now=now, node_guard=node_guard)
            except Exception as exc:  # noqa: BLE001 — phong thu lop cuoi
                tprint("term.live.long_break_flat_warn", cfg,
                       symbol=symbol, exc=exc)
            try:
                save_guard_and_positions(guard, positions)
            except Exception as exc:  # noqa: BLE001 — khong crash chu ky vi ghi state
                tprint("term.live.state_save_warn", cfg, symbol=symbol, exc=exc)
            _maybe_send_alert(cfg, desk, result, telegram,
                              node_guard=node_guard)
        except Exception as exc:  # noqa: BLE001 — 1 symbol loi khong crash chu ky
            tprint("term.live.symbol_error_skip", cfg, symbol=symbol, exc=exc)
            errors.append({"symbol": symbol, "error": str(exc)})
        finally:
            _close_feed(feed)
    # Rule 112: tin TA tong hop Aura moi chu ky M15 — desk vang
    # dang 1 tin gom XAUUSD (hien mac dinh) + EURUSD/AUDUSD trong
    # blockquote mo rong, doc ban ghi forex tu local mirror theo
    # symbol. NGOAI duong quyet dinh giao dich — loi dang khong
    # bao gio lam hong chu ky.
    try:
        if node_guard is None or node_guard.allows("ta_write"):
            records = {}
            for r in results:
                rec = r.get("ta_sync") if isinstance(r, dict) else None
                if isinstance(rec, dict) and rec.get("symbol"):
                    records[str(rec["symbol"]).upper()] = rec
            if "XAUUSD" in records:
                for sym in ("EURUSD", "AUDUSD"):
                    if sym not in records:
                        mirror = ta_sync.read_symbol_mirror(sym)
                        if isinstance(mirror, dict):
                            records[sym] = mirror
                ta_raw_post.post_combined_ta(
                    cfg, records, telegram=telegram,
                    state_path=raw_post_state_path)
    except Exception:  # noqa: BLE001 — phong thu lop cuoi
        pass
    n_traded = sum(1 for r in results if r["status"] == "TRADED")
    n_recommended = sum(1 for r in results if r["status"] == "RECOMMENDED")
    n_blocked = sum(1 for r in results
                    if str(r["status"]).startswith("BLOCKED-"))
    n_observe = sum(1 for r in results
                    if str(r["status"]).startswith("OBSERVE-"))
    # Audit ket thuc chu ky — chi ghi khi chu ky co giao dich, co khuyen
    # nghi cho xac nhan, co lenh bi chan, hoac kill switch dang bat
    # (tranh spam chu ky HOLD).
    if n_traded or n_recommended or n_blocked or n_observe or ks_engaged:
        try:
            audit_mod.log_event(
                "LIVE_CYCLE_STOPPED",
                {"desk": desk, "timeframe": timeframe,
                 "n_traded": n_traded, "n_recommended": n_recommended,
                 "n_blocked": n_blocked, "n_observe": n_observe,
                 "n_errors": len(errors),
                 "kill_switch_engaged": ks_engaged})
        except OSError:  # noqa: BLE001 — audit loi khong crash chu ky
            pass
    summary = {"desk": desk, "timeframe": timeframe,
               "started_at": started_at, "results": results,
               "n_traded": n_traded, "n_recommended": n_recommended,
               "n_blocked": n_blocked, "n_observe": n_observe,
               "observe": observe_enabled(cfg),
               "node_guard": (dict(guard_decision)
                              if guard_decision else None),
               "errors": errors, "kill_switch_engaged": ks_engaged,
               "test_recommendation": test_result}
    tprint("term.live.cycle_summary", cfg, desk=desk, timeframe=timeframe, traded=n_traded, recommended=n_recommended, blocked=n_blocked, errors=len(errors))
    return summary


def _seconds_until_next_boundary(interval_min, now=None, offset_seconds=0):
    """So giay toi bien nen tiep theo (moc :00/:15/:30/:45 voi M15).

    Tinh theo dong ho: neu dang dung dung bien thi cho tron 1 khoang,
    tranh chay 2 chu ky lien nhau. offset_seconds (muc 90): bien duoc
    lech di offset giay (moc la bien + offset); mac dinh 0 = hanh vi
    cu.
    """
    now = now or datetime.now()
    step = int(interval_min) * 60
    elapsed = (now.timestamp() - float(offset_seconds)) % step
    return step - elapsed if elapsed else step


def _aligned_start_epoch(interval_min, offset_seconds, now_s):
    """Moc bat dau chu ky da can chinh (epoch giay, muc 90): thoi
    diem nho nhat >= now_s sao cho (moc - offset) la boi cua
    interval. now_s dung ngay tren moc thi tra chinh now_s (bat dau
    ngay, khong cho them 1 chu ky)."""
    step = int(interval_min) * 60
    base = float(now_s) - float(offset_seconds)
    rem = base % step
    if rem == 0:
        return float(now_s)
    return float(now_s) + (step - rem)


def run_live_loop(cfg, desk, *, symbols=None, timeframe="M15",
                  interval_min=15, max_cycles=None, mt5_module=None,
                  telegram=None, feed_factory=None, volume=None,
                  sleep_fn=None, recommend_only=False, pending_store=None,
                  raw_post_state_path=None,
                  test_mode=False, offset_seconds=0, symbol_offsets=None,
                  now_fn=None, node_guard=None,
                  guard_wait_max_s=None):
    """Lap chu ky live toi bien nen tiep theo, cho toi khi dung.

    interval_min: so phut giua 2 chu ky (mac dinh 15 — bien nen M15).
    max_cycles: so chu ky toi da (de test/dung; None = chay mai toi khi
    user Ctrl+C — KeyboardInterrupt lan ra ngoai cho lenh `live` bat).
    Loi lay feed o 1 chu ky thi bo chu ky do, khong crash vong lap.
    recommend_only / pending_store: chuyen thang xuong run_live_cycle
    (xem docstring o do).
    raw_post_state_path (muc 105): file state tin TA tho tuy chon,
    chuyen thang xuong run_live_cycle (de test).
    offset_seconds / symbol_offsets (muc 90 — lich lech pha): khi
    offset_seconds > 0 hoac symbol_offsets duoc truyen, vong lap chay
    che do CAN CHINH: moi chu ky bat dau tai moc bien nen +
    offset_seconds tren dong ho tuong (chu ky 1 cung cho toi moc
    dau tien, khong chay ngay), va run_live_cycle nhan cycle_epoch
    + symbol_offsets (offset TUONG DOI theo desk) de tung symbol
    cho toi moc cua no. Khong truyen (mac dinh) thi giu hanh vi cu:
    chu ky 1 chay ngay, cac chu ky sau can bien nen.
    test_mode: True thi gui 1 khuyen nghi THU cho XAUUSD DUY NHAT 1
    lan luc khoi dong vong lap (xem send_test_recommendation) — cac
    chu ky sau chay binh thuong; ket qua gan vao tong ket chu ky dau.
    Tra list tong ket cac chu ky da chay.
    """
    if interval_min is None:
        interval_min = _live_cfg(cfg).get("interval_min", 15)
    interval_min = int(interval_min)
    if interval_min <= 0:
        raise ValueError(f"--interval-min phai > 0 (nhan {interval_min!r})")
    if max_cycles is not None and int(max_cycles) <= 0:
        raise ValueError(f"--max-cycles phai > 0 (nhan {max_cycles!r})")
    sleep = sleep_fn or time.sleep
    # Node guard (Phase C): vong lap live la PRIMARY — claim
    # heartbeat luc khoi dong (cho + kiem tra lai neu node kia
    # dang active), adoption o chu ky dau sau claim, release khi
    # dung sach. Khong token / guard tat -> None (hanh vi cu).
    if node_guard is None:
        node_guard = build_node_guard(cfg, primary=True)
    if node_guard is not None:
        set_active_guard(node_guard)
        wait_for_active(node_guard, sleep_fn=sleep,
                        max_wait_s=guard_wait_max_s)
    # Che do TEST (muc 76): gui khuyen nghi thu 1 lan duy nhat luc
    # khoi dong vong lap — khong gui lai moi chu ky.
    test_result = None
    if test_mode_enabled(test_mode):
        test_result = send_test_recommendation(
            cfg, feed_factory=feed_factory, mt5_module=mt5_module,
            pending_store=pending_store, telegram=telegram,
            node_guard=node_guard)
    summaries = []
    cycle_no = 0
    aligned = bool(offset_seconds) or bool(symbol_offsets)
    # Mini-cycle khi verdict moi toi (ong chu 2026-12-16): giua hai
    # chu ky M15, neu verdict moi len cho symbol dang bi FA chan,
    # chay ngay mot chu ky nho cho symbol do de khuyen nghi len
    # Zenith trong vai phut thay vi cho chu ky sau.
    _last_results = {}
    _last_versions = {}
    _desk_symbols_cache = None

    def _wait_with_verdict_watch(target_epoch):
        nonlocal _last_results, _last_versions, _desk_symbols_cache
        _pull_counter = 0
        while True:
            now_s = (now_fn or time.time)()
            remaining = target_epoch - now_s
            if remaining <= 0:
                return
            # Lat cat 5 giay khi co symbol dang bi FA chan (verdict
            # moi co the mo cong bat cu luc nao), 20 giay khi khong.
            _any_blocked = any(
                _mini_cycle_eligible(_last_results, s)
                for s in (_desk_symbols_cache or []))
            sleep(min(5.0 if _any_blocked else 20.0, remaining))
            if not _verdict_pull_at_cycle_start(cfg):
                continue
            if _desk_symbols_cache is None:
                _desk_symbols_cache = _desk_symbols(cfg, desk) \
                    if symbols is None else list(symbols)
            # Keo theo nhu cau: khi co symbol bi FA chan, engine tu
            # keo verdict moi 30 giay thay vi cho moc +6/+8 cua
            # verdict-watch — verdict vua len GitHub duoc bat trong
            # <=30 giay. Keo loi thi bo qua, watch van la du phong.
            _pull_counter += 1
            if _any_blocked and _pull_counter % 6 == 0:
                try:
                    from .verdict_auto import cmd_verdict_pull_all
                    cmd_verdict_pull_all(cfg)
                except Exception:  # noqa: BLE001
                    pass
            versions = _verdict_versions(cfg, desk, _desk_symbols_cache)
            for sym, version in versions.items():
                if version is None or version == _last_versions.get(sym):
                    continue
                _last_versions[sym] = version
                if not _mini_cycle_eligible(_last_results, sym):
                    continue
                print(f"[mini-cycle] new verdict for {sym} "
                      f"({version}); re-evaluating", flush=True)
                try:
                    mini = run_live_cycle(
                        cfg, desk, symbols=[sym], timeframe=timeframe,
                        mt5_module=mt5_module, telegram=telegram,
                        feed_factory=feed_factory, volume=volume,
                        recommend_only=recommend_only,
                        pending_store=pending_store,
                        raw_post_state_path=raw_post_state_path,
                        node_guard=node_guard, adopt=False)
                    for res in mini.get("results") or []:
                        _last_results[res.get("symbol")] = res
                except Exception as exc:  # noqa: BLE001
                    print(f"[mini-cycle] {sym} failed: {exc}",
                          flush=True)
    try:
        while max_cycles is None or cycle_no < int(max_cycles):
            cycle_no += 1
            cycle_epoch = None
            if aligned:
                # Can chinh (muc 90): cho toi moc bien + offset cua desk
                # nay roi moi chay chu ky; moc do la cycle_epoch de
                # run_live_cycle lech pha tung symbol ben trong.
                now_s = (now_fn or time.time)()
                cycle_epoch = _aligned_start_epoch(
                    interval_min, offset_seconds, now_s)
                if cycle_epoch > now_s:
                    tprint("term.live.wait_next", cfg,
                           wait=f"{cycle_epoch - now_s:.0f}",
                           timeframe=timeframe)
                    _wait_with_verdict_watch(cycle_epoch)
            tprint("term.live.cycle_header", cfg, cycle=cycle_no, desk=desk)
            try:
                summary = run_live_cycle(
                    cfg, desk, symbols=symbols, timeframe=timeframe,
                    mt5_module=mt5_module, telegram=telegram,
                    feed_factory=feed_factory, volume=volume,
                    recommend_only=recommend_only,
                    pending_store=pending_store,
                    raw_post_state_path=raw_post_state_path,
                    symbol_offsets=symbol_offsets if aligned else None,
                    cycle_epoch=cycle_epoch,
                    sleep_fn=sleep if aligned else None,
                    now_fn=now_fn if aligned else None,
                    node_guard=node_guard,
                    adopt=(cycle_no == 1))
            except Exception as exc:  # noqa: BLE001 — chu ky loi thi bo, chay chu ky sau
                tprint("term.live.cycle_error", cfg, cycle=cycle_no, desk=desk, exc=exc)
                summary = {"desk": desk, "timeframe": timeframe,
                           "started_at": datetime.now(timezone.utc).isoformat(),
                           "results": [], "n_traded": 0, "n_recommended": 0,
                           "n_blocked": 0,
                           "errors": [{"symbol": None, "error": str(exc)}],
                           "test_recommendation": None}
            if cycle_no == 1:
                summary["test_recommendation"] = test_result
            summaries.append(summary)
            for res in summary.get("results") or []:
                _last_results[res.get("symbol")] = res
            if _desk_symbols_cache is None:
                _desk_symbols_cache = _desk_symbols(cfg, desk) \
                    if symbols is None else list(symbols)
            _last_versions = _verdict_versions(
                cfg, desk, _desk_symbols_cache)
            # Node guard (Phase C): bi nhuong giua chung (node
            # kia claim sau khi ta stale/force) -> cho + kiem tra
            # lai truoc chu ky sau, khong chay tiep khi da nhuong.
            guard_state = summary.get("node_guard") or {}
            if (node_guard is not None
                    and guard_state.get("role") == "yielded"):
                wait_for_active(node_guard, sleep_fn=sleep,
                                max_wait_s=guard_wait_max_s)
            if max_cycles is not None and cycle_no >= int(max_cycles):
                break
            if aligned:
                # Moc chu ky sau tinh lai tu dong ho tuong o dau vong —
                # khong cong don thoi gian chay (no drift).
                continue
            wait = _seconds_until_next_boundary(interval_min)
            tprint("term.live.wait_next", cfg, wait=f"{wait:.0f}", timeframe=timeframe)
            _wait_with_verdict_watch((now_fn or time.time)() + wait)

    finally:
        if node_guard is not None:
            node_guard.release()
    return summaries
