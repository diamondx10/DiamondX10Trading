#!/usr/bin/env python3
"""DiamondX10 phone TA v2 — second XAUUSD TA source on Android (Termux).

Pure-stdlib Python. Mirrors the live FTMO1 indicator semantics from
DiamondX10Trading/src/diamondx10/models/quant.py and the XA-M1.FTMO1
signal gates, computed on Twelve Data XAU/USD candles. D1 bars are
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
GITHUB_TA_URL = ("https://raw.githubusercontent.com/diamondx10/"
                 "DiamondX10Trading/main/ta/xauusd-latest.json")
TD_URL = "https://api.twelvedata.com/time_series"
STATE_PATH = os.path.join(HERE, "state.json")

P = {
    "sma_fast": 10, "sma_slow": 34,
    "rsi_buy_low": 50, "rsi_buy_high": 75,
    "rsi_sell_low": 30, "rsi_sell_high": 45,
    "rsi_extreme_high": 85, "rsi_extreme_low": 15,
    "adx_min": 35, "min_atr_pct": 0.0003,
    "d1_persist_min": 3, "d1_adx_min": 20,
    "sl_atr_mult": 3.0, "tp_sl_mult": 2.0,
}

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
    Returns [(o,h,l,c)] daily bars on server-time boundaries,
    excluding the still-forming server day."""
    days = {}
    order = []
    for dt, o, h, l, c in h1_bars:
        sdt = dt + timedelta(hours=server_offset_hours(dt))
        key = sdt.date()
        if key not in days:
            days[key] = [o, h, l, c]
            order.append(key)
        else:
            d = days[key]
            d[1] = max(d[1], h)
            d[2] = min(d[2], l)
            d[3] = c
    today_server = (now_utc + timedelta(
        hours=server_offset_hours(now_utc))).date()
    return [tuple(days[k]) for k in order if k < today_server]


# ---------------- signal logic (FTMO1 gates) ----------------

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


