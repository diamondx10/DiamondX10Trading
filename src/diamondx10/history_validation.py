"""Kiem dinh du lieu lich su — log file cho backfill (quy tac 72).

Sau moi lan backfill, lenh `backfill` (va lenh rieng
`validate-history`) ghi file log `logs/backfill-validation.md`:
do phu + chat luong du lieu theo tung symbol / khung nen, kem
danh gia san sang cho kiem dinh mo hinh (walk-forward, ai-train,
optimizer). Phu gui lai file nay thi Muse dieu chinh tham so
mo hinh theo so lieu that trong file (bien dong / loi nhuan
theo symbol, do phu, khoang trong).

Chi dung STDLIB (math, statistics, sqlite qua HistoryStore).
Khong tai toan bo OHLC vao RAM: thong ke tinh bang SQL
(bar_stats), gap tinh tu cot time, return tinh tu cot close.

Quy uoc:
- Cua so mac dinh 1 nam gan nhat (365 ngay) — xem ONE_YEAR_DAYS
  (doi tu 4 nam -> 2 nam -> 1 nam ngay 2026-11-30: M15 4 nam
  vuot tran 100.000 bar cua terminal doi voi crypto, va BNB
  thung 418 ngay; Phu chot 1 nam la du).
- Khoang trong (gap) tinh theo so slot khung nen thieu giua bar
  dau va bar cuoi; forex / co phieu nghi cuoi tuan nen missing
  ~29% / ~81% slot M15 la BINH THUONG — chi khoang trong DAI
  moi dang chu y (forex/co phieu > 96h = nghi dai hon nghi le
  cuoi tuan; crypto > 24h = mat du lieu that).
- Loi nhuan log tinh tren cac close lien tiep (ke ca qua cuoi
  tuan) — bien dong ngay theo do hoi cao hon thuc te doi voi
  forex/co phieu, ghi ro trong file.
"""
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_VALIDATION_LOG_PATH = REPO_ROOT / "logs" / "backfill-validation.md"

# Cua so du lieu mac dinh: 1 nam gan nhat — quy tac 72 (doi tu
# 4 nam -> 2 nam -> 1 nam ngay 2026-11-30, Phu: 1 nam la du).
ONE_YEAR_DAYS = 365

# Nguong MIN_BARS duoc hieu chuan cho cua so 1460 ngay; khi cua
# so kiem dinh ngan hon, nguong giam ti le theo (1 nam: M15
# 5.000, H1 1.250, D1 200) de verdict phan anh dung do day du
# cua chinh cua so do.
MIN_BARS_BASE_DAYS = 1460

TIMEFRAME_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60,
                     "D1": 1440}

# So bar toi thieu de coi la du kiem dinh mo hinh.
MIN_BARS = {"M15": 20000, "H1": 5000, "D1": 800}
DEFAULT_MIN_BARS = 1000

# Khoang trong dai nhat chap nhan duoc (gio): crypto chay 24/7
# nen gap > 24h la mat du lieu; forex/co phieu nghi cuoi tuan +
# le nen cho toi 96h (4 ngay).
MAX_GAP_HOURS_CRYPTO = 24.0
MAX_GAP_HOURS_DEFAULT = 96.0

# Ti le slot co bar trong 1 tuan giao dich (uoc luong de tinh do
# phu so voi cua so yeu cau): crypto 24/7 = 1.0, forex 5/7 ngay,
# co phieu My 6.5 gio x 5 ngay / tuan.
MARKET_FACTOR = {"crypto": 1.0, "forex": 5.0 / 7.0,
                 "xauusd": 5.0 / 7.0, "oil": 5.0 / 7.0,
                 "us_securities": (6.5 / 24.0) * (5.0 / 7.0)}
DEFAULT_MARKET_FACTOR = 5.0 / 7.0

_DESK_OF_SYMBOL = {
    "EURUSD": "forex", "XAUUSD": "xauusd",
    "BTCUSD": "crypto", "ETHUSD": "crypto", "BNBUSD": "crypto",
    "AMD": "us_securities", "INTC": "us_securities",
    "NVDA": "us_securities",
    "UKOIL": "oil", "USOIL": "oil",
}


