"""Tat toan cuong buc truoc quang nghi thi truong DAI (muc 104 — v73).

Van de (audit FTMO 2026-12-08, ftmo-intraday-audit.md +
ftmo-intraday-audit-addendum-c.md): luat FTMO Account (funded) loai
Standard CAM giu vi the qua moi quang nghi thi truong DAI HON 2 GIO
(cuoi tuan, nghi le dai) — vi pham co the bi cham dut tai khoan.
Giai doan Evaluation (Challenge + Verification) duoc ngoai le, nhung
Phu lenh 2026-12-08 21:52 +08 chuyen doi phuong an C len live NGAY
("Chuyen doi len live luon") thay vi cho toi funded. Phuong an C da
do day du tren Dukascopy 2024-2026 (cung replica walker cua dot san
FTMO1): 180 lenh, +74,27R so voi +69,39R ban goc, mo phong challenge
97,1% (monthly) / 96,1% (weekly), 0 breach — in-sample, chua kiem
chung ngoai mau (xem addendum C).

Co che (module nay):
- CHI DONG, khong bao gio mo lenh: tin hieu vao lenh, rule 39, AI
  block, review danh muc va sizing GIU NGUYEN (muc 98/99/100 khong
  doi). Day la co che TUAN THU tu dong — KHONG qua nut bam Telegram
  (khac han dong som muc 99: dong o day la bat buoc theo luat, khong
  phai khuyen nghi cho duyet).
- Moi chu ky live, voi moi symbol duoc BAT trong config
  `long_break_flat:`: neu thoi gian ET hien tai nam trong CUA SO
  DONG (close_lead_minutes phut ngay truoc khi 1 quang nghi > 2 gio
  bat dau) thi dong TOAN BO vi the mo cua symbol do o gia thi
  truong, toan bo volume, qua execution.close_position (cung cong
  tai khoan demo/allow_non_demo nhu moi lenh dong khac).
- Cac quang nghi kich hoat:
  * DONG CUA THU SAU 17:00 ET (nghi cuoi tuan ~49 gio toi Chu nhat
    18:00 ET) — quy tac theo THU, khong can danh sach ngay.
  * NGAY DONG CUA SOM trong `early_close_et` (le My dong som —
    vd 14:30 ET cac le lon, 13:45 ET dem Giangsinh): nghi 3,5-4,5
    gio toi 18:00 ET cung ngay (hoac dai hon neu hom sau nghi ca
    ngay / la cuoi tuan).
  * TOI TRUOC ngay nghi CA NGAY trong `holiday_dates_et`: dong o
    17:00 ET cua ngay giao dich lien truoc (vd chieu Thu truoc
    Good Friday).
- Quang nghi NGAY 17:00-18:00 ET (1 gio) KHONG BAO GIO kich hoat:
  no khong nam trong bat ky ung vien nao o tren, va moi ung vien
  deu phai qua kiem tra do dai quang nghi > break_threshold_hours
  (mac dinh 2) tinh tu lich mo cua lai 18:00 ET.
- Moi lan dong thanh cong ghi 1 dong decisions log "CLOSE" voi ly
  do LONG-BREAK-FLAT (execution.close_position ghi, qua reason_
  label); dong THAT BAI ghi dong "LONG-BREAK-FLAT-FAILED" LOUD va
  co che THU LAI o cac chu ky sau con trong cua so (vi the con mo
  thi chu ky sau van thay no trong cua so). Sau 1 chu ky co dong /
  co that bai, gui 1 tin Telegram THONG TIN (cung duong gui nhu tin
  WATCH cua muc 99 — stream 3, khong nut, khong tao stream moi).
- Fail-safe: loi o co che nay KHONG bao gio lam hong chu ky live —
  run_long_break_flat nuot moi loi dong tung vi the; live con boc
  try/except o diem goi. Symbol khong cau hinh / tat -> no-op lang
  le. Thieu block config -> TAT (co che dong cuong buc chi chay khi
  config noi ro).

Khac biet voi phep do backtest (addendum C): walker dong o GIA DONG
CUA cua bar M15 cuoi truoc quang nghi; live dong o gia thi truong
trong cua so lead (vd cua so Thu Sau 16:45-17:00 ET) — xap xi duoc
chap nhan trong muc 104, chenh lech la gia trong toi da 15 phut
cuoi phien.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from . import execution
from .decisions import log_decision
from .portfolio_review import read_open_positions

ET = ZoneInfo("America/New_York")
DAILY_CLOSE = time(17, 0)   # gio dong cua ngay cua vang (ET)
DAILY_REOPEN = time(18, 0)  # gio mo lai sau quang nghi ngay (ET)

KIND_WEEKEND = "weekend"
KIND_EARLY_CLOSE = "holiday_early_close"
KIND_CLOSURE_EVE = "holiday_closure_eve"

_KIND_LABEL = {
    KIND_WEEKEND: "weekend break (Fri 17:00 ET -> Sun 18:00 ET)",
    KIND_EARLY_CLOSE: "US-holiday early close",
    KIND_CLOSURE_EVE: "eve of a full-day US-holiday closure",
}


# ---------------------------------------------------------------- config
def _parse_hhmm(value):
    """'HH:MM' -> datetime.time; hong -> None."""
    if isinstance(value, time):
        return value
    if not isinstance(value, str):
        return None
    try:
        hh, mm = value.strip().split(":")
        return time(int(hh), int(mm))
    except (ValueError, TypeError):
        return None


def _parse_date(value):
    """'YYYY-MM-DD' (hoac date) -> datetime.date; hong -> None."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def long_break_cfg(cfg, symbol=None):
    """Giai config `long_break_flat:` (muc 104) cho 1 symbol.

    Cau truc: block goc (enabled tong, break_threshold_hours,
    close_lead_minutes, holiday_dates_et, early_close_et) +
    `per_symbol: {SYMBOL: {enabled: true, ...ghi de...}}`. Khoa o
    per_symbol thang khoa o block goc. Symbol chi BAT khi ca cong
    tong va cong rieng cua symbol deu bat — symbol khong liet ke
    trong per_symbol thi TAT (opt-in tung symbol). Thieu block /
    gia tri hong -> mac dinh an toan: tat, nguong 2 gio, lead 15
    phut, khong ngay le. Khong bao gio raise.
    """
    raw = (cfg or {}).get("long_break_flat")
    if not isinstance(raw, dict):
        raw = {}
    per = raw.get("per_symbol")
    if not isinstance(per, dict):
        per = {}
    sym_raw = per.get(symbol) if symbol else None
    if not isinstance(sym_raw, dict):
        sym_raw = {}

    def _pick(key, default):
        if key in sym_raw:
            return sym_raw[key]
        return raw.get(key, default)

    def _bool(key, default):
        value = _pick(key, default)
        return value if isinstance(value, bool) else bool(value)

    def _float(key, default):
        try:
            return float(_pick(key, default))
        except (TypeError, ValueError):
            return default

    master = raw.get("enabled", False)
    master = master if isinstance(master, bool) else bool(master)
    sym_enabled = sym_raw.get("enabled", False)
    sym_enabled = (sym_enabled if isinstance(sym_enabled, bool)
                   else bool(sym_enabled))
    closures = set()
    for item in _pick("holiday_dates_et", []) or []:
        parsed = _parse_date(item)
        if parsed is not None:
            closures.add(parsed)
    early = {}
    early_raw = _pick("early_close_et", {})
    if isinstance(early_raw, dict):
        for key, value in early_raw.items():
            day = _parse_date(key)
            hhmm = _parse_hhmm(value)
            if day is not None and hhmm is not None:
                early[day] = hhmm
    return {
        "enabled": bool(master and sym_enabled),
        "break_threshold_hours": _float("break_threshold_hours", 2.0),
        "close_lead_minutes": _float("close_lead_minutes", 15.0),
        "holiday_dates_et": closures,
        "early_close_et": early,
    }