def compute_signal(m15, h1, d1):
    """m15/h1/d1: [(o,h,l,c)] closed bars, oldest first."""
    closes = [b[3] for b in m15]
    highs = [b[1] for b in m15]
    lows = [b[2] for b in m15]
    price = closes[-1]
    s_fast, s_slow = sma(closes, P["sma_fast"]), sma(closes, P["sma_slow"])
    s30 = sma(closes, 30)
    r = rsi(closes)
    a = adx(highs, lows, closes)
    at = atr(highs, lows, closes)
    atr_pct = at / price if at and price else None
    h1_trend = trend_of([b[3] for b in h1])
    d1_regime, d1_persist, d1_adx = d1_context(d1)

    ind = {"sma10": s_fast, "sma30": s30, "sma34": s_slow, "rsi": r,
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
            return hold(f"SMA10 ({s_fast:.2f}) > SMA34 ({s_slow:.2f}) "
                        f"but RSI ({r:.1f}) outside buy band "
                        f"{P['rsi_buy_low']}-{P['rsi_buy_high']}")
        direction = "BUY"
    elif s_fast < s_slow:
        if not (P["rsi_sell_low"] <= r <= P["rsi_sell_high"]):
            return hold(f"SMA10 ({s_fast:.2f}) < SMA34 ({s_slow:.2f}) "
                        f"but RSI ({r:.1f}) outside sell band "
                        f"{P['rsi_sell_low']}-{P['rsi_sell_high']}")
        direction = "SELL"
    else:
        return hold("SMA10 == SMA34")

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

    sl_dist = P["sl_atr_mult"] * at
    if direction == "BUY":
        sl, tp = price - sl_dist, price + P["tp_sl_mult"] * sl_dist
    else:
        sl, tp = price + sl_dist, price - P["tp_sl_mult"] * sl_dist
    ind.update({"sl": sl, "tp": tp})
    return direction, "all FTMO1 gates pass", ind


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
    """Direct rpyc-classic client for bridge_server.py (no mt5linux /
    numpy needed on the phone). The server side holds the real
    MetaTrader5 package; rates are converted to plain lists there."""
    import re
    import rpyc
    symbol = str(cfg.get("mt5_symbol", "XAUUSD"))
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", symbol):
        raise RuntimeError(f"bad mt5_symbol: {symbol!r}")
    conn = rpyc.classic.connect(
        cfg.get("mt5_bridge_host", "127.0.0.1"),
        int(cfg.get("mt5_bridge_port", 18812)))
    try:
        conn.execute("import MetaTrader5 as mt5")
        if not conn.eval("mt5.initialize()"):
            raise RuntimeError(
                f"MT5 initialize failed: {conn.eval('mt5.last_error()')}")
        conn.execute(
            "def _dx_account():\n"
            "    a = mt5.account_info()\n"
            "    if a is None:\n"
            "        return None\n"
            "    return [int(a.login), str(a.server),"
            " float(a.balance), float(a.equity)]\n")
        login = cfg.get("mt5_login")
        if login:
            acct = conn.eval("_dx_account()")
            if not acct or int(acct[0]) != int(login):
                conn.execute(f"_dx_login = {int(login)}")
                conn.execute(f"_dx_pw = {str(cfg.get('mt5_password', ''))!r}")
                conn.execute(
                    f"_dx_server = {str(cfg.get('mt5_server', 'FTMO-Server'))!r}")
                ok = conn.eval(
                    "mt5.login(_dx_login, password=_dx_pw,"
                    " server=_dx_server)")
                if not ok:
                    raise RuntimeError(
                        "MT5 login failed (kiểm tra mt5_login/"
                        "mt5_password/mt5_server trong config.json): "
                        f"{conn.eval('mt5.last_error()')}")
                acct = conn.eval("_dx_account()")
                if not acct or int(acct[0]) != int(login):
                    raise RuntimeError(
                        "MT5 login không vào được tài khoản: "
                        f"{conn.eval('mt5.last_error()')}")
                log.info("MT5 logged in: %s @ %s", acct[0], acct[1])
        conn.execute(
            "def _dx_rates(sym, tf, n):\n"
            "    r = mt5.copy_rates_from_pos(sym, tf, 0, n)\n"
            "    if r is None:\n"
            "        return None\n"
            "    return [[int(x[0]), float(x[1]), float(x[2]),"
            " float(x[3]), float(x[4])] for x in r]\n")
        out = {}
        for name, tf, count in (("m15", 15, 300), ("h1", 16385, 1200)):
            rates = conn.eval(f"_dx_rates('{symbol}', {tf}, {count})")
            if not rates or len(rates) < 50:
                raise RuntimeError(
                    f"MT5 {name} rates unavailable: "
                    f"{conn.eval('mt5.last_error()')}")
            out[name] = [(_mt5_server_to_utc(int(r[0])),
                          float(r[1]), float(r[2]),
                          float(r[3]), float(r[4])) for r in rates]
        return out["m15"], out["h1"]
    finally:
        try:
            conn.eval("mt5.shutdown()")
        except Exception:
            pass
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

def send_telegram(cfg, text):
    url = (f"https://api.telegram.org/bot{cfg['telegram_bot_token']}"
           "/sendMessage")
    payload = urllib.parse.urlencode({
        "chat_id": cfg["telegram_chat_id"], "text": text,
        "parse_mode": "HTML"}).encode()
    for i in range(2):
        try:
            with urllib.request.urlopen(url, data=payload,
                                        timeout=30) as resp:
                ok = json.load(resp).get("ok", False)
            if ok:
                return True
            log.warning("Telegram returned not-ok")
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
        f"<b>{signal}</b> — {reason}",
        f"Giá (feed điện thoại): {n(ind['price'], 2)}",
        f"SMA10 {n(ind['sma10'])} · SMA30 {n(ind['sma30'])} · "
        f"RSI {n(ind['rsi'])} · ADX {n(ind['adx'])}",
        f"H1 {ind['h1_trend']} · D1 {ind['d1_trend']} "
        f"(persist {ind['d1_persist']}d, D1 ADX {n(ind['d1_adx'])})",
    ]
    if signal in ("BUY", "SELL"):
        lines.append(f"SL {n(ind['sl'], 2)} · TP {n(ind['tp'], 2)}")
    if source == "mt5":
        lines.append("Nguồn 2: MT5 FTMO qua điện thoại — chỉ phân "
                     "tích, lệnh vẫn qua máy Windows.")
    else:
        lines.append("Nguồn 2: Twelve Data qua điện thoại — chỉ phân "
                     "tích, lệnh vẫn qua máy Windows.")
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
    if cfg.get("mode", "alert") not in ("alert", "full", "both"):
        sys.exit("config.json: mode must be alert, full or both")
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


def run_cycle(cfg, dry_run=False, csvs=None):
    m15, h1, d1, stamp, source = get_bars(cfg, csvs)
    signal, reason, ind = compute_signal(m15, h1, d1)
    post = fmt_post(signal, reason, ind, stamp, source)
    log.info("%s %s — %s", stamp, signal, reason)
    state = load_state()
    mode = cfg.get("mode", "alert")

    # divergence + stale checks vs Windows TA
    alerts = []
    gh = fetch_github_ta()
    diverged = False
    if gh:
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
            age_min = (datetime.now(timezone.utc)
                       - gh_time).total_seconds() / 60
            if age_min > 30 and state.get("stale_alerted") != gh.get(
                    "stamp"):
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
        save_state(state)
        return signal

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
            m15, h1 = fetch_mt5(cfg)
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