def _iso(epoch):
    if epoch is None:
        return "-"
    return datetime.fromtimestamp(int(epoch),
                                  tz=timezone.utc).strftime(
                                      "%Y-%m-%dT%H:%M:%SZ")


def _desk_for(symbol):
    return _DESK_OF_SYMBOL.get(symbol, "")


def _min_bars_for_window(timeframe, days=None):
    """Nguong bar toi thieu theo cua so kiem dinh (ngay). Khong
    truyen days thi dung nguong goc (hieu chuan cho 1460 ngay)."""
    base = MIN_BARS.get(timeframe, DEFAULT_MIN_BARS)
    if not days:
        return base
    return max(1, math.ceil(base * int(days) / MIN_BARS_BASE_DAYS))


def _analyze_series(symbol, timeframe, store, days=None):
    """Kiem dinh 1 chuoi (symbol, timeframe). Tra dict day du
    so lieu + verdict READY / CHECK + ly do. days: cua so ngay
    da backfill (de scale nguong bar toi thieu theo cua so)."""
    step = TIMEFRAME_MINUTES[timeframe] * 60
    stats = store.bar_stats(symbol, timeframe)
    count = stats["count"]
    first, last = stats["first"], stats["last"]
    result = {
        "symbol": symbol,
        "timeframe": timeframe,
        "count": count,
        "duplicates": count - stats["distinct_times"],
        "bad_bars": stats["bad_count"],
        "first": _iso(first),
        "last": _iso(last),
        "span_days": None,
        "missing_slots": None,
        "missing_pct": None,
        "longest_gap_hours": None,
        "gaps_over_1h": 0,
        "mean_log_return": None,
        "stdev_log_return": None,
        "min_log_return": None,
        "max_log_return": None,
        "vol_daily_pct": None,
        "vol_annual_pct": None,
        "mean_range_pct": stats["mean_range_pct"],
        "max_range_pct": stats["max_range_pct"],
        "coverage_window_pct": None,
        "verdict": "CHECK",
        "reasons": [],
    }
    if count == 0:
        result["reasons"].append("no bars in the store")
        return result
    span_days = (last - first) / 86400.0
    result["span_days"] = round(span_days, 1)
    times = store.times(symbol, timeframe)
    slots = int((last - first) // step) + 1
    missing = max(slots - stats["distinct_times"], 0)
    result["missing_slots"] = missing
    result["missing_pct"] = round(
        missing / slots * 100.0, 1) if slots else 0.0
    longest_gap = 0.0
    gaps_over_1h = 0
    for i in range(len(times) - 1):
        gap_slots = (times[i + 1] - times[i]) // step - 1
        if gap_slots <= 0:
            continue
        gap_hours = gap_slots * step / 3600.0
        if gap_hours > longest_gap:
            longest_gap = gap_hours
        if gap_hours > 1.0:
            gaps_over_1h += 1
    result["longest_gap_hours"] = round(longest_gap, 1)
    result["gaps_over_1h"] = gaps_over_1h
    closes = store.closes(symbol, timeframe)
    rets = []
    for i in range(1, len(closes)):
        prev = closes[i - 1][1]
        cur = closes[i][1]
        if prev > 0 and cur > 0:
            rets.append(math.log(cur / prev))
    if len(rets) >= 2:
        result["mean_log_return"] = statistics.fmean(rets)
        result["stdev_log_return"] = statistics.stdev(rets)
        result["min_log_return"] = min(rets)
        result["max_log_return"] = max(rets)
        steps_per_day = 1440.0 / TIMEFRAME_MINUTES[timeframe]
        result["vol_daily_pct"] = (
            result["stdev_log_return"] * math.sqrt(steps_per_day)
            * 100.0)
        result["vol_annual_pct"] = (
            result["vol_daily_pct"] * math.sqrt(252.0))
    # --- Verdict ---
    reasons = []
    min_bars = _min_bars_for_window(timeframe, days)
    if count < min_bars:
        reasons.append(
            f"only {count} bars (< {min_bars} minimum)")
    if stats["bad_count"] > 0:
        reasons.append(f"{stats['bad_count']} bad bars "
                       "(close <= 0 or outside [low, high])")
    if result["duplicates"] > 0:
        reasons.append(f"{result['duplicates']} duplicate bars "
                       "(same timestamp)")
    desk = _desk_for(symbol)
    max_gap = (MAX_GAP_HOURS_CRYPTO if desk == "crypto"
               else MAX_GAP_HOURS_DEFAULT)
    if longest_gap > max_gap:
        reasons.append(
            f"longest gap {longest_gap:.1f}h "
            f"(> {max_gap:g}h allowed)")
    result["reasons"] = reasons
    result["verdict"] = "READY" if not reasons else "CHECK"
    return result


def build_history_validation_report(store, symbols, timeframes, *,
                                    days=None, now=None):
    """Xay bao cao kiem dinh (dict JSON-serializable) cho toan bo
    (symbol, timeframe) trong kho. days: cua so ngay da backfill
    (de tinh do phu so voi cua so yeu cau); None = khong tinh
    do phu cua so."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    series = {}
    n_ready = n_check = n_empty = 0
    for symbol in symbols or []:
        series[symbol] = {}
        for timeframe in timeframes or []:
            row = _analyze_series(symbol, timeframe, store, days=days)
            if days:
                step = TIMEFRAME_MINUTES[timeframe] * 60
                steps_per_day = 86400.0 / step
                factor = MARKET_FACTOR.get(
                    _desk_for(symbol), DEFAULT_MARKET_FACTOR)
                expected = int(days) * steps_per_day * factor
                row["coverage_window_pct"] = round(
                    row["count"] / expected * 100.0, 1) if expected else None
                if (row["coverage_window_pct"] is not None
                        and row["coverage_window_pct"] < 50.0):
                    row["reasons"].append(
                        "only "
                        f"{row['coverage_window_pct']}% of the "
                        f"{days}-day window (< 50%)")
                    row["verdict"] = "CHECK"
            series[symbol][timeframe] = row
            if row["count"] == 0:
                n_empty += 1
            elif row["verdict"] == "READY":
                n_ready += 1
            else:
                n_check += 1
    total = n_ready + n_check + n_empty
    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_days": days,
        "symbols": list(symbols or []),
        "timeframes": list(timeframes or []),
        "series": series,
        "summary": {"total": total, "ready": n_ready,
                    "check": n_check, "empty": n_empty},
        "overall_verdict": ("READY" if total > 0 and n_check == 0
                            and n_empty == 0 else "CHECK"),
    }


def format_history_validation_report(rep):
    """In bao cao kiem dinh thanh Markdown (tieng Anh — file nay
    Phu gui lai cho Muse de dieu chinh mo hinh)."""
    if rep.get("window_days"):
        _w = rep["window_days"]
        _label = (f" ({_w // 365}-year window)"
                  if _w % 365 == 0 else "")
        _generated = (f"Generated: {rep['generated_at']} (UTC) | "
                      f"Window: {_w} days{_label}")
    else:
        _generated = f"Generated: {rep['generated_at']} (UTC)"
    lines = ["# DiamondX10 — History Validation Log",
             "",
             _generated,
             "",
             f"Overall: **{rep['overall_verdict']}** — "
             f"{rep['summary']['ready']} READY / "
             f"{rep['summary']['check']} CHECK / "
             f"{rep['summary']['empty']} EMPTY "
             f"(of {rep['summary']['total']} series)",
             "",
             "## Coverage by symbol / timeframe",
             "",
             "| Symbol | TF | Bars | First bar | Last bar | Span | "
             "Missing slots | Longest gap | Verdict |",
             "|---|---|---:|---|---|---:|---:|---:|---|"]
    for symbol in rep["symbols"]:
        for tf in rep["timeframes"]:
            r = rep["series"][symbol][tf]
            span = (f"{r['span_days']}d" if r["span_days"] is not None
                    else "-")
            missing = (f"{r['missing_slots']} ({r['missing_pct']}%)"
                       if r["missing_slots"] is not None else "-")
            gap = (f"{r['longest_gap_hours']}h"
                   if r["longest_gap_hours"] is not None else "-")
            lines.append(
                f"| {symbol} | {tf} | {r['count']} | {r['first']} | "
                f"{r['last']} | {span} | {missing} | {gap} | "
                f"{r['verdict']} |")
    lines.append("")
    lines.append("## Data quality")
    lines.append("")
    lines.append("| Symbol | TF | Duplicates | Bad bars | "
                 "Mean intrabar range | Max intrabar range | "
                 "Coverage of window |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for symbol in rep["symbols"]:
        for tf in rep["timeframes"]:
            r = rep["series"][symbol][tf]
            mean_r = (f"{r['mean_range_pct']:.3f}%"
                      if r["mean_range_pct"] is not None else "-")
            max_r = (f"{r['max_range_pct']:.3f}%"
                     if r["max_range_pct"] is not None else "-")
            cov = (f"{r['coverage_window_pct']}%"
                   if r["coverage_window_pct"] is not None else "-")
            lines.append(
                f"| {symbol} | {tf} | {r['duplicates']} | "
                f"{r['bad_bars']} | {mean_r} | {max_r} | {cov} |")
    lines.append("")
    lines.append("## Return stats (for model tuning)")
    lines.append("")
    lines.append("Log returns on consecutive closes (weekend gaps "
                 "included — daily vol is slightly overstated for "
                 "forex / US stocks).")
    lines.append("")
    lines.append("| Symbol | TF | Mean log ret | Stdev log ret | "
                 "Min | Max | Daily vol | Annual vol |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for symbol in rep["symbols"]:
        for tf in rep["timeframes"]:
            r = rep["series"][symbol][tf]
            def _f(v, nd=6):
                return f"{v:.{nd}f}" if v is not None else "-"
            lines.append(
                f"| {symbol} | {tf} | {_f(r['mean_log_return'])} | "
                f"{_f(r['stdev_log_return'])} | "
                f"{_f(r['min_log_return'])} | {_f(r['max_log_return'])} | "
                f"{_f(r['vol_daily_pct'], 2) + '%' if r['vol_daily_pct'] is not None else '-'} | "
                f"{_f(r['vol_annual_pct'], 1) + '%' if r['vol_annual_pct'] is not None else '-'} |")
    lines.append("")
    lines.append("## Issues (CHECK series)")
    lines.append("")
    any_issue = False
    for symbol in rep["symbols"]:
        for tf in rep["timeframes"]:
            r = rep["series"][symbol][tf]
            if r["verdict"] == "CHECK":
                any_issue = True
                lines.append(
                    f"- **{symbol} {tf}**: " + "; ".join(r["reasons"]))
    if not any_issue:
        lines.append("None — all series READY.")
    lines.append("")
    lines.append("## Next steps (run on Windows, in D:\\DiamondX\\DiamondX10Trading)")
    lines.append("")
    _days = rep.get("window_days") or ONE_YEAR_DAYS
    lines.append("```powershell")
    lines.append(f"# Walk-forward validation on the full {_days}-day window")
    lines.append(f"python -m diamondx10 backtest --days {_days} --train-bars 60 --test-bars 20")
    lines.append(f"# Train the AI on the full {_days}-day window (manual, ~10+ min CPU)")
    lines.append(f"python -m diamondx10 ai-train --all --days {_days}")
    lines.append("# Portfolio optimizer (needs >= 100 M15 bars in common)")
    lines.append("python -m diamondx10 portfolio-optimize")
    lines.append("```")
    lines.append("")
    lines.append("Send this file back to Muse — it will adjust "
                 "per-symbol TA parameters, AI training windows and "
                 "risk sizing from the numbers above.")
    return "\n".join(lines) + "\n"


def write_history_validation_report(rep, path=None):
    """Ghi bao cao Markdown ra file (mac dinh
    logs/backfill-validation.md). Tra Path da ghi."""
    path = Path(path) if path is not None else DEFAULT_VALIDATION_LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_history_validation_report(rep),
                    encoding="utf-8")
    return path
