#!/usr/bin/env python3
"""DiamondX10 phone TA v2 — second XAUUSD TA source on Android (Termux).

Pure-stdlib Python. Mirrors the live XA-AW1 indicator semantics from
DiamondX10Trading/src/diamondx10/models/quant.py and the XA-AW1
signal gates (incl. the awake-window entry gate 12:15 SGT-12:00 ET,
rule 108/v77), computed on Twelve Data XAU/USD candles. D1 bars are
aggregated from H1 on FTMO server-time (EET/EEST) day boundaries to
match MT5 daily candles. Runs the full market week (Mon 06:00 to
Sat 06:00 SGT, all 3 sessions like the Windows TA; config
"window": "us_morning" restricts it to 08:00-12:00 ET Mon-Fri),
posts to Telegram, alerts on
signal divergence vs the Windows TA record on GitHub and on that
record going stale (once per episode, not every cycle).

Config: config.json next to this file:
  {"twelvedata_api_key": "...", "telegram_bot_token": "...",
   "telegram_chat_id": "...", "mode": "alert|full|both"}

Usage:
  python phone_ta.py                 # window loop
  python phone_ta.py --once          # single cycle now
  python phone_ta.py --once --dry-run
  python phone_ta.py --test-telegram # verify bot + chat config
  python phone_ta.py --once --csv M15.csv H1.csv D1.csv  # offline test
"""
import json
import logging
import logging.handlers
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import node_mode  # noqa: E402 — khoa che do live/TA-only (Phase B)
except Exception:  # noqa: BLE001 — thieu module thi khong khoa
    node_mode = None
GITHUB_TA_URL = ("https://raw.githubusercontent.com/diamondx10/"
                 "DiamondX10Trading/main/ta/xauusd-latest.json")
TD_URL = "https://api.twelvedata.com/time_series"
STATE_PATH = os.path.join(HERE, "state.json")

# XA-AW1 (rule 108, v77) — mirror of config.example.yaml XAUUSD.
P = {
    "sma_fast": 12, "sma_slow": 34,
    "rsi_buy_low": 50, "rsi_buy_high": 70,
    "rsi_sell_low": 30, "rsi_sell_high": 50,
    "rsi_extreme_high": 85, "rsi_extreme_low": 15,
    "adx_min": 35, "min_atr_pct": 0.0003,
    "d1_persist_min": 3, "d1_adx_min": 20,
    "sl_atr_mult": 3.0, "tp_sl_mult": 2.5,
}

# Awake-window gate (XA-AW1): signal-bar hours in SGT and ET whose
# intersection is the entry window 12:15 SGT-12:00 ET.
AWAKE_SGT_HOURS = frozenset([12, 13, 14, 15, 16, 17, 18, 19, 20, 21,
                             22, 23, 0])
AWAKE_ET_HOURS = frozenset([23, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])


def awake(bar_time):
    """True iff the signal bar (epoch seconds, bar open, UTC) is
    inside the XA-AW1 awake window: SGT hour in AWAKE_SGT_HOURS and
    ET hour in AWAKE_ET_HOURS (manual DST via et_offset_hours,
    defined below). Missing/invalid bar_time fails CLOSED, like the
    Windows hour_window require rules."""
    if not isinstance(bar_time, (int, float)):
        return False
    try:
        utc = datetime.fromtimestamp(bar_time, tz=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return False
    sgt_hour = (utc + timedelta(hours=8)).hour
    et_hour = (utc + timedelta(hours=et_offset_hours(utc))).hour
    return sgt_hour in AWAKE_SGT_HOURS and et_hour in AWAKE_ET_HOURS

log = logging.getLogger("phone_ta")


def setup_logging():
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s",
                            "%Y-%m-%d %H:%M:%S")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(sh)
    fh = logging.handlers.RotatingFileHandler(
        os.path.join(HERE, "phone_ta.log"), maxBytes=1_000_000,
        backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)


# ---------------- indicators (mirror quant.py) ----------------

def sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def rsi(values, period=14):
    if len(values) < period + 1:
        return None
    gains = losses = 0.0
    for i in range(-period, 0):
        d = values[i] - values[i - 1]
        if d > 0:
            gains += d
        else:
            losses -= d
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - 100 / (1 + rs)


def _true_ranges(highs, lows, closes):
    return [max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]))
            for i in range(1, len(closes))]


def atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return None
    return sum(_true_ranges(highs, lows, closes)[-period:]) / period


def _atr_series(highs, lows, closes, period=14):
    trs = _true_ranges(highs, lows, closes)
    return [None if i < period else sum(trs[i - period:i]) / period
            for i in range(len(closes))]


def _ewm(values, period):
    alpha = 1.0 / period
    decay = 1.0 - alpha
    out, num, den = [], None, None
    for v in values:
        if v is None:
            out.append(None)
            continue
        if num is None:
            num, den = float(v), 1.0
        else:
            num = float(v) + decay * num
            den = 1.0 + decay * den
        out.append(num / den)
    return out


def adx(highs, lows, closes, period=14):
    n = len(closes)
    if n < period + 1:
        return None
    atrs = _atr_series(highs, lows, closes, period)
    plus_dm, minus_dm = [None] * n, [None] * n
    for i in range(1, n):
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus_dm[i] = up if (up > down and up > 0) else 0.0
        minus_dm[i] = down if (down > up and down > 0) else 0.0
    plus_sm, minus_sm = _ewm(plus_dm, period), _ewm(minus_dm, period)
    dx = []
    for i in range(n):
        if atrs[i] is None or atrs[i] <= 0:
            dx.append(0.0)
            continue
        pdi = 100 * (plus_sm[i] or 0.0) / atrs[i]
        mdi = 100 * (minus_sm[i] or 0.0) / atrs[i]
        denom = pdi + mdi
        dx.append(100 * abs(pdi - mdi) / denom if denom > 0 else 0.0)
    return _ewm(dx, period)[-1]