# ---------------------------------------------------------------- cua so
def _as_et(now):
    """datetime bat ky -> datetime ET (naive coi nhu UTC)."""
    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(ET)


def _next_reopen(start_et, closures):
    """Mo cua 18:00 ET dau tien SAU `start_et` theo lich suy ra.

    Mo cua 18:00 ET cua ngay X la mo dau phien cua NGAY GIAO DICH
    X+1 — no ton tai khi X+1 la ngay giao dich (khong phai Thu Bay /
    Chu nhat, khong phai ngay nghi ca ngay). Vi du: dong cua Thu
    31/12 17:00 ET khong co mo lai 18:00 cung ngay (phien do thuoc
    ngay 1/1, nghi ca ngay) — quet tiep toi mo cua Chu nhat dau
    tien hop le. Ngay dong cua som binh thuong van mo lai 18:00
    cung ngay (phien hom sau la ngay giao dich) — khop phep phat
    hien quang nghi cua addendum C.
    """
    day = start_et.date()
    for offset in range(0, 8):
        cand_day = day + timedelta(days=offset)
        trading_day = cand_day + timedelta(days=1)
        if trading_day.weekday() in (5, 6):  # Thu Bay / Chu nhat
            continue
        if trading_day in closures:
            continue
        cand = datetime.combine(cand_day, DAILY_REOPEN, tzinfo=ET)
        if cand > start_et:
            return cand
    return None


