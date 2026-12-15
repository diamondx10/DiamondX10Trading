#!/usr/bin/env python3
"""EU9 hunt — EURUSD loose probe rule (ong chu 2026-12-15).

Purpose: probe the live order path with fixed 0.01 lot and
keep the account active; NOT a profit candidate revival
(multi-symbol programme stays closed for profit rules).
Pre-registered probe bars: trades/day in [0.7, 4.5],
expectancy >= 0R, max drawdown <= 25R, worst day >= -6R.
Rank passing candidates by expectancy desc, then closeness
of trades/day to 2.0. Costs: 1.0 pip round trip. SL-first
intrabar resolution (conservative). Awake entry gate
12:15 SGT - 12:00 ET on the signal bar (zoneinfo).
Reads EURUSD bars from data/history.db (FTMO feed).
Writes hunt-eu9.json + hunt-eu9.txt in cwd, prints summary.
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
PIP = 0.0001
COST_PIPS = 1.0


def load(tf):
    con = sqlite3.connect(str(DB))
    rows = con.execute(
        "SELECT time, open, high, low, close FROM bars "
        "WHERE symbol='EURUSD' AND timeframe=? ORDER BY time",
        (tf,)).fetchall()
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


def main():
    m15 = load("M15")
    h1 = load("H1")
    d1 = load("D1")
    if len(m15) < 5000:
        print(f"EURUSD M15 bars too few: {len(m15)}")
        return 1
    n = len(m15)
    times = [r[0] for r in m15]
    opens = [r[1] for r in m15]
    highs = [r[2] for r in m15]
    lows = [r[3] for r in m15]
    closes = [r[4] for r in m15]
    smas = {k: sma(closes, k) for k in (10, 12, 30, 34)}
    r = rsi(closes)
    atr, adx = atr_adx(m15)
    # per-bar day index, month key, awake flag (computed once)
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
    # H1 / D1 direction per M15 bar (last closed higher bar)
    def higher_dir(rows, span):
        cs = [x[4] for x in rows]
        ss = sma(cs, 20)
        out = [0] * n
        j = 0
        for i, t in enumerate(times):
            while j + 1 < len(rows) and rows[j + 1][0] + span <= t:
                j += 1
            if rows[j][0] + span <= t and ss[j] is not None:
                out[i] = 1 if cs[j] > ss[j] else -1
        return out
    h1dir = higher_dir(h1, 3600)
    d1dir = higher_dir(d1, 86400)

    bands = [(45, 65), (48, 68), (50, 70)]
    results = []
    # signal lists per (sma pair, band, adx, h1, d1)
    for sf, ss_ in ((10, 30), (12, 34)):
        sfv, ssv = smas[sf], smas[ss_]
        for blo, bhi in bands:
            slo, shi = 100 - bhi, 100 - blo
            for adx_min in (15, 18):
                for use_h1 in (True, False):
                    for use_d1 in (True, False):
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
                            if use_d1 and d1dir[i] != d:
                                continue
                            signals.append((i, d))
                        if len(signals) < 40:
                            continue
                        for sl_m in (1.0, 1.2, 1.5):
                            for tp_m in (0.8, 1.0, 1.25):
                                for hold in (16, 24):
                                    res = simulate(
                                        signals, opens, highs, lows,
                                        closes, atr, day_idx, month_key,
                                        sl_m, tp_m, hold, n_days)
                                    if res is None:
                                        continue
                                    res["params"] = {
                                        "sma_fast": sf, "sma_slow": ss_,
                                        "rsi_buy": [blo, bhi],
                                        "rsi_sell": [slo, shi],
                                        "adx_min": adx_min,
                                        "h1_filter": use_h1,
                                        "d1_align": use_d1,
                                        "sl_atr": sl_m, "tp_mult": tp_m,
                                        "max_hold": hold}
                                    results.append(res)
    print(f"candidates evaluated: {len(results)} over {n_days} days")

    def passes(x):
        return (0.7 <= x["trades_per_day"] <= 4.5
                and x["expectancy_r"] >= 0
                and x["max_dd_r"] <= 25
                and x["worst_day_r"] >= -6)

    ok = [x for x in results if passes(x)]
    pool = ok if ok else results
    pool.sort(key=lambda x: (-x["expectancy_r"],
                             abs(x["trades_per_day"] - 2.0)))
    top = pool[:15]
    winner = pool[0] if pool else None
    out = {"symbol": "EURUSD", "bars_m15": n, "days": n_days,
           "candidates": len(results), "passing": len(ok),
           "bars_rule": "tpd[0.7,4.5] exp>=0 maxdd<=25R worstday>=-6R",
           "winner": winner, "top": top}
    lines = [f"EU9 hunt: {len(results)} candidates, {len(ok)} passing, "
             f"{n_days} days, M15 bars {n}"]
    for x in top[:10]:
        p = x["params"]
        lines.append(
            f"SMA{p['sma_fast']}/{p['sma_slow']} RSI{p['rsi_buy']} "
            f"ADX>={p['adx_min']} H1={int(p['h1_filter'])} "
            f"D1={int(p['d1_align'])} SL{p['sl_atr']}x TP{p['tp_mult']}x "
            f"hold{p['max_hold']}: n={x['trades']} "
            f"tpd={x['trades_per_day']} WR={x['win_rate']:.1%} "
            f"exp={x['expectancy_r']:+.3f}R total={x['total_r']:+.1f}R "
            f"maxDD={x['max_dd_r']:.1f}R worstDay={x['worst_day_r']:+.1f}R "
            f"activeDays={x['active_day_pct']:.0%}")
    if winner:
        p = winner["params"]
        # rebuild winner signals for detail
        sfv, ssv = smas[p["sma_fast"]], smas[p["sma_slow"]]
        blo, bhi = p["rsi_buy"]
        slo, shi = p["rsi_sell"]
        signals = []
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
            if p["d1_align"] and d1dir[i] != d:
                continue
            signals.append((i, d))
        det = simulate(signals, opens, highs, lows, closes, atr,
                       day_idx, month_key, p["sl_atr"], p["tp_mult"],
                       p["max_hold"], n_days, detail=True)
        out["winner_detail"] = det
        lines.append(f"WINNER monthly R: {det['monthly']}")
        lines.append(f"WINNER halves exp: H1={det['exp_h1']:+.3f}R "
                     f"H2={det['exp_h2']:+.3f}R; $ at 0.01 lot total "
                     f"{det['usd_total']:+.2f}, worst day "
                     f"{det['usd_worst_day']:+.2f}")
    Path("hunt-eu9.json").write_text(json.dumps(out, indent=1))
    txt = "\n".join(lines)
    Path("hunt-eu9.txt").write_text(txt)
    print(txt)
    return 0


def simulate(signals, opens, highs, lows, closes, atr, day_idx,
             month_key, sl_m, tp_m, hold, n_days, detail=False):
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
        tp = entry + d * tp_m * sl_dist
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
        pnl_pips = d * (exit_px - entry) / PIP - COST_PIPS
        trades.append((i, pnl_pips / (sl_dist / PIP), pnl_pips))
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
            u = pp * 0.10
            usd_total += u
            usd_day[day_idx[i]] = usd_day.get(day_idx[i], 0.0) + u
        res.update({
            "monthly": {k: round(v, 2) for k, v in sorted(by_month.items())},
            "exp_h1": sum(rs[:half]) / max(1, half),
            "exp_h2": sum(rs[half:]) / max(1, len(rs) - half),
            "usd_total": usd_total,
            "usd_worst_day": min(usd_day.values()) if usd_day else 0.0})
    return res


if __name__ == "__main__":
    sys.exit(main())