# ---------------- FTMO server-time D1 aggregation ----------------

def server_offset_hours(utc_dt):
    """FTMO server time: EET (UTC+2), EEST (UTC+3) from last Sun of
    March 01:00 UTC to last Sun of October 01:00 UTC (EU DST)."""
    y = utc_dt.year

    def last_sunday(year, month):
        d = datetime(year, month, 28, tzinfo=timezone.utc)
        while d.month == month:
            d += timedelta(days=1)
        d -= timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)

    start = last_sunday(y, 3).replace(hour=1)
    end = last_sunday(y, 10).replace(hour=1)
    return 3 if start <= utc_dt < end else 2


def aggregate_d1(h1_bars, now_utc):
    """h1_bars: [(dt_utc, o, h, l, c)] oldest first, closed bars.
    Returns [(o,h,l,c)] daily bars on UTC-date boundaries,
    excluding the still-forming UTC day.

    Phase D: UTC boundaries mirror the engine exactly
    (multitimeframe.resample_daily groups by UTC date; the
    Dukascopy-validated backtest builds D1 the same way). The
    pre-Phase-D server-time boundaries shifted D1 closes by
    2-3h vs the engine — a parity gap at D1 regime edges.
    """
    days = {}
    order = []
    for dt, o, h, l, c in h1_bars:
        key = dt.date()
        if key not in days:
            days[key] = [o, h, l, c]
            order.append(key)
        else:
            d = days[key]
            d[1] = max(d[1], h)
            d[2] = min(d[2], l)
            d[3] = c
    today_utc = now_utc.date()
    return [tuple(days[k]) for k in order if k < today_utc]


# ---------------- signal logic (XA-AW1 gates) ----------------

def trend_of(closes, fast=10, slow=30):
    f, s = sma(closes, fast), sma(closes, slow)
    if f is None or s is None:
        return None
    return "up" if f > s else "down"


def d1_context(d1):
    closes = [b[3] for b in d1]
    if len(closes) < 21:
        return None, None, None
    regimes = ["up" if closes[i] > sma(closes[:i + 1], 20) else "down"
               for i in range(19, len(closes))]
    regime = regimes[-1]
    persist = 0
    for r in reversed(regimes):
        if r == regime:
            persist += 1
        else:
            break
    return regime, persist, adx([b[1] for b in d1], [b[2] for b in d1],
                                 closes)


def compute_signal(m15, h1, d1, bar_time=None):
    """m15/h1/d1: [(o,h,l,c)] closed bars, oldest first.
    bar_time: epoch seconds of the signal bar open (UTC) — drives
    the XA-AW1 awake-window gate; None fails closed."""
    closes = [b[3] for b in m15]
    highs = [b[1] for b in m15]
    lows = [b[2] for b in m15]
    price = closes[-1]
    s_fast, s_slow = sma(closes, P["sma_fast"]), sma(closes, P["sma_slow"])
    r = rsi(closes)
    a = adx(highs, lows, closes)
    at = atr(highs, lows, closes)
    atr_pct = at / price if at and price else None
    h1_trend = trend_of([b[3] for b in h1])
    d1_regime, d1_persist, d1_adx = d1_context(d1)

    # Record keys mirror Windows ta_sync.build_record: sma10 is the
    # rule fast SMA, sma30 is the rule slow SMA (34).
    ind = {"sma10": s_fast, "sma30": s_slow, "sma34": s_slow, "rsi": r,
           "adx": a, "atr_pct": atr_pct, "h1_trend": h1_trend,
           "d1_trend": d1_regime, "d1_persist": d1_persist,
           "d1_adx": d1_adx, "price": price}

    def hold(reason):
        return "HOLD", reason, ind

    if None in (s_fast, s_slow, r, a, atr_pct):
        return hold("insufficient data")
    if r >= P["rsi_extreme_high"]:
        return hold(f"RSI extreme ({r:.1f}) — overbought, no BUY")
    if r <= P["rsi_extreme_low"]:
        return hold(f"RSI extreme ({r:.1f}) — oversold, no SELL")
    if a < P["adx_min"]:
        return hold(f"ADX(14) ({a:.1f}) < adx_min {P['adx_min']} — "
                    "not enough trend, no new orders")
    if atr_pct < P["min_atr_pct"]:
        return hold(f"ATR% ({atr_pct:.5f}) < {P['min_atr_pct']} — "
                    "volatility too low")

    if s_fast > s_slow:
        if not (P["rsi_buy_low"] <= r < P["rsi_buy_high"]):
            return hold(f"SMA{P['sma_fast']} ({s_fast:.2f}) > "
                        f"SMA{P['sma_slow']} ({s_slow:.2f}) "
                        f"but RSI ({r:.1f}) outside buy band "
                        f"{P['rsi_buy_low']}-{P['rsi_buy_high']}")
        direction = "BUY"
    elif s_fast < s_slow:
        if not (P["rsi_sell_low"] <= r <= P["rsi_sell_high"]):
            return hold(f"SMA{P['sma_fast']} ({s_fast:.2f}) < "
                        f"SMA{P['sma_slow']} ({s_slow:.2f}) "
                        f"but RSI ({r:.1f}) outside sell band "
                        f"{P['rsi_sell_low']}-{P['rsi_sell_high']}")
        direction = "SELL"
    else:
        return hold(f"SMA{P['sma_fast']} == SMA{P['sma_slow']}")

    want = "up" if direction == "BUY" else "down"
    if h1_trend is not None and h1_trend != want:
        return hold(f"H1 trend {h1_trend} against {direction}")
    if d1_regime is not None and d1_regime != want:
        return hold(f"D1 regime {d1_regime} against {direction} "
                    "(D1 soft gate)")
    if d1_persist is not None and d1_persist < P["d1_persist_min"]:
        return hold(f"D1 persist {d1_persist}d < "
                    f"{P['d1_persist_min']}d (D1 soft gate)")
    if d1_adx is not None and d1_adx < P["d1_adx_min"]:
        return hold(f"D1 ADX ({d1_adx:.1f}) < {P['d1_adx_min']} "
                    "(D1 soft gate)")
    if not awake(bar_time):
        return hold(f"outside awake window (XA-AW1 gate) — "
                    f"{direction} blocked, entries only "
                    "12:15 SGT-12:00 ET")

    sl_dist = P["sl_atr_mult"] * at
    if direction == "BUY":
        sl, tp = price - sl_dist, price + P["tp_sl_mult"] * sl_dist
    else:
        sl, tp = price + sl_dist, price - P["tp_sl_mult"] * sl_dist
    ind.update({"sl": sl, "tp": tp})
    return direction, "all XA-AW1 gates pass", ind


