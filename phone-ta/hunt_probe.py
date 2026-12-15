#!/usr/bin/env python3
"""Probe hunt round 2 — small-target rules, small-lot symbols.

Ong chu 2026-12-15 20:49 SGT: "hunt nhe thoi, dat target
nho, hoac tim mot symbol la gia tri lo nho, spread it".
Round 1 (trend-following EURUSD) found 0/864 passing.
Round 2 tests two families on EURUSD, USDJPY, AUDUSD,
EURGBP (FTMO feed, data/history.db):
  A) mean reversion: RSI extreme + deviation from SMA20,
     low-ADX ranging filter, TP small (0.6xSL or to mean).
  B) trend with small target: SMA/RSI/ADX as round 1 but
     TP 0.5-0.7xSL and wider SL 1.5-2.0xATR.
Same pre-registered probe bars: trades/day [0.7, 4.5],
expectancy >= 0R, maxDD <= 25R, worst day >= -6R; cost
1.0 pip round trip; awake gate 12:15 SGT - 12:00 ET.
Rank passing by expectancy desc, then |tpd - 2| asc.
Writes hunt-probe.json/.txt in cwd.
"""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent.parent
DB = REPO / "data" / "history.db"
ET = ZoneInfo("America/New_York")
SGT = ZoneInfo("Asia/Singapore")
SYMBOLS = {
    "EURUSD": {"pip": 0.0001, "pip_usd_001": 0.10},
    "USDJPY": {"pip": 0.01, "pip_usd_001": 0.07},
    "AUDUSD": {"pip": 0.0001, "pip_usd_001": 0.10},
    "EURGBP": {"pip": 0.0001, "pip_usd_001": 0.13},
}
COST_PIPS = 1.0


def load(symbol, tf):
    con = sqlite3.connect(str(DB))
    rows = con.execute(
        "SELECT time, open, high, low, close FROM bars "
        "WHERE symbol=? AND timeframe=? ORDER BY time",
        (symbol, tf)).fetchall()
    con.close()
    return rows


def sma(vals, n):
    out = [None] * len(vals)
    s = 0.0
    for i, v in enumerate(vals):
        s += v
        if i >= n:
            s -= vals[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def rsi(closes, n=14):
    out = [None] * len(closes)
    gain = loss = 0.0
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        g, l = (d, 0.0) if d > 0 else (0.0, -d)
        if i <= n:
            gain += g / n
            loss += l / n
            if i == n:
                out[i] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
        else:
            gain = (gain * (n - 1) + g) / n
            loss = (loss * (n - 1) + l) / n
            out[i] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    return out


def atr_adx(rows, n=14):
    m = len(rows)
    atr = [None] * m
    adx = [None] * m
    tr_s = pdm_s = mdm_s = 0.0
    dx_s = 0.0
    dx_n = 0
    for i in range(1, m):
        h, l, pc = rows[i][2], rows[i][3], rows[i - 1][4]
        ph, pl = rows[i - 1][2], rows[i - 1][3]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        up, dn = h - ph, pl - l
        pdm = up if (up > dn and up > 0) else 0.0
        mdm = dn if (dn > up and dn > 0) else 0.0
        if i <= n:
            tr_s += tr / n
            pdm_s += pdm / n
            mdm_s += mdm / n
            if i < n:
                continue
        else:
            tr_s = (tr_s * (n - 1) + tr) / n
            pdm_s = (pdm_s * (n - 1) + pdm) / n
            mdm_s = (mdm_s * (n - 1) + mdm) / n
        atr[i] = tr_s
        if tr_s > 0:
            pdi = 100 * pdm_s / tr_s
            mdi = 100 * mdm_s / tr_s
            dx = 100 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) else 0.0
            dx_n += 1
            if dx_n <= n:
                dx_s += dx / n
                if dx_n == n:
                    adx[i] = dx_s
            else:
                dx_s = (dx_s * (n - 1) + dx) / n
                adx[i] = dx_s
    return atr, adx