def _candidate_breaks(day, pcfg):
    """Cac ung vien quang nghi BAT DAU vao ngay ET `day`:
    [(start_et, kind), ...] — chua loc do dai / cua so."""
    out = []
    early = pcfg["early_close_et"].get(day)
    if early is not None:
        out.append((datetime.combine(day, early, tzinfo=ET),
                    KIND_EARLY_CLOSE))
    if day.weekday() == 4:  # Thu Sau: dong cua cuoi tuan 17:00 ET
        out.append((datetime.combine(day, DAILY_CLOSE, tzinfo=ET),
                    KIND_WEEKEND))
    if (day + timedelta(days=1)) in pcfg["holiday_dates_et"]:
        # Toi truoc ngay nghi ca ngay: quang nghi bat dau o dong
        # cua 17:00 ET hom nay (tru khi hom nay da dong som — ung
        # vien early o tren nam som hon va duoc xet truoc theo cua
        # so cua chinh no).
        out.append((datetime.combine(day, DAILY_CLOSE, tzinfo=ET),
                    KIND_CLOSURE_EVE))
    return out


def flat_break_at(now, pcfg):
    """Quang nghi dai dang o trong CUA SO DONG tai `now`, hoac None.

    now: datetime (moi mui gio; naive coi nhu UTC). Tra dict
    {kind, label, start_et, end_et, break_hours} khi thoi gian ET
    cua now nam trong [start - close_lead_minutes, start) cua 1
    ung vien co do dai > break_threshold_hours; ngoai ra None.
    Quang nghi ngay 1 gio khong bao gio la ung vien nen khong kich
    hoat du nguong cau hinh co bi ha xuong.
    """
    now_et = _as_et(now)
    lead = timedelta(minutes=float(pcfg["close_lead_minutes"]))
    threshold = float(pcfg["break_threshold_hours"])
    for start_et, kind in _candidate_breaks(now_et.date(), pcfg):
        if not (start_et - lead <= now_et < start_et):
            continue
        end_et = _next_reopen(start_et, pcfg["holiday_dates_et"])
        if end_et is None:
            continue
        hours = (end_et - start_et).total_seconds() / 3600.0
        if hours <= threshold:
            continue
        return {"kind": kind, "label": _KIND_LABEL[kind],
                "start_et": start_et, "end_et": end_et,
                "break_hours": hours}
    return None


# ---------------------------------------------------------------- Telegram
def format_long_break_flat_notice(symbol, brk, outcomes):
    """Tin Telegram THONG TIN tat toan truoc quang nghi dai (muc
    104) — cung duong gui / cung stream voi tin WATCH muc 99 (stream
    3, chi thong tin, KHONG nut bam, khong tao stream moi). Tieng
    Anh nhu moi tin Telegram rieng (quy tac 68)."""
    lines = [
        f"💎 DiamondX10 — LONG-BREAK FLAT — {symbol}",
        "Info only — no action needed. Open positions were closed "
        "automatically before a long market break (rule 104).",
        f"Break: {brk['label']} — market closes "
        f"{brk['start_et']:%a %Y-%m-%d %H:%M} ET, reopens "
        f"{brk['end_et']:%a %Y-%m-%d %H:%M} ET "
        f"({brk['break_hours']:.1f}h).",
    ]
    for item in outcomes:
        pos = item["position"]
        if item["status"] == "CLOSED":
            lines.append(
                f"Closed: #{pos['ticket']} {pos['side']} "
                f"{pos['volume']:g} lot @ {item.get('price')} — "
                f"realized P/L {item.get('pnl', 0.0):+.2f} USD")
        elif item["status"] == "SKIPPED-FOREIGN":
            lines.append(
                f"Skipped (not a DX10 position): #{pos['ticket']} "
                f"{pos['side']} {pos['volume']:g} lot — left open, "
                "DX10 never closes foreign positions")
        else:
            lines.append(
                f"FAILED to close: #{pos['ticket']} {pos['side']} "
                f"{pos['volume']:g} lot — {item.get('error')} "
                f"(will retry on the next cycles while the flat "
                f"window lasts)")
    return "\n".join(lines)


def _send(send, text):
    """Gui qua ham send tiem vao; loi -> False (khong bao gio raise)."""
    try:
        return bool(send(text))
    except Exception:  # noqa: BLE001 — gui loi khong hong chu ky
        return False