# ---------------- data ----------------

def http_get_json(url, timeout=30, attempts=3):
    last_err = None
    for i in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return json.load(resp)
        except Exception as e:  # network hiccup, 5xx, timeout
            last_err = e
            if i < attempts - 1:
                wait = 10 * (i + 1)
                log.warning("fetch failed (%s), retry in %ds", e, wait)
                time.sleep(wait)
    raise RuntimeError(f"fetch failed after {attempts} tries: {last_err}")


def fetch_td(api_key, interval, outputsize):
    """Returns [(dt_utc, o, h, l, c)] oldest first (incl. forming bar)."""
    q = urllib.parse.urlencode({
        "symbol": "XAU/USD", "interval": interval,
        "outputsize": outputsize, "apikey": api_key,
        "format": "JSON", "timezone": "UTC"})
    data = http_get_json(f"{TD_URL}?{q}")
    if "values" not in data:
        raise RuntimeError(f"TwelveData error: {data.get('message', data)}")
    bars = []
    for v in reversed(data["values"]):
        dt = datetime.strptime(v["datetime"], "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc)
        bars.append((dt, float(v["open"]), float(v["high"]),
                     float(v["low"]), float(v["close"])))
    return bars


def _mt5_server_to_utc(epoch_seconds):
    """MT5 rate time is epoch seconds of the SERVER wall clock.
    Convert to real UTC via the FTMO EET/EEST offset (two passes so
    DST-boundary bars land on the right side)."""
    server_dt = datetime.fromtimestamp(epoch_seconds, tz=timezone.utc)
    utc = server_dt - timedelta(hours=server_offset_hours(server_dt))
    utc = server_dt - timedelta(hours=server_offset_hours(utc))
    return utc


def _fetch_mt5_inner(cfg):
    """Client for the hardened whitelist bridge (bridge_server.py).

    The server side holds the real MetaTrader5 package and exposes
    only whitelisted functions behind a shared secret (Phase A — the
    old rpyc-classic eval path is gone). Rates come back as plain
    lists, same shapes as before; this client's TA output is
    unchanged. The connection closes without a remote shutdown so
    the shared terminal stays up for other node processes.
    """
    import re
    import rpyc
    symbol = str(cfg.get("mt5_symbol", "XAUUSD"))
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", symbol):
        raise RuntimeError(f"bad mt5_symbol: {symbol!r}")
    secret = str(cfg.get("bridge_secret") or "")
    if not secret:
        raise RuntimeError(
            "config.json thiếu bridge_secret — chạy lại run.sh để "
            "tạo khóa cầu nối (xem SETUP.md)")
    conn = rpyc.connect(
        cfg.get("mt5_bridge_host", "127.0.0.1"),
        int(cfg.get("mt5_bridge_port", 18812)),
        # initialize() launching the terminal under FEX can
        # take minutes; rpyc's default 30s sync timeout expires
        # first ("result expired", 2026-12-14).
        config={"allow_pickle": False,
                "sync_request_timeout": 300})
    try:
        root = conn.root
        if not root.authenticate(secret):
            raise RuntimeError(
                "MT5 bridge từ chối bridge_secret — khóa trong "
                "config.json không khớp cầu nối; chạy lại run.sh "
                "để đồng bộ khóa")
        # Terminal cold start under FEX can take a minute;
        # initialize fails until it is ready — retry briefly.
        initialized = False
        for _attempt in range(6):
            if root.initialize():
                initialized = True
                break
            time.sleep(10)
        if not initialized:
            raise RuntimeError(
                f"MT5 initialize failed: {tuple(root.last_error())}")
        login = cfg.get("mt5_login")
        if login:
            acct = root.dx_account()
            if not acct or int(acct[0]) != int(login):
                ok = root.login(
                    int(login), str(cfg.get("mt5_password", "")),
                    str(cfg.get("mt5_server", "FTMO-Server")))
                if not ok:
                    raise RuntimeError(
                        "MT5 login failed (kiểm tra mt5_login/"
                        "mt5_password/mt5_server trong config.json): "
                        f"{tuple(root.last_error())}")
                acct = root.dx_account()
                if not acct or int(acct[0]) != int(login):
                    raise RuntimeError(
                        "MT5 login không vào được tài khoản: "
                        f"{tuple(root.last_error())}")
                log.info("MT5 logged in: %s @ %s", acct[0], acct[1])
        out = {}
        for name, tf, count in (("m15", 15, 300), ("h1", 16385, 1200)):
            rates = root.dx_rates(symbol, tf, count)
            if not rates or len(rates) < 50:
                raise RuntimeError(
                    f"MT5 {name} rates unavailable: {root.last_error()}")
            out[name] = [(_mt5_server_to_utc(int(r[0])),
                          float(r[1]), float(r[2]),
                          float(r[3]), float(r[4])) for r in rates]
        return out["m15"], out["h1"]
    finally:
        try:
            conn.close()
        except Exception:
            pass


def fetch_mt5(cfg, timeout=25):
    """Bars from the local MT5 (Hangover/Wine) via the rpyc bridge.
    bridge. Returns (m15_raw, h1_raw) in fetch_td's shape. Raises on
    any failure so the caller can fall back to Twelve Data."""
    import threading
    box = {}

    def work():
        try:
            box["result"] = _fetch_mt5_inner(cfg)
        except Exception as e:
            box["error"] = e

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise RuntimeError(f"MT5 bridge timeout after {timeout}s")
    if "error" in box:
        raise RuntimeError(f"MT5 bridge failed: {box['error']}")
    return box["result"]


def load_csv(path):
    bars = []
    with open(path) as f:
        f.readline()
        for line in f:
            parts = line.strip().split(",")
            if len(parts) < 5:
                continue
            bars.append(tuple(float(x) for x in parts[1:5]))
    return bars


def battery_temp_c():
    """Battery temperature via Termux:API; None when unavailable."""
    try:
        out = subprocess.run(["termux-battery-status"],
                             capture_output=True, text=True, timeout=10)
        data = json.loads(out.stdout)
        t = data.get("temperature")
        return float(t) if t is not None else None
    except Exception:
        return None


def fetch_github_ta():
    try:
        return http_get_json(GITHUB_TA_URL, timeout=20, attempts=2)
    except Exception as e:
        log.warning("GitHub TA fetch failed: %s", e)
        return None


# ---------------- telegram ----------------

def send_telegram(cfg, text, chat_id=None):
    url = (f"https://api.telegram.org/bot{cfg['telegram_bot_token']}"
           "/sendMessage")
    payload = urllib.parse.urlencode({
        "chat_id": chat_id or cfg["telegram_chat_id"], "text": text,
        "parse_mode": "HTML"}).encode()
    for i in range(2):
        try:
            with urllib.request.urlopen(url, data=payload,
                                        timeout=30) as resp:
                ok = json.load(resp).get("ok", False)
            if ok:
                return True
            log.warning("Telegram returned not-ok")
        except urllib.error.HTTPError as e:
            # Telegram trả mô tả lỗi trong body JSON (vd "can't
            # parse entities") — log kèm để chẩn đoán được 400.
            detail = ""
            try:
                detail = json.load(e).get("description", "")
            except Exception:
                pass
            log.warning("Telegram send failed: HTTP %s %s",
                        e.code, detail or e.reason)
        except Exception as e:
            log.warning("Telegram send failed: %s", e)
        if i == 0:
            time.sleep(10)
    return False


def fmt_post(signal, reason, ind, cycle_stamp, source="twelvedata"):
    def n(x, d=1):
        return f"{x:,.{d}f}" if isinstance(x, (int, float)) else "—"
    lines = [
        f"📱 <b>DX10 Phone TA</b> · XAUUSD M15 · {cycle_stamp} UTC",
        # reason chứa "<"/">" (vd "SMA12 < SMA34") — phải escape
        # cho parse_mode HTML, không Telegram trả 400 (lỗi thật
        # 2026-12-14: cảnh báo tiếp quản đầu tiên không gửi được).
        f"<b>{_esc(signal)}</b> — {_esc(reason)}",
        f"Giá (feed điện thoại): {n(ind['price'], 2)}",
        f"SMA{P['sma_fast']} {n(ind['sma10'])} · "
        f"SMA{P['sma_slow']} {n(ind['sma34'])} · "
        f"RSI {n(ind['rsi'])} · ADX {n(ind['adx'])}",
        f"H1 {ind['h1_trend']} · D1 {ind['d1_trend']} "
        f"(persist {ind['d1_persist']}d, D1 ADX {n(ind['d1_adx'])})",
    ]
    if signal in ("BUY", "SELL"):
        lines.append(f"SL {n(ind['sl'], 2)} · TP {n(ind['tp'], 2)}")
    if source == "mt5":
        lines.append("Nguồn: MT5 FTMO qua điện thoại — chế độ "
                     "TA-only, chưa đặt lệnh.")
    else:
        lines.append("Nguồn: Twelve Data qua điện thoại — chế độ "
                     "TA-only, chưa đặt lệnh.")
    return "\n".join(lines)


# ---------------- GitHub TA takeover + Aura Format B ----------------
# When the Windows TA record on GitHub goes stale (Windows off), the
# phone becomes the TA writer: it pushes ta/xauusd-latest.json (same
# schema as Windows ta_sync.build_record, plus source="phone") and
# posts the Format B raw TA to the Aura channel. When a fresh
# non-phone record appears (Windows back), the phone yields at once.
# Requires cfg["github_token"] (fine-grained PAT, Contents RW on the
# DiamondX10Trading repo only). No token -> takeover disabled.

AURA_CHAT_ID = "-1005620880013"
TAKEOVER_STALE_MIN = 25


def phone_is_writer(gh, now_utc):
    """True when the phone should write TA: no GitHub record, the
    record is already phone-written, or the Windows record is older
    than TAKEOVER_STALE_MIN. A fresh Windows record -> False."""
    if not gh:
        return True
    if gh.get("source") == "phone":
        return True
    try:
        gh_time = datetime.strptime(
            gh.get("stamp", ""), "%Y%m%d-%H%M").replace(
            tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return True
    return (now_utc - gh_time).total_seconds() / 60 > TAKEOVER_STALE_MIN


def build_ta_record(signal, reason, ind, cycle_dt, source):
    """TA record mirroring Windows ta_sync.build_record exactly,
    plus source/data_source provenance. Order fields stay null:
    the phone never places orders (decision HELD)."""
    def f(v):
        if isinstance(v, bool) or v is None:
            return None
        try:
            out = float(v)
        except (TypeError, ValueError):
            return None
        return out if out == out and abs(out) != float("inf") else None
    return {
        "desk": "xauusd",
        "symbol": "XAUUSD",
        "updated_utc": datetime.now(timezone.utc).isoformat(),
        "cycle_time_utc": cycle_dt.astimezone(timezone.utc).isoformat(),
        "stamp": cycle_dt.astimezone(timezone.utc).strftime("%Y%m%d-%H%M"),
        "indicators": {
            "sma10": f(ind.get("sma10")),
            "sma30": f(ind.get("sma30")),
            "rsi": f(ind.get("rsi")),
            "adx": f(ind.get("adx")),
            "atr_pct": f(ind.get("atr_pct")),
            "h1_trend": ind.get("h1_trend"),
            "d1_trend": ind.get("d1_trend"),
            "d1_adx": f(ind.get("d1_adx")),
        },
        "ta_signal": signal,
        "ta_reason": reason,
        "fa": None,
        "ai": None,
        "gates": {
            "kill_switch": None,
            "session": True,
            "market_closed": False,
            "margin": None,
            "trade_allowed": None,
        },
        "decision": "HELD",
        "reason": reason,
        "price": f(ind.get("price")),
        "sl": f(ind.get("sl")),
        "tp": f(ind.get("tp")),
        "volume": None,
        "risk_usd": None,
        "pending_order_id": None,
        "source": "phone",
        "data_source": source,
    }


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def _gh_contents_url(cfg, path):
    base = cfg.get("github_api_base", "https://api.github.com")
    repo = cfg.get("github_repo", "diamondx10/DiamondX10Trading")
    quoted = urllib.parse.quote(path, safe="/")
    return f"{base}/repos/{repo}/contents/{quoted}"


def _gh_request(cfg, method, url, data=None):
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("Authorization", f"Bearer {cfg['github_token']}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    opener = urllib.request.build_opener(_NoRedirect())
    with opener.open(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        return resp.status, payload


def _gh_get_sha(cfg, path):
    url = f"{_gh_contents_url(cfg, path)}?ref=main"
    try:
        _, payload = _gh_request(cfg, "GET", url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    return payload.get("sha") if isinstance(payload, dict) else None


def gh_put_file(cfg, path, message, raw_bytes):
    """Create/update one repo file via the Contents API.
    Returns (ok, note); retries once on a sha conflict (409)."""
    import base64
    for attempt in (1, 2):
        try:
            sha = _gh_get_sha(cfg, path)
            body = {"message": message,
                    "content": base64.b64encode(raw_bytes).decode("ascii"),
                    "branch": "main"}
            if sha:
                body["sha"] = sha
            data = json.dumps(body).encode("utf-8")
            _, payload = _gh_request(cfg, "PUT",
                                     _gh_contents_url(cfg, path), data)
            commit = payload.get("commit") or {}
            return True, commit.get("sha") or "ok"
        except urllib.error.HTTPError as exc:
            if exc.code == 409 and attempt == 1:
                continue
            return False, f"HTTP {exc.code}: {exc.reason}"[:200]
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"[:200]
    return False, "sha conflict after retry"


# --- Aura Format B (faithful port of Windows ta_raw_post.py) ---

TREND_WEIGHTS = {"d1": 0.40, "h1": 0.35, "m15": 0.25}
TREND_DEADBAND_FRAC = 0.0005
SIGNAL_GLOSS = {"HOLD": "chờ — chưa có lệnh mới", "BUY": "mua",
                "SELL": "bán"}


def _fmt1(value):
    if isinstance(value, bool) or value is None:
        return "—"
    try:
        return f"{float(value):,.1f}"
    except (TypeError, ValueError):
        return "—"


def _esc(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def _trend_component(value):
    if value is None or isinstance(value, bool):
        return 0
    text = str(value).strip().lower()
    if text in ("up", "buy", "bullish", "long", "uptrend", "tăng"):
        return 1
    if text in ("down", "sell", "bearish", "short", "downtrend",
                "giảm"):
        return -1
    return 0


def _trend_score(record):
    ind = record.get("indicators") or {}
    sma10, sma30 = ind.get("sma10"), ind.get("sma30")
    if (isinstance(sma10, (int, float)) and isinstance(sma30, (int, float))
            and sma30 > 0):
        diff = sma10 - sma30
        m15 = 0 if abs(diff) <= TREND_DEADBAND_FRAC * sma30 \
            else (1 if diff > 0 else -1)
    else:
        m15 = _trend_component(record.get("ta_signal"))
    weighted = (TREND_WEIGHTS["d1"] * _trend_component(ind.get("d1_trend"))
                + TREND_WEIGHTS["h1"] * _trend_component(ind.get("h1_trend"))
                + TREND_WEIGHTS["m15"] * m15)
    return round(0.5 + 0.5 * weighted, 3)


def _cycle_hhmm(record):
    raw = record.get("cycle_time_utc")
    try:
        when = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return (when.astimezone(timezone.utc)
                + timedelta(hours=8)).strftime("%H:%M")
    except (ValueError, TypeError):
        return "—"


def _trend_vi(value):
    if value is None:
        return "—"
    text = str(value).strip()
    if text.lower() == "up":
        return "tăng"
    if text.lower() == "down":
        return "giảm"
    return text


def _sma_bullet(ind):
    sma10, sma30 = ind.get("sma10"), ind.get("sma30")
    if (isinstance(sma10, (int, float)) and isinstance(sma30, (int, float))
            and sma30 > 0):
        diff = sma10 - sma30
        if abs(diff) <= TREND_DEADBAND_FRAC * sma30:
            sign, gloss = "=", "đi ngang"
        elif diff > 0:
            sign, gloss = "&gt;", "giá ngắn hạn trên trung bình → đang tăng"
        else:
            sign, gloss = "&lt;", "giá ngắn hạn dưới trung bình → đang giảm"
        return f"• SMA10 {_fmt1(sma10)} {sign} SMA30 {_fmt1(sma30)} → {gloss}"
    return f"• SMA10 {_fmt1(sma10)} · SMA30 {_fmt1(sma30)}"


def _rsi_bullet(ind):
    rsi = ind.get("rsi")
    if not isinstance(rsi, (int, float)):
        return "• RSI —"
    if rsi <= 30:
        gloss = "quá bán (≤30) — chưa đủ điều kiện bán"
    elif rsi <= 50:
        gloss = "trên vùng quá bán (30) nhưng vẫn trong vùng chặn bán 30–50"
    elif rsi < 70:
        gloss = "trong vùng mua (50–70)"
    else:
        gloss = "quá mua (≥70) — chưa đủ điều kiện mua"
    return f"• RSI {_fmt1(rsi)} → {gloss}"


def _adx_bullet(ind):
    adx = ind.get("adx")
    if not isinstance(adx, (int, float)):
        return "• ADX —"
    if adx >= 35:
        return f"• ADX {_fmt1(adx)} → xu hướng đang mạnh (trên 35)"
    return f"• ADX {_fmt1(adx)} → xu hướng chưa đủ mạnh (dưới 35)"


def _why_line(signal, reason, ind):
    import re
    text = (reason or "").strip()
    if not text:
        return None
    lower = text.lower()
    if "oversold" in lower or re.search(r"rsi[^0-9]{0,12}(<=|<)\s*30",
                                        lower):
        return (f"Vì sao {signal}: RSI quá bán (≤30), "
                "chưa đủ điều kiện bán.")
    if "in 30-50" in lower and ("soft rule" in lower
                                or "soft_rule" in lower
                                or "block" in lower):
        rsi = ind.get("rsi")
        head = f"RSI {_fmt1(rsi)}" if isinstance(rsi, (int, float)) \
            else "RSI"
        return (f"Vì sao {signal}: {head} trong vùng 30–50, "
                "luật mềm chặn lệnh SELL.")
    if "awake" in lower:
        return (f"Vì sao {signal}: ngoài khung giờ thức "
                "(12:15 SGT–12:00 ET), cổng XA-AW1 chặn lệnh mới.")
    if "adx_min" in lower or re.search(r"adx.{0,25}<\s*35", lower):
        return (f"Vì sao {signal}: ADX dưới 35, xu hướng chưa đủ mạnh, "
                "không có lệnh mới.")
    return f"Vì sao {signal}: {_esc(text)}"


def format_aura_post(record):
    """Format B raw TA post (same output as Windows ta_raw_post for
    the same record), plus one provenance line: this TA comes from
    the backup phone while Windows is off."""
    ind = record.get("indicators") or {}
    signal = record.get("ta_signal") or "—"
    lines = [f"<b>XAUUSD · TA M15 — {_cycle_hhmm(record)} SGT</b>"]
    gloss = SIGNAL_GLOSS.get(str(signal))
    lines.append(f"Tín hiệu: {signal} ({gloss})" if gloss
                 else f"Tín hiệu: {signal}")
    lines.append("")
    lines.append(_sma_bullet(ind))
    lines.append(_rsi_bullet(ind))
    lines.append(_adx_bullet(ind))
    lines.append(f"• H1: {_esc(_trend_vi(ind.get('h1_trend')))} · "
                 f"D1: {_esc(_trend_vi(ind.get('d1_trend')))}")
    score = _trend_score(record)
    lines.append(f"• Điểm xu hướng TA: {score:.3f} ({score * 100:.1f}%)")
    lines.append("")
    why = _why_line(str(signal),
                    str(record.get("reason")
                        or record.get("ta_reason") or ""), ind)
    if why is not None:
        lines.append(why)
    price, sl, tp = record.get("price"), record.get("sl"), record.get("tp")
    if all(isinstance(v, (int, float)) for v in (price, sl, tp)):
        lines.append(f"Entry {_fmt1(price)} · SL {_fmt1(sl)} · "
                     f"TP {_fmt1(tp)}")
    lines.append("Nguồn: điện thoại dự phòng — máy Windows đang tắt, "
                 "chưa có lệnh.")
    lines.append("Không phải lời khuyên đầu tư. — TA hệ thống (raw)")
    return "\n".join(lines)


# ---------------- ET window (manual DST) ----------------

def et_offset_hours(utc_dt):
    y = utc_dt.year

    def nth_sunday(year, month, n):
        d = datetime(year, month, 1, tzinfo=timezone.utc)
        first_sun = d + timedelta(days=(6 - d.weekday()) % 7)
        return first_sun + timedelta(days=7 * (n - 1))

    start = nth_sunday(y, 3, 2).replace(hour=7)
    end = nth_sunday(y, 11, 1).replace(hour=6)
    return -4 if start <= utc_dt < end else -5


def in_window(now_utc, window="full"):
    if window == "us_morning":
        et = now_utc + timedelta(hours=et_offset_hours(now_utc))
        return et.weekday() < 5 and 8 <= et.hour < 12
    # full: market week Mon 06:00 -> Sat 06:00 SGT (all 3 sessions,
    # like the Windows TA). During the daily break MT5 returns no new
    # bar; stamp dedup prevents duplicate posts.
    sgt = now_utc + timedelta(hours=8)
    wd = sgt.weekday()  # Mon=0 .. Sun=6
    minutes = sgt.hour * 60 + sgt.minute
    if wd == 6:
        return False
    if wd == 5:
        return minutes < 360
    if wd == 0:
        return minutes >= 360
    return True


def seconds_to_next_window(now_utc, window="full"):
    t = now_utc
    for _ in range(60 * 24 * 4):
        t += timedelta(minutes=5)
        if in_window(t, window):
            return (t - now_utc).total_seconds()
    return 3600


def seconds_to_next_m15_close(now_utc):
    nxt = now_utc.replace(second=0, microsecond=0)
    nxt += timedelta(minutes=15 - (now_utc.minute % 15))
    return (nxt - now_utc).total_seconds() + 45


# ---------------- state ----------------

def load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    try:
        with open(STATE_PATH, "w") as f:
            json.dump(state, f)
    except Exception as e:
        log.warning("state save failed: %s", e)


# ---------------- config ----------------

def load_config():
    path = os.path.join(HERE, "config.json")
    if not os.path.exists(path):
        sys.exit("Missing config.json — copy config.example.json and "
                 "fill it in (see SETUP.md)")
    with open(path) as f:
        cfg = json.load(f)
    cfg.setdefault("data_source", "mt5")
    if cfg["data_source"] not in ("auto", "mt5", "twelvedata"):
        sys.exit("config.json: data_source must be auto, mt5 or twelvedata")
    required = ["telegram_bot_token", "telegram_chat_id"]
    if cfg["data_source"] == "twelvedata":
        required.append("twelvedata_api_key")
    for key in required:
        if not cfg.get(key) or str(cfg[key]).startswith("PASTE"):
            sys.exit(f"config.json: {key} is not filled in yet")
    if cfg.get("mt5_login"):
        for key in ("mt5_password", "mt5_server"):
            if not cfg.get(key):
                sys.exit(f"config.json: {key} is required when "
                         "mt5_login is set")
    token = str(cfg.get("github_token") or "")
    cfg["github_token"] = "" if token.startswith("PASTE") else token
    cfg.setdefault("aura_chat_id", AURA_CHAT_ID)
    if cfg.get("mode", "alert") not in ("alert", "full", "both"):
        sys.exit("config.json: mode must be alert, full or both")
    cfg.setdefault("bridge_secret", "")
    cfg.setdefault("mode", "alert")
    if cfg.get("window", "full") not in ("full", "us_morning"):
        sys.exit("config.json: window must be full or us_morning")
    cfg.setdefault("window", "full")
    return cfg


# ---------------- cycle ----------------

def get_bars(cfg, csvs=None):
    if csvs:
        return (load_csv(csvs[0]), load_csv(csvs[1]), load_csv(csvs[2]),
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
                "csv")
    source_pref = cfg.get("data_source", "mt5")
    td_key = cfg.get("twelvedata_api_key") or ""
    td_usable = bool(td_key) and not td_key.startswith("PASTE")
    m15_raw = h1_raw = None
    source = None
    if source_pref in ("auto", "mt5"):
        try:
            m15_raw, h1_raw = fetch_mt5(cfg)
            source = "mt5"
            log.info("data source: MT5 bridge (%d M15 bars)",
                     len(m15_raw))
        except Exception as e:
            log.warning("MT5 bridge unavailable (%s)", e)
            if not td_usable:
                raise
            log.warning("falling back to Twelve Data")
    if m15_raw is None:
        m15_raw = fetch_td(td_key, "15min", 300)
        h1_raw = fetch_td(td_key, "1h", 1200)
        source = "twelvedata"
    now = datetime.now(timezone.utc)
    m15_closed = [b[1:] for b in m15_raw[:-1]]       # drop forming bar
    h1_closed = [b[1:] for b in h1_raw[:-1]]
    d1 = aggregate_d1(h1_raw[:-1], now)
    stamp = m15_raw[-2][0].strftime("%Y-%m-%d %H:%M")
    return m15_closed, h1_closed, d1, stamp, source


def _cycle_dt(stamp, now_utc):
    """Cycle time for the TA record: last closed bar open + 15 min
    (the M15 boundary, matching the Windows stamp convention)."""
    try:
        bar_open = datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(
            tzinfo=timezone.utc)
        return bar_open + timedelta(minutes=15)
    except (ValueError, TypeError):
        return now_utc.replace(second=0, microsecond=0)


def run_cycle(cfg, dry_run=False, csvs=None):
    m15, h1, d1, stamp, source = get_bars(cfg, csvs)
    try:
        bar_time = datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(
            tzinfo=timezone.utc).timestamp()
    except (ValueError, TypeError):
        bar_time = None
    signal, reason, ind = compute_signal(m15, h1, d1,
                                         bar_time=bar_time)
    post = fmt_post(signal, reason, ind, stamp, source)
    log.info("%s %s — %s", stamp, signal, reason)
    state = load_state()
    mode = cfg.get("mode", "alert")

    # divergence + stale checks vs Windows TA
    alerts = []
    gh = fetch_github_ta()
    now_utc = datetime.now(timezone.utc)
    gh_is_phone = bool(gh) and gh.get("source") == "phone"
    writer = (bool(cfg.get("github_token")) and not csvs
              and phone_is_writer(gh, now_utc))
    # Phase B: che do live Android (run-live.sh) dang chay thi live
    # engine la nguon ghi TA duy nhat (ta_sync + Format B nhu
    # Windows) — phone_ta nhuong quyen ghi, chi con tinh tin hieu
    # + canh bao lech rieng. Khoa het han sau 180s khong heartbeat
    # (launcher chet thi TA-only tu hoi phuc).
    live_holds_writer = bool(
        node_mode is not None and node_mode.live_mode_active())
    if live_holds_writer and writer:
        log.info("live engine holds TA writer lock — phone_ta "
                 "yields (no GitHub/Aura writes this cycle)")
    if live_holds_writer:
        writer = False
    if writer and not state.get("writer"):
        alerts.append(
            "📱 Điện thoại tiếp quản TA: đẩy GitHub + đăng Aura "
            "thay Windows (TA Windows đã cũ).")
    if not writer and state.get("writer") and not live_holds_writer:
        alerts.append(
            "✅ Windows đã chạy lại — điện thoại nhường quyền ghi TA.")
    state["writer"] = writer
    diverged = False
    if gh and not gh_is_phone:
        gh_signal = gh.get("ta_signal")
        if gh_signal and gh_signal != signal:
            diverged = True
            if not state.get("diverged"):
                alerts.append(
                    f"⚠️ Lệch tín hiệu: điện thoại {signal} vs "
                    f"Windows {gh_signal} (stamp {gh.get('stamp')})")
        elif state.get("diverged"):
            alerts.append(
                f"✅ Hết lệch: điện thoại và Windows cùng {signal}")
        try:
            gh_time = datetime.strptime(
                gh.get("stamp", ""), "%Y%m%d-%H%M").replace(
                tzinfo=timezone.utc)
            age_min = (now_utc - gh_time).total_seconds() / 60
            if (age_min > 30 and not writer
                    and state.get("stale_alerted") != gh.get("stamp")):
                alerts.append(
                    f"⚠️ TA Windows cũ {age_min:.0f} phút "
                    f"(stamp {gh.get('stamp')}) — kiểm tra máy local")
                state["stale_alerted"] = gh.get("stamp")
        except ValueError:
            pass
    state["diverged"] = diverged

    temp = battery_temp_c()
    if temp is not None:
        log.info("battery temp %.1f°C", temp)
        if temp >= 45 and not state.get("hot_alerted"):
            alerts.append(
                f"🌡️ Điện thoại nóng {temp:.0f}°C — kiểm tra tản nhiệt, "
                "tháo ốp lưng, tránh nắng")
            state["hot_alerted"] = True
        elif temp < 42:
            state["hot_alerted"] = False

    if dry_run:
        print(post.replace("<b>", "").replace("</b>", ""))
        print("[dry-run] alerts:", alerts or "none")
        if writer:
            cycle_dt = _cycle_dt(stamp, now_utc)
            record = build_ta_record(signal, reason, ind, cycle_dt,
                                     source)
            print("[dry-run] would push GitHub record:")
            print(json.dumps(record, ensure_ascii=False, indent=2))
            print("[dry-run] would post Aura:")
            print(format_aura_post(record))
        save_state(state)
        return signal

    if writer:
        record = build_ta_record(signal, reason, ind,
                                 _cycle_dt(stamp, now_utc), source)
        gh_stamp = str((gh or {}).get("stamp") or "")
        if gh_stamp and record["stamp"] <= gh_stamp:
            # Never overwrite GitHub with an older/equal stamp (e.g.
            # the Monday 06:00 cycle still computing on Friday bars).
            log.info("skip TA write: record stamp %s <= GitHub %s",
                     record["stamp"], gh_stamp)
            record = None
    if writer and record is not None:
        raw = json.dumps(record, ensure_ascii=False,
                         indent=2).encode("utf-8")
        ok, note = gh_put_file(
            cfg, "ta/xauusd-latest.json",
            f"ta sync xauusd {record['stamp']}: {signal} HELD (phone)",
            raw)
        if ok and signal in ("BUY", "SELL"):
            gh_put_file(
                cfg, f"ta/xauusd-{record['stamp']}.json",
                f"ta event xauusd {record['stamp']}: {signal} HELD "
                "(phone)", raw)
        if ok:
            state["gh_fail_alerted"] = False
            log.info("GitHub TA pushed (phone writer, stamp %s)",
                     record["stamp"])
        elif not state.get("gh_fail_alerted"):
            alerts.append(f"⚠️ Đẩy TA lên GitHub thất bại: {note}")
            state["gh_fail_alerted"] = True
        if state.get("last_aura_stamp") != record["stamp"]:
            if send_telegram(cfg, format_aura_post(record),
                             chat_id=cfg.get("aura_chat_id",
                                             AURA_CHAT_ID)):
                state["last_aura_stamp"] = record["stamp"]

    if mode in ("full", "both") and state.get("last_posted") != stamp:
        if send_telegram(cfg, post):
            state["last_posted"] = stamp
    if mode in ("alert", "both"):
        for a in alerts:
            send_telegram(cfg, a + "\n\n" + post)
    save_state(state)
    return signal


def main():
    setup_logging()
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    csvs = None
    if "--csv" in args:
        i = args.index("--csv")
        csvs = args[i + 1:i + 4]
    cfg = {"mode": "alert"} if csvs else load_config()

    if "--test-telegram" in args:
        ok = send_telegram(
            cfg, "📱 DX10 Phone TA: kết nối Telegram OK.")
        print("Telegram test:", "OK" if ok else "FAILED")
        return
    if "--test-mt5" in args:
        try:
            # Cold terminal + initialize retries need >25s.
            m15, h1 = fetch_mt5(cfg, timeout=180)
            last = m15[-2]
            print(f"MT5 bridge OK: {len(m15)} M15 bars, {len(h1)} H1 "
                  f"bars; last closed M15 {last[0]} UTC close "
                  f"{last[4]}")
            if cfg.get("mt5_login"):
                print(f"MT5 account: {cfg['mt5_login']} @ "
                      f"{cfg.get('mt5_server', 'FTMO-Server')} "
                      "(đăng nhập tự động từ config.json)")
        except Exception as e:
            print(f"MT5 bridge FAILED: {e}")
            sys.exit(1)
        return
    if "--once" in args or csvs:
        run_cycle(cfg, dry_run=dry_run, csvs=csvs)
        return

    window = cfg.get("window", "full")
    window_label = ("tuần giao dịch (3 phiên Á/Âu/Mỹ, "
                    "thứ 2 06:00 đến thứ 7 06:00 SGT)"
                    if window == "full"
                    else "phiên sáng Mỹ (08:00-12:00 ET)")
    log.info("DX10 Phone TA v2 — window loop: %s", window_label)
    was_in_window = False
    while True:
        now = datetime.now(timezone.utc)
        if in_window(now, window):
            if not was_in_window:
                was_in_window = True
                send_telegram(cfg, "📱 DX10 Phone TA: bắt đầu chạy "
                                   + window_label + ".")
            try:
                run_cycle(cfg)
            except Exception as e:
                log.error("cycle error: %s", e)
            time.sleep(seconds_to_next_m15_close(
                datetime.now(timezone.utc)))
        else:
            was_in_window = False
            wait = seconds_to_next_window(now, window)
            log.info("outside window, sleeping %.0f min", wait / 60)
            time.sleep(min(wait, 1800))


if __name__ == "__main__":
    main()
