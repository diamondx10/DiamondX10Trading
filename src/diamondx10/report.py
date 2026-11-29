"""Bao cao hang ngay (Phase 5): doc decisions log + equity state.

Doc decisions/decisions-log.csv (nguon ghi chep chinh thuc) va
decisions/equity-state.json (duong cong von cua DrawdownGuard + vi the
dang mo, Phase 4) roi in:
  - von (equity) tung desk va toan quy,
  - drawdown hien tai so voi gioi han (quy 10%, canh bao desk 5%),
  - vi the dang mo,
  - so lenh moi hom nay theo tung symbol,
  - cac hanh dong bi chan (BLOCKED-*) kem ly do.
Khong dat lenh, khong sua log hay state — chi doc va in.
"""
import csv
from datetime import date
from pathlib import Path

from . import audit as audit_mod
from . import decisions
from .i18n import get_language, normalize_language, t
from .killswitch import status as kill_switch_status
from .models.macro import macro_edge
from .risk import (
    DrawdownGuard,
    fund_limits_from_config,
    today_pnl_from_log_rows,
)


def _macro_section(cfg):
    """Macro edge cho XAUUSD + EURUSD neu config co muc "macro" voi du
    4 gia tri snapshot (dxy, us10y, vix, spx) do Yuling cung cap.
    Khong co thi None — bao cao in binh thuong, khong them muc nay.
    Nguon khung: repo DiamondX10 (cu), macro_edge.py."""
    snap = (cfg or {}).get("macro") or {}
    keys = ("dxy", "us10y", "vix", "spx")
    if any(snap.get(k) is None for k in keys):
        return None
    try:
        values = {k: float(snap[k]) for k in keys}
    except (TypeError, ValueError):
        return None
    return {symbol: macro_edge(symbol, **values)
            for symbol in ("XAUUSD", "EURUSD")}


def _read_log_rows(log_path=None):
    path = Path(log_path) if log_path is not None else decisions.LOG
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _max_dd_pct(curve):
    """Drawdown lon nhat (%) cua 1 duong cong von."""
    peak = None
    worst = 0.0
    for v in curve or []:
        v = float(v)
        peak = v if peak is None else max(peak, v)
        if peak:
            worst = max(worst, (peak - v) / peak * 100)
    return worst