def simulate(signals, opens, highs, lows, closes, atr, day_idx,
             month_key, sl_m, tp_mode, hold, n_days, pip, pip_usd,
             sma20=None, detail=False):
    n = len(opens)
    trades = []
    day_count = {}
    next_ok = 0
    for i, d in signals:
        if i < next_ok:
            continue
        di = day_idx[i]
        if day_count.get(di, 0) >= 4:
            continue
        entry = opens[i + 1]
        sl_dist = sl_m * atr[i]
        if sl_dist <= 0:
            continue
        sl = entry - d * sl_dist
        if tp_mode == "mean" and sma20 is not None and sma20[i] is not None:
            tp = sma20[i]
            if d * (tp - entry) <= 0:
                continue
        else:
            tp = entry + d * float(tp_mode) * sl_dist
        exit_px = None
        exit_i = min(i + 1 + hold, n - 1)
        for k in range(i + 1, min(i + 1 + hold, n)):
            if d == 1:
                if lows[k] <= sl:
                    exit_px, exit_i = sl, k
                    break
                if highs[k] >= tp:
                    exit_px, exit_i = tp, k
                    break
            else:
                if highs[k] >= sl:
                    exit_px, exit_i = sl, k
                    break
                if lows[k] <= tp:
                    exit_px, exit_i = tp, k
                    break
        if exit_px is None:
            exit_px = closes[exit_i]
        pnl_pips = d * (exit_px - entry) / pip - COST_PIPS
        trades.append((i, pnl_pips / (sl_dist / pip), pnl_pips))
        day_count[di] = day_count.get(di, 0) + 1
        next_ok = exit_i + 4
    if len(trades) < 30:
        return None
    rs = [t[1] for t in trades]
    wins = sum(1 for x in rs if x > 0)
    cum = peak = dd = 0.0
    by_day = {}
    by_month = {}
    for i, rm, pp in trades:
        cum += rm
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
        by_day[day_idx[i]] = by_day.get(day_idx[i], 0.0) + rm
        by_month[month_key[i]] = by_month.get(month_key[i], 0.0) + rm
    res = {"trades": len(trades), "win_rate": wins / len(trades),
           "expectancy_r": sum(rs) / len(rs), "total_r": sum(rs),
           "max_dd_r": dd,
           "worst_day_r": min(by_day.values()) if by_day else 0.0,
           "active_day_pct": len(by_day) / max(1, n_days),
           "trades_per_day": round(len(trades) / n_days, 3)}
    if detail:
        half = len(rs) // 2
        usd_day = {}
        usd_total = 0.0
        for i, rm, pp in trades:
            u = pp * pip_usd
            usd_total += u
            usd_day[day_idx[i]] = usd_day.get(day_idx[i], 0.0) + u
        res.update({
            "monthly": {k: round(v, 2) for k, v in sorted(by_month.items())},
            "exp_h1": sum(rs[:half]) / max(1, half),
            "exp_h2": sum(rs[half:]) / max(1, len(rs) - half),
            "usd_total": usd_total,
            "usd_worst_day": min(usd_day.values()) if usd_day else 0.0})
    return res


