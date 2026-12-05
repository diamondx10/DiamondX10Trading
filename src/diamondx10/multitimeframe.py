"""Multi-timeframe TA (v1): xu huong khung lon + loc tin hieu khung vao.

Stack v1 (da chot): trend H1 + entry M15. Timing M5 NGOAI v1
(khong dung trong logic tin hieu); H4 NGOAI v1 (khong co trong
SUPPORTED_TIMEFRAMES).

- `resolve_timeframes(cfg)`: doc muc `timeframes:` trong config.
  Thieu muc -> M15-only, loc TAT (tuong thich cu).
- `compute_htf_trend(bars, ...)`: xu huong H1 tu SMA nhanh/cham +
  ADX(14). Do dai SMA lay tu resolve_strategy_params (ghi de rieng
  symbol duoc thua huong mien phi qua co che per_symbol san co —
  KHONG co he thong ghi de thu hai).
- `htf_filter(action, trend)`: loc tin hieu M15 theo trend H1 —
  chan lenh nguoc trend manh, cho qua khi trend yeu / thieu du lieu
  (degradation giong live: khong co du lieu thi khong loc).
- `resample_h1(bars)` + `htf_feature_pair(...)` + `htf_context_at(...)`:
  boi canh H1 cho feature AI (muc 65, FEATURE_VERSION 3): gop bar
  M15 thanh H1 roi lay huong SMA + ADX — cung dinh nghia trend nhu
  compute_htf_trend, nhung tra so (direction, adx) thay vi dict.
- `resample_daily(h1_bars)` + `d1_regime_state(...)` +
  `D1RegimeIndex`: regime D1 cho A3 (muc 87) — trang thai up/down/
  flat tu close ngay D-1 so voi SMA20 cac close ngay; thieu du lieu
  -> 'flat' (khong chan).
- `D1QuantitiesIndex`: ADX14 + do dai chu ky trang thai D1 cho loc
  regime (follow-up hunt 2026-12-05) — ADX14 Wilder tren bar D1 +
  persist (so ngay lien tiep trang thai D1 giu nguyen), tra theo
  ngay dong gan nhat; thieu du lieu -> ADX None / persist None
  (fail-open).
- `PEER_SYMBOLS` + `peer_closes_from_bars(...)` +
  `peer_returns_at(...)` + `peer_feature_values(...)`: boi canh
  cross-asset cho feature AI (muc 65, FEATURE_VERSION 4): moi
  symbol co 2 peer (XAUUSD lay EURUSD + BTCUSD — proxy suc manh
  USD va tam ly rui ro). Peer return tinh bang timestamp
  (forward-fill), khong dung chi so bar — peer co the thieu bar
  trong phien.

Module nay chi tinh toan + loc, KHONG doc MT5 / kho / Telegram.
Live loop (coordinator tich hop sau) goi compute_htf_trend tren bar
H1 that roi truyen dict trend vao generate_signals(htf_trend=...);
backtest goi cung duong do tu kho lich su (xem backtest.py).
"""
import bisect
import math
from datetime import datetime, timezone

from .models.quant import adx as _adx
from .models.quant import adx_series as _adx_series
from .models.quant import sma as _sma

# Khung nen hop le (giong __main__.SUPPORTED_TIMEFRAMES / live).
ALLOWED_TIMEFRAMES = {"M1", "M5", "M15", "H1", "D1"}

# Mac dinh khi config THIEU muc `timeframes:`: M15-only, loc TAT.
# per_symbol (muc 91): ghi de loc trend theo symbol — luon co mat
# trong ban da resolve, mac dinh {} (khong ghi de).
_MISSING_DEFAULTS = {
    "entry": "M15",
    "trend": "H1",
    "timing": "M5",
    "trend_enabled": False,
    "timing_enabled": False,
    "htf_adx_min": 20,
    "trend_bars": 60,
    "per_symbol": {},
}

# Mac dinh tung khoa khi muc `timeframes:` CO nhung thieu khoa:
# trend bat theo mac dinh (loc BAT khi nguoi dung khai muc nay).
_PRESENT_DEFAULTS = {
    "entry": "M15",
    "trend": "H1",
    "timing": "M5",
    "trend_enabled": True,
    "timing_enabled": False,
    "htf_adx_min": 20,
    "trend_bars": 60,
}

# Do dai SMA mac dinh khi khong resolve duoc tu config.
_DEFAULT_SMA_FAST = 5
_DEFAULT_SMA_SLOW = 20