def _num(value, default=0.0):
    """float(value) an toan cho muc rui ro danh muc (None / chuoi loi
    thi ve default — bao cao ngay khong bao gio crash vi 1 con so)."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _portfolio_risk_section(cfg, positions):
    """Muc rui ro danh muc cho bao cao ngay (chi doc — khong chan lenh).

    Khong co vi the mo thi tra muc rong NGAY (khong goi engine, khong
    doc kho lich su) de bao cao luon re. Co vi the thi goi engine voi
    mc_paths nho (1000) de bao cao khong treo. Moi loi (thieu module,
    thieu lich su, loi engine) deu tra muc {"available": False} —
    format_report in dong thoai hoa, KHONG raise.
    """
    if not positions:
        lang = get_language(cfg)
        return {"available": True, "has_positions": False,
                "warnings": [t("term.report.pr_no_positions_warn", lang)],
                "notes": []}
    try:
        from .portfolio_risk import build_portfolio_risk_report
    except ImportError:
        return {"available": False,
                "reason": t("term.report.pr_no_module", get_language(cfg))}
    store = None
    try:
        from .data.history import HistoryStore
        hist = (cfg or {}).get("history") or {}
        store = HistoryStore(hist.get("db_path") or "data/history.db")
    except Exception:  # noqa: BLE001 — khong mo duoc kho thi de engine tu xu
        store = None
    try:
        rep = build_portfolio_risk_report(
            cfg, mc_paths=1000, store=store, positions=positions)
        rep["available"] = True
        return rep
    except Exception as exc:  # noqa: BLE001 — bao cao ngay khong crash vi muc nay
        msg = str(exc)
        low = msg.lower()
        reason = (t("term.report.pr_no_history_reason", get_language(cfg))
                  if "lich su" in low or "history" in low else msg)
        return {"available": False, "reason": reason}
    finally:
        if store is not None:
            close = getattr(store, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — dong kho loi thi thoi
                    pass


def _format_portfolio_risk_lines(pr, lang="vi"):
    """Cac dong muc rui ro danh muc cho format_report (khong bao gio
    raise — moi gia tri deu doc phong thu qua _num / .get).

    Chi nhan (label) dich theo `lang`; noi dung canh bao (warnings)
    do engine portfolio_risk tra ve thi giu nguyen — engine nam
    ngoai pham vi dich terminal.
    """
    lang = normalize_language(lang)
    lines = [t("term.report.pr_heading", lang)]
    if not (pr or {}).get("available", True):
        lines.append(t(
            "term.report.pr_no_history", lang,
            reason=(pr or {}).get("reason")
            or t("term.report.pr_no_history_reason", lang)))
        return lines
    if not (pr or {}).get("has_positions"):
        lines.append(t("term.report.pr_no_positions", lang))
        return lines
    var = pr.get("var") or {}
    lines.append(
        t("term.report.pr_var", lang,
          param=_num(var.get("parametric_95")),
          hist=_num(var.get("historical_95")),
          mc=_num(var.get("mc_95")),
          limit=_num(var.get("limit_usd")))
        + (t("term.report.pr_var_breached", lang)
           if var.get("breached") else ""))
    mc = pr.get("mc") or {}
    lines.append(
        t("term.report.pr_mc", lang,
          paths=mc.get("paths") or "?",
          days=mc.get("horizon_days") or "?",
          mean=_num(mc.get("mean_pnl")),
          p5=_num(mc.get("p5")),
          prob=_num(mc.get("prob_breach_drawdown_pct"))))
    comp = pr.get("component_var") or []
    if comp:
        top = max(comp, key=lambda c: _num(c.get("var_usd")))
        lines.append(
            t("term.report.pr_comp_var", lang, symbol=top.get("symbol"),
              value=_num(top.get("var_usd")),
              share=_num(top.get("share_pct"))))
    stress = pr.get("stress") or []
    if stress:
        worst = min(stress, key=lambda s: _num(s.get("pnl_usd")))
        lines.append(
            t("term.report.pr_worst_stress", lang, name=worst.get("name"),
              pnl=_num(worst.get("pnl_usd")),
              pct=_num(worst.get("pnl_pct")))
            + (t("term.report.pr_stress_breach", lang)
               if worst.get("breaches_drawdown") else ""))
    for w in list(pr.get("warnings") or [])[:5]:
        lines.append(t("term.report.pr_warning", lang, warning=w))
    return lines


def _fund_limits_section(cfg, positions, rows, day):
    """Muc gioi han quy (Phase F) cho bao cao: gia tri cau hinh + trang
    thai hien tai. Lo hom nay cong tu dong CLOSE trong log ngay `day`."""
    limits = fund_limits_from_config(cfg)
    total_cap = float((cfg.get("fund") or {}).get("total_capital_usd") or 0)
    today_pnl = today_pnl_from_log_rows(rows, day)
    loss_limit = total_cap * limits["fund_daily_loss_pct"] / 100.0
    open_by_desk = {}
    for p in positions or []:
        desk = p.get("desk") or ""
        open_by_desk[desk] = open_by_desk.get(desk, 0) + 1
    return {
        "config": limits,
        "today_pnl": today_pnl,
        "daily_loss_limit_usd": loss_limit,
        "daily_loss_blocked": today_pnl < 0 and -today_pnl >= loss_limit,
        "open_positions": len(positions or []),
        "open_by_desk": open_by_desk,
        "fund_blocked": len(positions or [])
        >= limits["max_open_positions_fund"],
        "desk_blocked": {d: n >= limits["max_open_positions_desk"]
                         for d, n in open_by_desk.items()},
    }


def build_report(cfg, log_path=None, state_path=None, today=None,
                 kill_switch_path=None, audit_path=None):
    """Gom du lieu bao cao thanh dict (de test va de in).

    today: "YYYY-MM-DD", mac dinh hom nay. Neu chua co equity-state.json
    (chua chay lenh nao) thi von lay theo config ban dau va ghi ro
    has_state=False — bao cao van in duoc, khong crash.
    Phase F them: trang thai kill switch, gioi han quy (gia tri cau
    hinh + trang thai hien tai: lo hom nay, so vi the mo) va 5 dong
    audit gan nhat. kill_switch_path/audit_path chi dung cho test
    (mac dinh doc file that trong decisions/).
    """
    day = today or date.today().isoformat()
    rows = _read_log_rows(log_path)
    state = decisions.load_equity_state(state_path)
    desks_cfg = (cfg.get("fund") or {}).get("desks") or {}
    total_cap = float((cfg.get("fund") or {}).get("total_capital_usd") or 0)
    risk_cfg = cfg.get("risk") or {}
    max_dd = float(risk_cfg.get("max_drawdown_pct", 10.0))
    warn = float(risk_cfg.get("desk_warning_pct", 5.0))
    if state and state.get("guard"):
        guard = DrawdownGuard.from_state(state["guard"])
        positions = state.get("positions") or []
        has_state = True
    else:
        guard = DrawdownGuard(
            total_cap,
            {d: float(i.get("capital_usd", 0)) for d, i in desks_cfg.items()},
            max_dd, warn)
        positions = []
        has_state = False
    fund_equity = guard.fund_curve[-1]
    fund_dd = _max_dd_pct(guard.fund_curve)
    per_desk = {}
    for desk, cap in guard.desk_capitals.items():
        curve = guard.desk_curves.get(desk) or [cap]
        dd = _max_dd_pct(curve)
        per_desk[desk] = {
            "capital": cap,
            "equity": curve[-1],
            "pnl": curve[-1] - cap,
            "max_dd_pct": dd,
            "warning_pct": warn,
            "blocked": dd > warn,
        }
    trades_today = {}
    blocked = []
    recommended = []
    n_trades = n_closes = 0
    for row in rows:
        action = row.get("action") or ""
        if action.startswith("BLOCKED-"):
            blocked.append(row)
        if action == "RECOMMENDED":
            # Khuyen nghi cho xac nhan: KHONG phai lenh da dat — khong
            # dem vao trades_today / totals["trades"], khong tinh P&L
            # hay vi the mo; chi liet ke de biet dang cho xac nhan.
            recommended.append(row)
        elif action in ("BUY", "SELL"):
            n_trades += 1
            if row.get("date") == day:
                sym = row.get("symbol") or ""
                trades_today[sym] = trades_today.get(sym, 0) + 1
        elif action == "CLOSE":
            n_closes += 1
    return {
        "date": day,
        "language": get_language(cfg),
        "has_state": has_state,
        "macro": _macro_section(cfg),
        "kill_switch": kill_switch_status(kill_switch_path),
        "fund_limits": _fund_limits_section(cfg, positions, rows, day),
        "audit_recent": audit_mod.read_events(limit=5, path=audit_path),
        "fund": {
            "capital": total_cap,
            "equity": fund_equity,
            "pnl": fund_equity - total_cap,
            "max_dd_pct": fund_dd,
            "limit_pct": max_dd,
            "blocked": fund_dd > max_dd,
        },
        "desks": per_desk,
        "open_positions": positions,
        "portfolio_risk": _portfolio_risk_section(cfg, positions),
        "trades_today": trades_today,
        "blocked": blocked[-10:],
        "recommended": recommended[-10:],
        "recommended_total": len(recommended),
        "totals": {"trades": n_trades, "closes": n_closes,
                   "blocked": len(blocked)},
    }


def format_report(rep, lang=None):
    """In bao cao thanh text theo ngon ngu cua bao cao.

    Ngon ngu: `lang` truyen vao thang, neu khong thi khoa "language"
    trong rep (build_report ghi tu cfg), mac dinh "vi". Chi nhan
    dich; ten symbol/desk, ma trang thai (BLOCKED-*, CLOSE, ...),
    so lieu va ngay thang giu nguyen.
    """
    lang = (normalize_language(lang) if lang is not None
            else normalize_language((rep or {}).get("language")))
    lines = [t("term.report.title", lang, date=rep["date"])]
    if not rep["has_state"]:
        lines.append(t("term.report.no_state", lang))
    f = rep["fund"]
    lines.append(
        t("term.report.fund", lang, capital=f["capital"],
          equity=f["equity"], pnl=f["pnl"], max_dd=f["max_dd_pct"],
          limit=f["limit_pct"])
        + (t("term.report.blocked_suffix", lang) if f["blocked"] else ""))
    for desk, d in rep["desks"].items():
        lines.append(
            t("term.report.desk", lang, desk=desk, equity=d["equity"],
              pnl=d["pnl"], max_dd=d["max_dd_pct"],
              warning=d["warning_pct"])
            + (t("term.report.blocked_suffix", lang)
               if d["blocked"] else ""))
    lines.append(t("term.report.open_positions", lang,
                   count=len(rep["open_positions"])))
    for p in rep["open_positions"]:
        lines.append(
            t("term.report.position", lang, direction=p["direction"],
              symbol=p["symbol"], desk=p["desk"],
              entry=float(p["entry"]), sl=float(p["sl"]),
              tp=float(p["tp"]), volume=float(p["volume"]),
              date=p.get("opened_date", "")))
    try:
        lines.extend(_format_portfolio_risk_lines(
            rep.get("portfolio_risk"), lang))
    except Exception:  # noqa: BLE001 — muc rui ro khong bao gio hong bao cao
        lines.append(t("term.report.pr_unavailable", lang))
    items = ", ".join(f"{s}: {n}" for s, n in
                      sorted(rep["trades_today"].items()))
    lines.append(t("term.report.trades_today", lang, date=rep["date"],
                   items=items or t("term.report.trades_today_none",
                                    lang)))
    lines.append(t("term.report.totals", lang,
                   trades=rep["totals"]["trades"],
                   closes=rep["totals"]["closes"],
                   blocked=rep["totals"]["blocked"]))
    if rep.get("recommended"):
        lines.append(
            t("term.report.recommended_header", lang,
              count=rep.get("recommended_total", 0)))
        for row in rep["recommended"]:
            lines.append(f"  - {row.get('date')} {row.get('desk')} "
                         f"{row.get('symbol')}: {row.get('reason')}")
    # --- Phase F: kill switch, gioi han quy, audit ---
    ks = rep.get("kill_switch") or {}
    if ks.get("engaged"):
        no_reason = ("(không ghi lý do)" if lang == "vi"
                     else "(no reason given)")
        unknown_by = "(không rõ)" if lang == "vi" else "(unknown)"
        lines.append(
            t("term.report.kill_switch_on", lang,
              reason=ks.get("reason") or no_reason,
              by=ks.get("by") or unknown_by,
              at=ks.get("engaged_at") or "?"))
    else:
        lines.append(t("term.report.kill_switch_off", lang))
    fl = rep.get("fund_limits") or {}
    lim = fl.get("config") or {}
    lines.append(t("term.report.fund_limits_header", lang))
    lines.append(
        t("term.report.daily_loss", lang,
          pnl=fl.get("today_pnl", 0.0),
          limit=fl.get("daily_loss_limit_usd", 0.0),
          pct=lim.get("fund_daily_loss_pct", 0))
        + (t("term.report.blocked_suffix", lang)
           if fl.get("daily_loss_blocked") else ""))
    lines.append(
        t("term.report.open_positions_limit", lang,
          count=fl.get("open_positions", 0),
          limit=lim.get("max_open_positions_fund", 0))
        + (t("term.report.blocked_suffix", lang)
           if fl.get("fund_blocked") else ""))
    for desk, n in sorted((fl.get("open_by_desk") or {}).items()):
        lines.append(
            t("term.report.desk_positions", lang, desk=desk, count=n,
              limit=lim.get("max_open_positions_desk", 0))
            + (t("term.report.blocked_suffix", lang)
               if (fl.get("desk_blocked") or {}).get(desk) else ""))
    audit_events = rep.get("audit_recent") or []
    lines.append(t("term.report.audit_header", lang))
    if audit_events:
        for ev in audit_events:
            lines.append(f"  - {ev.get('ts')} {ev.get('actor')} "
                         f"{ev.get('event')}: {ev.get('details')}")
    else:
        lines.append(t("term.report.audit_none", lang))
    if rep["blocked"]:
        lines.append(t("term.report.blocked_header", lang))
        for row in rep["blocked"]:
            lines.append(f"  - {row.get('date')} {row.get('desk')} "
                         f"{row.get('symbol')} {row.get('action')}: "
                         f"{row.get('reason')}")
    macro = rep.get("macro")
    if macro:
        lines.append(t("term.report.macro_header", lang))
        for symbol, edge in macro.items():
            lines.append(
                f"  - {symbol}: score {edge['score']:+.3f} "
                f"(DXY {edge['edges']['dxy']:+.3f}, US10Y "
                f"{edge['edges']['us10y']:+.3f}, VIX "
                f"{edge['edges']['vix']:+.3f}, SPX "
                f"{edge['edges']['spx']:+.3f}) — {edge['summary']}")
    return "\n".join(lines)