def hunt_symbol(symbol):
    pip = SYMBOLS[symbol]["pip"]
    pip_usd = SYMBOLS[symbol]["pip_usd_001"]
    m15 = load(symbol, "M15")
    h1 = load(symbol, "H1")
    if len(m15) < 5000:
        return {"symbol": symbol, "error": f"M15 bars {len(m15)}"}
    n = len(m15)
    times = [r[0] for r in m15]
    opens = [r[1] for r in m15]
    highs = [r[2] for r in m15]
    lows = [r[3] for r in m15]
    closes = [r[4] for r in m15]
    smas = {k: sma(closes, k) for k in (10, 12, 20, 30, 34)}
    r = rsi(closes)
    atr, adx = atr_adx(m15)
    day_idx = [0] * n
    month_key = [""] * n
    awake_flags = [False] * n
    day_map = {}
    for i, t in enumerate(times):
        dt = datetime.fromtimestamp(t, tz=timezone.utc)
        dk = dt.date().isoformat()
        if dk not in day_map:
            day_map[dk] = len(day_map)
        day_idx[i] = day_map[dk]
        month_key[i] = dk[:7]
        sgt = dt.astimezone(SGT)
        et = dt.astimezone(ET)
        awake_flags[i] = (sgt.hour * 60 + sgt.minute >= 735
                          and et.hour * 60 + et.minute < 720)
    n_days = len(day_map)
    # H1 direction
    h1c = [x[4] for x in h1]
    h1s = sma(h1c, 20)
    h1dir = [0] * n
    j = 0
    for i, t in enumerate(times):
        while j + 1 < len(h1) and h1[j + 1][0] + 3600 <= t:
            j += 1
        if h1 and h1[j][0] + 3600 <= t and h1s[j] is not None:
            h1dir[i] = 1 if h1c[j] > h1s[j] else -1

    results = []

    def add(signals, params, sl_m, tp_mode, hold):
        res = simulate(signals, opens, highs, lows, closes, atr,
                       day_idx, month_key, sl_m, tp_mode, hold,
                       n_days, pip, pip_usd, sma20=smas[20])
        if res is None:
            return
        res["params"] = params
        res["symbol"] = symbol
        results.append(res)

    # Family A: mean reversion
    s20 = smas[20]
    for thr in (30, 35):
        for dev_k in (0.8, 1.2):
            for adx_max in (25, 30, 999):
                signals = []
                for i in range(40, n - 1):
                    if not awake_flags[i] or r[i] is None \
                            or atr[i] is None or adx[i] is None \
                            or s20[i] is None or adx[i] > adx_max:
                        continue
                    dev = (closes[i] - s20[i]) / atr[i]
                    if r[i] <= thr and dev <= -dev_k:
                        signals.append((i, 1))
                    elif r[i] >= 100 - thr and dev >= dev_k:
                        signals.append((i, -1))
                if len(signals) < 40:
                    continue
                for sl_m in (1.0, 1.5):
                    for tp_mode in (0.6, "mean"):
                        for hold in (12, 24):
                            add(signals,
                                {"family": "MR", "rsi_thr": thr,
                                 "dev_k": dev_k, "adx_max": adx_max,
                                 "sl_atr": sl_m, "tp": str(tp_mode),
                                 "max_hold": hold},
                                sl_m, tp_mode, hold)
    # Family B: trend, small target
    for sf, ss_ in ((10, 30), (12, 34)):
        sfv, ssv = smas[sf], smas[ss_]
        for blo, bhi in ((45, 65), (48, 68)):
            slo, shi = 100 - bhi, 100 - blo
            for adx_min in (15, 18):
                for use_h1 in (True, False):
                    signals = []
                    for i in range(40, n - 1):
                        if not awake_flags[i] or sfv[i] is None \
                                or r[i] is None or atr[i] is None \
                                or adx[i] is None or adx[i] < adx_min:
                            continue
                        if sfv[i] > ssv[i] and blo <= r[i] <= bhi:
                            d = 1
                        elif sfv[i] < ssv[i] and slo <= r[i] <= shi:
                            d = -1
                        else:
                            continue
                        if use_h1 and h1dir[i] != d:
                            continue
                        signals.append((i, d))
                    if len(signals) < 40:
                        continue
                    for sl_m in (1.5, 2.0):
                        for tp_m in (0.5, 0.7):
                            for hold in (12, 16):
                                add(signals,
                                    {"family": "TR", "sma_fast": sf,
                                     "sma_slow": ss_,
                                     "rsi_buy": [blo, bhi],
                                     "adx_min": adx_min,
                                     "h1_filter": use_h1,
                                     "sl_atr": sl_m, "tp": str(tp_m),
                                     "max_hold": hold},
                                    sl_m, tp_m, hold)

    def passes(x):
        return (0.7 <= x["trades_per_day"] <= 4.5
                and x["expectancy_r"] >= 0
                and x["max_dd_r"] <= 25
                and x["worst_day_r"] >= -6)

    ok = [x for x in results if passes(x)]
    pool = ok if ok else results
    pool.sort(key=lambda x: (-x["expectancy_r"],
                             abs(x["trades_per_day"] - 2.0)))
    out = {"symbol": symbol, "bars_m15": n, "days": n_days,
           "candidates": len(results), "passing": len(ok),
           "top": pool[:10]}
    if pool:
        w = pool[0]
        out["winner"] = w
        # detail rerun for winner
        p = w["params"]
        signals = rebuild_signals(p, n, awake_flags, smas, r, atr,
                                  adx, h1dir, closes)
        det = simulate(signals, opens, highs, lows, closes, atr,
                       day_idx, month_key, p["sl_atr"],
                       "mean" if p["tp"] == "mean" else float(p["tp"]),
                       p["max_hold"], n_days, pip, pip_usd,
                       sma20=smas[20], detail=True)
        out["winner_detail"] = det
    return out