# Peer cross-asset cho feature AI (FEATURE_VERSION 4, muc 65):
# moi symbol co 2 peer — peer1 / peer2 theo thu tu tuple nay
# (thu tu cot peer1_ret_* / peer2_ret_* trong FEATURE_NAMES).
#   XAUUSD -> (EURUSD, BTCUSD): EURUSD la proxy suc manh USD
#     (DXY gom ~57% EUR — vang chay nguoc USD + loi suat thuc),
#     BTCUSD la proxy tam ly rui ro.
#   EURUSD -> (XAUUSD, BTCUSD): vang + crypto la 2 tai san nhay
#     voi USD nhat trong vu tru dx10.
#   BTCUSD -> (EURUSD, XAUUSD): USD + vang la 2 neo doi chieu.
# Symbol khac (ETHUSD, BNBUSD, AMD, INTC, NVDA, ...) dung mac
# dinh (EURUSD, BTCUSD) — cung 2 proxy vi mo / rui ro.
PEER_SYMBOLS = {
    "XAUUSD": ("EURUSD", "BTCUSD"),
    "EURUSD": ("XAUUSD", "BTCUSD"),
    "BTCUSD": ("EURUSD", "XAUUSD"),
}
DEFAULT_PEERS = ("EURUSD", "BTCUSD")

# So giay / bar M15 (dung de doi horizon bar -> moc thoi gian).
_M15_SECONDS = 900


def peer_symbols_for(symbol):
    """2 peer cua 1 symbol theo bang PEER_SYMBOLS (thu tu = thu
    tu cot peer1 / peer2 trong FEATURE_NAMES). Symbol khong co
    trong bang thi dung mac dinh (EURUSD, BTCUSD). Khong bao gio
    raise — symbol None / la thi ve mac dinh."""
    if isinstance(symbol, str):
        return PEER_SYMBOLS.get(symbol, DEFAULT_PEERS)
    return DEFAULT_PEERS


def peer_closes_from_bars(bars):
    """Chuan hoa list bar peer thanh list (time, close) sap theo
    time tang dan, trung time thi bar sau thang (ghi de) — de
    peer_returns_at tra cuu nhi phan, khong quet tuyen tinh moi
    mau. Bar rac (thieu time / close <= 0) thi bo qua."""
    by_time = {}
    for b in (bars or []):
        if not isinstance(b, dict):
            continue
        try:
            t = float(b["time"])
            close = float(b["close"])
        except (KeyError, TypeError, ValueError):
            continue
        if close <= 0:
            continue
        by_time[t] = close
    return sorted(by_time.items())


def peer_returns_at(peer_closes, t_time, horizons=(1, 5, 20),
                    bar_seconds=_M15_SECONDS):
    """Log return cua 1 peer tai thoi diem t_time (khong lookahead).

    peer_closes: list (time, close) sap theo time (xem
    peer_closes_from_bars). Close tai moc u = close cua bar peer
    cuoi cung co time <= u (forward-fill) — peer thieu bar trong
    phien (nghi cuoi tuan / gap) van tinh duoc, khong dung chi so
    bar. Tra tuple log(close[t] / close[t - h*bar_seconds]) cho
    moi h trong horizons, hoac None khi: khong co bar peer nao
    <= t, khong co bar peer nao <= t - h (peer bat dau muon hon),
    hoac gia <= 0. None = caller skip mau / suy giam, KHONG dien
    0 gia.
    """
    if not peer_closes:
        return None
    try:
        t_time = float(t_time)
    except (TypeError, ValueError):
        return None

    def _close_at(u):
        # Vi tri chen sau phan tu cuoi co time <= u.
        idx = bisect.bisect_right(peer_closes, (u, float("inf"))) - 1
        if idx < 0:
            return None
        return peer_closes[idx][1]

    close_t = _close_at(t_time)
    if close_t is None or close_t <= 0:
        return None
    out = []
    for h in horizons:
        try:
            lag = int(h) * int(bar_seconds)
        except (TypeError, ValueError):
            return None
        close_lag = _close_at(t_time - lag)
        if close_lag is None or close_lag <= 0:
            return None
        out.append(math.log(close_t / close_lag))
    return tuple(out)