# ---------------------------------------------------------------- chay
def run_long_break_flat(cfg, desk, symbol, *, mt5=None, feed=None,
                        manager="", now=None, send=None,
                        account_info=None, server=None, log_fn=None):
    """Dong cuong buc moi vi the mo cua `symbol` neu dang trong cua
    so tat toan truoc quang nghi dai (muc 104).

    Tra list ket qua tung vi the [{ticket, position, status
    ("CLOSED"|"FAILED"), price, pnl | error}]. Ngoai cua so / tat /
    khong co vi the -> []. Loi dong tung vi the bi nuot + ghi log
    LOUD (dong LONG-BREAK-FLAT-FAILED) de chu ky sau trong cua so
    thu lai — ham nay KHONG bao gio raise vi dong vi the (live con
    boc try/except o diem goi).
    """
    pcfg = long_break_cfg(cfg, symbol)
    if not pcfg["enabled"]:
        return []
    brk = flat_break_at(now, pcfg)
    if brk is None:
        return []
    broker_symbol = symbol
    broker_fn = getattr(feed, "broker_symbol", None) if feed else None
    if callable(broker_fn):
        try:
            resolved = broker_fn(symbol)
        except Exception:  # noqa: BLE001 — roi xuong ten chuan
            resolved = None
        if resolved:
            broker_symbol = resolved
    positions = read_open_positions(mt5, symbol, broker_symbol)
    if not positions:
        return []
    log = log_fn or log_decision
    reason_label = (
        f"LONG-BREAK-FLAT (rule 104): flat before {brk['label']} — "
        f"market closes {brk['start_et']:%Y-%m-%d %H:%M} ET, "
        f"reopens {brk['end_et']:%Y-%m-%d %H:%M} ET")
    outcomes = []
    for pos in positions:
        item = {"ticket": pos["ticket"], "position": pos}
        # Phase C: foreign positions (not opened by DX10) are
        # watch-only — rule 104 never closes them.
        from .portfolio_review import is_foreign_position

        if is_foreign_position(pos):
            item.update({"status": "SKIPPED-FOREIGN"})
            try:
                log(symbol, "LONG-BREAK-FLAT-SKIP-FOREIGN",
                    f"LONG-BREAK-FLAT (rule 104): foreign ticket "
                    f"#{pos['ticket']} {pos['side']} "
                    f"{pos['volume']:g} lot (magic "
                    f"{pos.get('magic')}) skipped — DX10 never "
                    "closes positions it did not open.",
                    desk=desk, manager=manager)
            except Exception:  # noqa: BLE001 — log loi khong hong
                pass
            outcomes.append(item)
            continue
        try:
            result = execution.close_position(
                mt5, symbol=symbol, position=pos, desk=desk,
                manager=manager, cfg=cfg, account_info=account_info,
                server=server, broker_symbol=broker_symbol,
                reason_label=reason_label,
                order_comment="DiamondX10 CLOSE (rule 104)")
            if result.get("observe"):
                # Observe mode (Phase B): close_position da chan
                # deal dong + ghi OBSERVE-WOULD-CLOSE — ghi them
                # dong danh gia rule 104 de audit thay cua so da
                # kich hoat ma khong dong that.
                item.update({"status": "OBSERVE-CLOSED",
                             "price": result.get("price"),
                             "pnl": result.get("pnl")})
                try:
                    log(symbol, "LONG-BREAK-FLAT-OBSERVE",
                        f"LONG-BREAK-FLAT (rule 104) evaluated in "
                        f"observe mode: WOULD CLOSE ticket "
                        f"#{pos['ticket']} {pos['side']} "
                        f"{pos['volume']:g} lot before {brk['label']} "
                        f"(market closes "
                        f"{brk['start_et']:%Y-%m-%d %H:%M} ET) "
                        "[observe: close not sent]",
                        desk=desk, manager=manager)
                except Exception:  # noqa: BLE001 — log loi khong hong
                    pass
            else:
                item.update({"status": "CLOSED",
                             "price": result.get("price"),
                             "pnl": result.get("pnl")})
        except Exception as exc:  # noqa: BLE001 — nuot loi, thu lai chu ky sau
            item.update({"status": "FAILED", "error": str(exc)})
            try:
                log(symbol, "LONG-BREAK-FLAT-FAILED",
                    f"LONG-BREAK-FLAT (rule 104): FAILED to close "
                    f"ticket #{pos['ticket']} {pos['side']} "
                    f"{pos['volume']:g} lot before {brk['label']} "
                    f"(market closes {brk['start_et']:%Y-%m-%d %H:%M} "
                    f"ET): {exc} — will retry while the flat window "
                    f"lasts",
                    desk=desk, manager=manager)
            except Exception:  # noqa: BLE001 — log loi khong hong chu ky
                pass
        outcomes.append(item)
    if send is not None and outcomes:
        _send(send, format_long_break_flat_notice(symbol, brk, outcomes))
    return outcomes