def rebuild_signals(p, n, awake_flags, smas, r, atr, adx, h1dir,
                    closes):
    signals = []
    if p["family"] == "MR":
        s20 = smas[20]
        thr, dev_k, adx_max = p["rsi_thr"], p["dev_k"], p["adx_max"]
        for i in range(40, n - 1):
            if not awake_flags[i] or r[i] is None or atr[i] is None \
                    or adx[i] is None or s20[i] is None \
                    or adx[i] > adx_max:
                continue
            dev = (closes[i] - s20[i]) / atr[i]
            if r[i] <= thr and dev <= -dev_k:
                signals.append((i, 1))
            elif r[i] >= 100 - thr and dev >= dev_k:
                signals.append((i, -1))
    else:
        sfv, ssv = smas[p["sma_fast"]], smas[p["sma_slow"]]
        blo, bhi = p["rsi_buy"]
        slo, shi = 100 - bhi, 100 - blo
        for i in range(40, n - 1):
            if not awake_flags[i] or sfv[i] is None or r[i] is None \
                    or atr[i] is None or adx[i] is None \
                    or adx[i] < p["adx_min"]:
                continue
            if sfv[i] > ssv[i] and blo <= r[i] <= bhi:
                d = 1
            elif sfv[i] < ssv[i] and slo <= r[i] <= shi:
                d = -1
            else:
                continue
            if p["h1_filter"] and h1dir[i] != d:
                continue
            signals.append((i, d))
    return signals


def main():
    all_out = {}
    lines = []
    for symbol in SYMBOLS:
        out = hunt_symbol(symbol)
        all_out[symbol] = out
        if "error" in out:
            lines.append(f"{symbol}: ERROR {out['error']}")
            continue
        lines.append(f"== {symbol}: {out['candidates']} candidates, "
                     f"{out['passing']} passing, {out['days']} days ==")
        for x in out["top"][:5]:
            p = x["params"]
            lines.append(
                f"  {p['family']} {p}: n={x['trades']} "
                f"tpd={x['trades_per_day']} WR={x['win_rate']:.1%} "
                f"exp={x['expectancy_r']:+.3f}R total={x['total_r']:+.1f}R "
                f"maxDD={x['max_dd_r']:.1f}R worstDay={x['worst_day_r']:+.1f}R "
                f"activeDays={x['active_day_pct']:.0%}")
        if "winner_detail" in out:
            d = out["winner_detail"]
            lines.append(f"  WINNER halves exp: H1={d['exp_h1']:+.3f}R "
                         f"H2={d['exp_h2']:+.3f}R; $ 0.01 lot total "
                         f"{d['usd_total']:+.2f}, worst day "
                         f"{d['usd_worst_day']:+.2f}")
            lines.append(f"  WINNER monthly R: {d['monthly']}")
    Path("hunt-probe.json").write_text(json.dumps(all_out, indent=1))
    txt = "\n".join(lines)
    Path("hunt-probe.txt").write_text(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