def peer_closes_index(peer_bars, symbol):
    """{peer: [(time, close)]} cho 2 peer cua symbol — chuan bi 1
    lan truoc khi tinh peer_feature_values cho nhieu mau (tra cuu
    nhi phan, khong quet lai moi mau). peer_bars: dict
    {symbol: [bar]}. Raise ValueError neu peer_bars khong phai
    dict, hoac thieu bar cua 1 peer (ghi ro ten peer — chay
    backfill peer do truoc) — khong dien bar gia lang le."""
    if not isinstance(peer_bars, dict):
        raise ValueError(
            "peer_bars phai la dict {symbol: [bar]}, nhan %r"
            % (type(peer_bars).__name__,))
    index = {}
    for peer in peer_symbols_for(symbol):
        bars = peer_bars.get(peer)
        if not bars:
            raise ValueError(
                "thieu bar peer %s cho symbol %s — chay backfill "
                "peer truoc (vd `backfill --symbol %s`) roi train "
                "lai" % (peer, symbol, peer))
        index[peer] = peer_closes_from_bars(bars)
    return index


def peer_feature_values(peer_closes_by_symbol, symbol, t_time,
                        horizons=(1, 5, 20)):
    """6 cot peer cho build_features tai thoi diem t_time:
    (peer1_ret_1, peer1_ret_5, peer1_ret_20,
     peer2_ret_1, peer2_ret_5, peer2_ret_20) — peer1 / peer2 theo
    peer_symbols_for(symbol). peer_closes_by_symbol: {peer:
    [(time, close)]} — caller chuan bi 1 lan bang
    peer_closes_from_bars (tra cuu nhi phan, khong quet lai moi
    mau). Tra None neu bat ky peer nao thieu du lieu (xem
    peer_returns_at) — caller skip mau / suy giam, khong dien 0.
    """
    out = []
    for peer in peer_symbols_for(symbol):
        closes = (peer_closes_by_symbol or {}).get(peer)
        rets = peer_returns_at(closes, t_time, horizons)
        if rets is None:
            return None
        out.extend(rets)
    return tuple(out)


def resolve_timeframes(cfg):
    """Doc muc `timeframes:` trong config ve dict day du 7 khoa.

    Thieu muc / cfg None / cfg khong phai dict -> M15-only, loc TAT
    (trend_enabled False — hanh vi cu giu nguyen). Co muc -> moi
    khoa thieu lay mac dinh rieng (trend_enabled mac dinh True).
    entry/trend/timing phai nam trong {M1, M5, M15, H1, D1} (ke ca
    H4) neu khong -> ValueError neu ro gia tri la. Khong bao gio
    raise khi thieu / None cfg.
    """
    if not isinstance(cfg, dict):
        return dict(_MISSING_DEFAULTS)
    section = cfg.get("timeframes")
    if not isinstance(section, dict):
        return dict(_MISSING_DEFAULTS)
    out = {}
    for key, default in _PRESENT_DEFAULTS.items():
        out[key] = section.get(key, default)
    for key in ("entry", "trend", "timing"):
        value = out[key]
        if value not in ALLOWED_TIMEFRAMES:
            raise ValueError(
                f"timeframes.{key} khong hop le: {value!r} "
                f"(chon trong {sorted(ALLOWED_TIMEFRAMES)})")
    for key in ("trend_enabled", "timing_enabled"):
        out[key] = bool(out[key])
    for key in ("htf_adx_min", "trend_bars"):
        try:
            out[key] = int(out[key])
        except (TypeError, ValueError):
            raise ValueError(
                f"timeframes.{key} phai la so nguyen, nhan "
                f"{out[key]!r}")
    out["per_symbol"] = _resolve_tf_per_symbol(section.get("per_symbol"))
    return out


def _resolve_tf_per_symbol(raw):
    """Ghi de timeframes theo symbol (muc 91, v56): chi khoa
    `trend_enabled` duoc phep — {SYMBOL: {trend_enabled: bool}}.
    None / thieu -> {} (khong ghi de, moi symbol theo co global).
    Sai cau truc / khoa la -> ValueError LOUD (giong cac khoa khac
    cua muc timeframes)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(
            f"timeframes.per_symbol phai la dict, nhan "
            f"{type(raw).__name__}")
    out = {}
    for symbol, entry in raw.items():
        if not isinstance(entry, dict):
            raise ValueError(
                f"timeframes.per_symbol.{symbol} phai la dict, "
                f"nhan {type(entry).__name__}")
        extra = set(entry) - {"trend_enabled"}
        if extra:
            raise ValueError(
                f"timeframes.per_symbol.{symbol}: khoa khong biet: "
                f"{', '.join(sorted(extra))} (chi co: trend_enabled)")
        resolved = {}
        if "trend_enabled" in entry:
            resolved["trend_enabled"] = bool(entry["trend_enabled"])
        out[str(symbol)] = resolved
    return out


def trend_enabled_for(tf_cfg, symbol):
    """Loc trend HTF co BAT cho `symbol` nay khong (muc 91, v56).

    Ghi de rieng o `timeframes.per_symbol.<SYMBOL>.trend_enabled`
    thang co global `timeframes.trend_enabled`; khong co ghi de thi
    theo global. tf_cfg la dict da qua resolve_timeframes (hoac dict
    tho co 2 khoa tren — doc defensive, khong raise). Dung boi
    backtest / live / CLI de NVDA tat loc H1 trong khi INTC (cung
    desk us_securities) van bat — co global khong du chi tiet.
    """
    if not isinstance(tf_cfg, dict):
        return False
    per_symbol = tf_cfg.get("per_symbol") or {}
    entry = per_symbol.get(symbol) or {}
    if "trend_enabled" in entry:
        return bool(entry["trend_enabled"])
    return bool(tf_cfg.get("trend_enabled"))


def any_trend_enabled(tf_cfg, symbols):
    """True neu it nhat 1 symbol trong `symbols` bat loc trend
    (theo trend_enabled_for) — caller dung de quyet co nap bar
    trend hay khong."""
    return any(trend_enabled_for(tf_cfg, s) for s in (symbols or []))


def _sma_lengths(cfg, desk, symbol):
    """Do dai SMA cho trend: resolve theo (desk, symbol) khi du
    ca 3 (cfg + desk + symbol), neu khong thi mac dinh 5/20.
    Resolve loi (vd symbol la) thi roi ve mac dinh — trend khong
    duoc crash vi config; khong bao gio raise."""
    if cfg is None or desk is None or symbol is None:
        return _DEFAULT_SMA_FAST, _DEFAULT_SMA_SLOW
    try:
        from .strategies.registry import resolve_strategy_params
        params = resolve_strategy_params(cfg, desk, symbol)
    except Exception:  # noqa: BLE001 — roi ve mac dinh, khong raise
        return _DEFAULT_SMA_FAST, _DEFAULT_SMA_SLOW
    try:
        return int(params["sma_fast"]), int(params["sma_slow"])
    except (KeyError, TypeError, ValueError):
        return _DEFAULT_SMA_FAST, _DEFAULT_SMA_SLOW


def _unknown(timeframe, bars_n, reason, htf_adx_min, fast=None, slow=None):
    """Dict trend 'unknown' chuan (thieu du lieu / khong tinh duoc)."""
    return {"timeframe": timeframe, "direction": "unknown",
            "adx": None, "sma_fast": fast, "sma_slow": slow,
            "trusted": False, "bars": bars_n, "reason": reason,
            "htf_adx_min": htf_adx_min}


def compute_htf_trend(bars, cfg=None, *, timeframe="H1", desk=None,
                      symbol=None):
    """Xu huong khung lon (mac dinh H1) tu list bar OHLC.

    Tra dict {timeframe, direction, adx, sma_fast, sma_slow,
    trusted, bars, reason, htf_adx_min}:
    - direction: "up" (SMA nhanh > SMA cham), "down" (<), "neutral"
      (=), "unknown" (thieu du lieu / khong tinh duoc).
    - trusted: ADX(14) tinh duoc va >= htf_adx_min (mac dinh 20).
    - bars: so bar da nhan. Can toi thieu max(sma_slow, 15) + 1 bar;
      it hon -> direction "unknown", adx None, trusted False.
    Khong bao gio raise tren bar ngan / rong — tra dict "unknown".
    """
    tf_cfg = resolve_timeframes(cfg)
    htf_adx_min = tf_cfg["htf_adx_min"]
    bars = list(bars or [])
    fast_p, slow_p = _sma_lengths(cfg, desk, symbol)
    need = max(slow_p, 15) + 1
    if len(bars) < need:
        return _unknown(
            timeframe, len(bars),
            f"{timeframe}: not enough data ({len(bars)}/{need} bars) — "
            "trend cannot be determined",
            htf_adx_min)
    try:
        closes = [b["close"] for b in bars]
        highs = [b["high"] for b in bars]
        lows = [b["low"] for b in bars]
        fast = _sma(closes, fast_p)
        slow = _sma(closes, slow_p)
        adx_val = _adx(highs, lows, closes, 14)
    except (KeyError, TypeError, ValueError):
        return _unknown(
            timeframe, len(bars),
            f"{timeframe}: could not compute SMA/ADX — "
            "trend cannot be determined",
            htf_adx_min)
    if fast is None or slow is None:
        return _unknown(
            timeframe, len(bars),
            f"{timeframe}: could not compute SMA/ADX — "
            "trend cannot be determined",
            htf_adx_min, fast, slow)
    if fast > slow:
        direction, relation, label = "up", ">", "trend UP"
    elif fast < slow:
        direction, relation, label = "down", "<", "trend DOWN"
    else:
        direction, relation, label = "neutral", "==", "trend neutral"
    trusted = adx_val is not None and adx_val >= htf_adx_min
    adx_txt = f"{adx_val:.1f}" if adx_val is not None else "?"
    reason = (f"{timeframe}: SMA{fast_p} ({fast:.3f}) {relation} "
              f"SMA{slow_p} ({slow:.3f}), ADX {adx_txt} — {label}")
    if not trusted:
        reason += " (ADX low — not reliable enough)"
    return {"timeframe": timeframe, "direction": direction,
            "adx": adx_val, "sma_fast": fast, "sma_slow": slow,
            "trusted": trusted, "bars": len(bars), "reason": reason,
            "htf_adx_min": htf_adx_min}


def resample_h1(bars):
    """Gop bar M15 thanh bar H1 (OHLC theo gio).

    Chi tra bucket du 4 bar M15 (gio day du); bucket thieu bar
    (kho co gap / gio hien tai chua dong) thi bo qua — khong doan
    gia dong cua cua gio chua dong (lookahead). Tra list dict
    {time, open, high, low, close, volume} sap theo time (time =
    dau gio). Bar rac (thieu time / gia) thi bo qua.
    """
    buckets = {}
    for b in bars or []:
        if not isinstance(b, dict):
            continue
        try:
            t = int(b["time"])
            open_ = float(b["open"])
            high = float(b["high"])
            low = float(b["low"])
            close = float(b["close"])
        except (KeyError, TypeError, ValueError):
            continue
        buckets.setdefault(t // 3600 * 3600, []).append(
            (t, open_, high, low, close,
             float(b.get("volume") or 0.0)))
    out = []
    for start in sorted(buckets):
        group = sorted(buckets[start], key=lambda x: x[0])
        if len(group) != 4:
            continue
        out.append({"time": start,
                    "open": group[0][1],
                    "high": max(g[2] for g in group),
                    "low": min(g[3] for g in group),
                    "close": group[-1][4],
                    "volume": sum(g[5] for g in group)})
    return out


# --- Regime D1 (muc 87 — A3: C1 + loc regime D1) -----------------------
# Dinh nghia GOC tu hunt F1 (hunt/f1-regime-filter/regime.py):
# bar D1 gop tu H1 theo ngay UTC; SMA cua cac close ngay. Trang thai
# cho ngay D dung bar D1 DA DONG HOAN TOAN qua D-1 (bar ngay D chi
# dong o 00:00 UTC ngay D+1 nen M15 bar ngay D chi thay trang thai
# qua D-1 — KHONG lookahead): up neu close(D-1) > SMA(D-1), down
# neu <, flat neu bang hoac chua du close de tinh SMA. Live lay bar
# D1 that tu MT5; backtest gop H1 -> D1 bang resample_daily (cung
# logic nhu regime.build_daily) roi dung D1RegimeIndex (tinh 1 lan,
# tra theo ngay). Thieu du lieu -> 'flat' (khong chan — fail-open
# nhu loc H1, khong bao gio doan mo).
def resample_daily(h1_bars):
    """Gop bar H1 thanh bar D1 (OHLC theo ngay UTC).

    Cung logic nhu hunt regime.build_daily: open = mo cua bar H1
    dau ngay, high/low = cuc tri trong ngay, close = dong cua bar
    H1 cuoi ngay; `time` = time bar H1 dau ngay. Bar rac (thieu
    time / gia) thi bo qua. Tra list dict {date, time, open, high,
    low, close} sap theo ngay.
    """
    daily = {}
    for b in h1_bars or []:
        if not isinstance(b, dict):
            continue
        try:
            t = int(b["time"])
            open_ = float(b["open"])
            high = float(b["high"])
            low = float(b["low"])
            close = float(b["close"])
        except (KeyError, TypeError, ValueError):
            continue
        day = datetime.fromtimestamp(t, tz=timezone.utc).date().isoformat()
        if day not in daily:
            daily[day] = {"date": day, "time": t, "open": open_,
                          "high": high, "low": low, "close": close}
        else:
            bar = daily[day]
            bar["high"] = max(bar["high"], high)
            bar["low"] = min(bar["low"], low)
            bar["close"] = close
    return [daily[k] for k in sorted(daily)]


def _regime_from_closes(closes, sma_period):
    """Trang thai tu list close ngay (sap theo ngay, ket thuc o ngay
    D-1 — ngay dong gan nhat truoc ngay can xet): up neu close cuoi
    > SMA(sma_period) cua sma_period close cuoi, down neu <, flat
    neu bang hoac chua du close."""
    if len(closes) < sma_period:
        return "flat"
    window = closes[-sma_period:]
    avg = sum(window) / sma_period
    last = closes[-1]
    if last > avg:
        return "up"
    if last < avg:
        return "down"
    return "flat"


def d1_regime_state(d1_bars, epoch, sma_period=20):
    """Trang thai D1 ('up'/'down'/'flat') tai thoi diem epoch.

    Chi dung bar D1 co ngay < ngay UTC cua epoch (bar ngay D chua
    dong — dong o 00:00 UTC ngay D+1). Thieu bar / chua du close
    cho SMA -> 'flat' (khong chan — fail-open nhu loc H1).
    epoch khong phai so / khong xac dinh duoc ngay -> 'flat'.
    """
    if not d1_bars:
        return "flat"
    try:
        day = datetime.fromtimestamp(int(epoch), tz=timezone.utc).date()
    except (TypeError, ValueError, OverflowError, OSError):
        return "flat"
    dated = []
    for b in d1_bars:
        if not isinstance(b, dict) or "time" not in b or "close" not in b:
            continue
        try:
            t = int(b["time"])
            close = float(b["close"])
        except (TypeError, ValueError):
            continue
        if datetime.fromtimestamp(t, tz=timezone.utc).date() < day:
            dated.append((t, close))
    dated.sort(key=lambda x: x[0])
    return _regime_from_closes([c for _, c in dated], sma_period)


def d1_regimes_for_periods(d1_bars, epoch, periods):
    """Trang thai D1 cho nhieu chu ky SMA: {sma_period: state}."""
    return {int(p): d1_regime_state(d1_bars, epoch, int(p))
            for p in (periods or [])}


class D1RegimeIndex:
    """Chi muc trang thai D1 theo ngay — tinh 1 lan tu bar D1 roi
    tra O(1) theo thoi diem (dung cho backtest chay hang chuc nghin
    bar M15). Cung dinh nghia nhu d1_regime_state: ngay D thay
    trang thai tinh tu cac close ngay < D."""

    def __init__(self, d1_bars, sma_period=20):
        self.sma_period = int(sma_period)
        by_date = {}
        for b in d1_bars or []:
            if not isinstance(b, dict) or "time" not in b or "close" not in b:
                continue
            try:
                day = datetime.fromtimestamp(
                    int(b["time"]), tz=timezone.utc).date().isoformat()
                close = float(b["close"])
            except (TypeError, ValueError, OverflowError, OSError):
                continue
            by_date[day] = close  # 1 bar/ngay; trung ngay thi lay bar sau
        self._dates = sorted(by_date)
        self._closes = [by_date[d] for d in self._dates]

    def state_at(self, epoch):
        """Trang thai D1 tai thoi diem epoch ('up'/'down'/'flat').

        Dung cac close ngay < ngay cua epoch (giong het
        d1_regime_state, ke ca ngay khong co bar — vd cuoi tuan dung
        close ngay giao dich truoc do); chua du close cho SMA ->
        'flat'."""
        try:
            day = datetime.fromtimestamp(
                int(epoch), tz=timezone.utc).date().isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            return "flat"
        i = bisect.bisect_left(self._dates, day)
        closes = self._closes[max(0, i - self.sma_period):i]
        return _regime_from_closes(closes, self.sma_period)


class D1QuantitiesIndex:
    """Chi muc ADX14 + do dai chu ky trang thai D1 — tinh 1 lan tu
    bar D1 roi tra O(1) theo thoi diem (dung cho backtest / live khi
    can loc regime D1).

    Cung dinh nghia nhu hunt regime build_daily (hunt-no-gate.md
    §2.3 — follow-up hunt 2026-12-05):
    - ADX14 Wilder tren bar D1 (cung cong thuc repo
      models.quant.adx_series, chuoi day du; None cho 14 bar dau).
    - state_raw: 'up'/'down' khi close ngay >/< SMA20 cac close
      ngay, 'flat' khi bang hoac chua du 20 close (20 bar dau ep
      'flat', giong replica).
    - persist: do dai chuoi state_raw giong nhau ket thuc o ngay
      dong gan nhat truoc ngay can xet; ngay dau tien (chua co
      ngay dong nao) = 0 — giong replica (persist[0] = 0).
    Tra theo thoi diem epoch, chi dung bar D1 co ngay < ngay cua
    epoch (khong lookahead — giong D1RegimeIndex.state_at).
    """

    def __init__(self, d1_bars, sma_period=20, adx_period=14):
        self.sma_period = int(sma_period)
        self.adx_period = int(adx_period)
        by_date = {}
        for b in d1_bars or []:
            if not isinstance(b, dict) or "time" not in b:
                continue
            try:
                day = datetime.fromtimestamp(
                    int(b["time"]), tz=timezone.utc).date().isoformat()
                o = float(b["open"])
                h = float(b["high"])
                l = float(b["low"])
                c = float(b["close"])
            except (TypeError, ValueError, OverflowError, OSError):
                continue
            by_date[day] = (o, h, l, c)  # 1 bar/ngay; trung ngay lay sau
        self._dates = sorted(by_date)
        self._highs = [by_date[d][1] for d in self._dates]
        self._lows = [by_date[d][2] for d in self._dates]
        self._closes = [by_date[d][3] for d in self._dates]
        n = len(self._dates)
        # SMA(sma_period) cac close ngay (None khi chua du close).
        self._sma = [None] * n
        for i in range(n):
            if i + 1 >= self.sma_period:
                self._sma[i] = sum(
                    self._closes[i - self.sma_period + 1:i + 1]
                    ) / self.sma_period
        # state_raw + do dai chuoi (run) ket thuc o moi ngay.
        self._state_raw = []
        for i in range(n):
            if i < self.sma_period or self._sma[i] is None:
                self._state_raw.append("flat")
            elif self._closes[i] > self._sma[i]:
                self._state_raw.append("up")
            elif self._closes[i] < self._sma[i]:
                self._state_raw.append("down")
            else:
                self._state_raw.append("flat")
        self._run = []
        for i in range(n):
            if i == 0:
                self._run.append(1)
            elif self._state_raw[i] == self._state_raw[i - 1]:
                self._run.append(self._run[i - 1] + 1)
            else:
                self._run.append(1)
        # ADX14 Wilder tren toan bo chuoi ngay (None cho 14 bar dau).
        self._adx = _adx_series(self._highs, self._lows, self._closes,
                                self.adx_period) if n else []

    def _closed_index(self, epoch):
        """Index cua bar D1 dong gan nhat truoc ngay cua epoch
        (-1 neu chua co ngay dong nao / epoch khong xac dinh)."""
        try:
            day = datetime.fromtimestamp(
                int(epoch), tz=timezone.utc).date().isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            return -1
        return bisect.bisect_left(self._dates, day) - 1

    def adx_at(self, epoch):
        """ADX14 D1 cua ngay dong gan nhat (float), hoac None khi
        chua du 15 bar D1 / khong co ngay dong nao (fail-open nhu
        d1_countertrend — rule dung gia tri nay khong duoc chan)."""
        k = self._closed_index(epoch)
        if k < 0 or k >= len(self._adx):
            return None
        v = self._adx[k]
        return None if v is None else float(v)

    def persist_at(self, epoch):
        """Do dai chuoi trang thai D1 ket thuc o ngay dong gan nhat
        (int >= 0). 0 khi co bar D1 nhung chua co ngay dong nao
        (ngay dau tien — giong replica); None chi khi khong co bar
        D1 nao (fail-open)."""
        if not self._dates:
            return None
        k = self._closed_index(epoch)
        if k < 0:
            return 0
        return int(self._run[k])


def htf_feature_pair(h1_bars, sma_fast=5, sma_slow=20):
    """(direction, adx_scaled) cho feature AI tu list bar H1.

    Cung dinh nghia trend nhu compute_htf_trend (SMA nhanh/cham +
    ADX(14)) nhung tra so thay vi dict, de ghep vao vector feature:
    direction +1.0 (SMA_fast > SMA_slow), -1.0 (<), 0.0 (= hoac
    khong tinh duoc); adx_scaled = ADX(14)/100 (0..1), 0.0 neu
    khong tinh duoc. Khong bao gio raise — thieu du lieu thi
    (0.0, 0.0).
    """
    bars = list(h1_bars or [])
    try:
        fast_p, slow_p = int(sma_fast), int(sma_slow)
    except (TypeError, ValueError):
        return (0.0, 0.0)
    need = max(slow_p, 15) + 1
    if len(bars) < need:
        return (0.0, 0.0)
    try:
        closes = [float(b["close"]) for b in bars]
        highs = [float(b["high"]) for b in bars]
        lows = [float(b["low"]) for b in bars]
        fast = _sma(closes, fast_p)
        slow = _sma(closes, slow_p)
        adx_val = _adx(highs, lows, closes, 14)
    except (KeyError, TypeError, ValueError):
        return (0.0, 0.0)
    if fast is None or slow is None:
        return (0.0, 0.0)
    direction = 1.0 if fast > slow else (-1.0 if fast < slow else 0.0)
    adx_scaled = (float(adx_val) / 100.0
                  if adx_val is not None else 0.0)
    return (direction, adx_scaled)


def htf_context_at(h1_bars, t_time, sma_fast=5, sma_slow=20, cache=None):
    """Boi canh H1 tai thoi diem M15 t_time (khong lookahead).

    Chi dung bar H1 DA DONG truoc t_time (bar H1 mo o h dong o
    h+3600 — lay cac bar co time + 3600 <= t_time). Tra
    (direction, adx_scaled) nhu htf_feature_pair. cache (dict,
    tuy chon) luu theo thoi gian bar H1 dong gan nhat + do dai
    SMA — trend chi doi khi co bar H1 moi dong (moi 4 bar M15)
    nen goi lap khong tinh lai SMA/ADX.
    """
    try:
        t_time = float(t_time)
    except (TypeError, ValueError):
        return (0.0, 0.0)
    closed = []
    for b in (h1_bars or []):
        if not isinstance(b, dict):
            continue
        try:
            bt = float(b.get("time", 0))
        except (TypeError, ValueError):
            continue
        if bt + 3600 <= t_time:
            closed.append(b)
    closed.sort(key=lambda b: float(b.get("time", 0)))
    if not closed:
        return (0.0, 0.0)
    try:
        key = (float(closed[-1].get("time", 0)),
               int(sma_fast), int(sma_slow))
    except (TypeError, ValueError):
        return (0.0, 0.0)
    if cache is not None and key in cache:
        return cache[key]
    pair = htf_feature_pair(closed, sma_fast, sma_slow)
    if cache is not None:
        cache[key] = pair
    return pair


def htf_filter(action, trend):
    """Loc tin hieu M15 theo trend H1. Tra (allowed, note).

    - trend None (tinh nang tat) -> (True, "").
    - HOLD -> (True, "") (loc chi ap cho BUY/SELL).
    - direction "unknown" (thieu du lieu) -> cho qua, ghi chu.
    - trusted False (ADX duoi nguong) -> cho qua, ghi chu.
    - "up": BUY dong thuan -> cho; SELL -> chan.
    - "down": nguoc lai. "neutral" -> cho, ghi chu trung lap.
    note la chuoi rong khi khong co gi can ghi them (tat / HOLD).
    """
    if action == "HOLD":
        return True, ""
    if trend is None:
        return True, ""
    if not isinstance(trend, dict):
        return True, ""
    tf = trend.get("timeframe") or "H1"
    direction = trend.get("direction")
    adx_val = trend.get("adx")
    htf_adx_min = trend.get("htf_adx_min", 20)
    adx_txt = f"{adx_val:.1f}" if adx_val is not None else "?"
    if direction not in ("up", "down", "neutral"):
        return True, (f"[HTF {tf}: no data — filter not applied]")
    if not trend.get("trusted"):
        return True, (f"[HTF {tf}: ADX low ({adx_txt} < {htf_adx_min}) "
                      "— filter not applied]")
    if direction == "up":
        if action == "BUY":
            return True, (f"[HTF {tf}: trend UP, ADX {adx_txt} "
                          "— in agreement]")
        if action == "SELL":
            return False, f"[HTF {tf}: trend UP — SELL blocked]"
    if direction == "down":
        if action == "SELL":
            return True, (f"[HTF {tf}: trend DOWN, ADX {adx_txt} "
                          "— in agreement]")
        if action == "BUY":
            return False, f"[HTF {tf}: trend DOWN — BUY blocked]"
    # direction == "neutral"
    return True, f"[HTF {tf}: trend neutral — allowed]"


__all__ = ["ALLOWED_TIMEFRAMES", "resolve_timeframes",
           "compute_htf_trend", "htf_filter", "resample_daily",
           "d1_regime_state", "d1_regimes_for_periods", "D1RegimeIndex",
           "D1QuantitiesIndex"]
