"""Quan ly vi the dang mo (Phase 4): doi chieu vi the theo nen gia moi.

Moi vi the mo luu trong decisions/equity-state.json co dang:
  {desk, symbol, direction ("BUY"/"SELL"), entry, sl, tp, volume (lot),
   contract_size, atr, opened_date (UTC), ticket?, opened_epoch?,
   entry_bar_time?}

Doi chieu (reconcile): truoc khi xu ly tin hieu moi, dua tung vi the
qua cac nen SAU nen vao lenh (entry_bar_time) theo thu tu thoi gian,
dung thu tu thoat cua backtest (Phase D parity — backtest.py
run_backtest_segment):
  1. Trailing SL theo strategy.trailing_stop() voi ATR hien tai
     (tinh tu nen den nen dang xet, nhu backtest).
  2. SL hit (BUY: low <= sl; SELL: high >= sl) -> dong o gia SL.
  3. TP hit (BUY: high >= tp; SELL: low <= tp) -> dong o gia TP.
  4. reversal_exit() tren lich su den nen dang xet -> dong o gia
     dong cua nen do.
  5. Time exit: so nen da giu >= max_hold_bars -> dong o gia dong
     cua (backtest "time_exit"; Phase D them vao live — truoc day
     live khong tu thoat theo thoi gian).
Vi the nao dong thi tinh P&L, ghi vao DrawdownGuard, log CLOSE.
Vi the con mo giu SL trailing moi trong state.

Dong tren broker (Phase D): SL/TP tren MT5 tu dong o server, nhung
trailing/dao chieu/time-exit la quyet dinh cua engine — neu nguoi
goi truyen broker_close_fn, cac lenh dong do phai dong that tren
MT5 truoc khi ghi so; dong broker that bai thi GIU vi the mo de
chu ky sau thu lai (khong ghi so dong ao). SL/TP cung qua
broker_close_fn de xac nhan vi the da bien mat khoi MT5 (fn tra
ok khi vi the khong con mo). Khong co broker_close_fn (mo phong /
test cu) thi giu hanh vi ghi so nhu cu.

P&L: pnl = huong x (exit - entry) x units, units = volume x contract_size,
tru phi (fee_pct % tren notional luc vao lenh, tinh 1 chieu). Phi lay tu
config backtest.fee_pct (mac dinh 0,02% — cung gia dinh phi nhu backtest
o Phase 3); __main__ truyen fee_pct nay vao reconcile_positions.
"""
import calendar
from datetime import datetime, timezone

from .decisions import log_decision
from .models.quant import atr as _atr

CLOSE_CAUSES = ("TP", "SL", "trailing", "dao chieu", "time_exit")

# Causes decided by the engine (broker SL/TP cannot produce them):
# the position is still open on MT5 until the engine closes it.
_BROKER_CLOSE_CAUSES = ("trailing", "dao chieu", "time_exit")


def position_pnl(position, exit_price, fee_pct=0.0):
    """P&L USD khi dong vi the o exit_price (tru phi neu fee_pct > 0)."""
    direction = 1 if position["direction"] == "BUY" else -1
    units = float(position["volume"]) * float(position["contract_size"])
    pnl = direction * (float(exit_price) - float(position["entry"])) * units
    if fee_pct:
        pnl -= float(fee_pct) / 100.0 * float(position["entry"]) * units
    return pnl


def _close_position(guard, positions, position, exit_price, cause,
                    fee_pct=0.0, manager="", log_fn=None):
    """Dong 1 vi the: tinh P&L, ghi guard, log CLOSE, xoa khoi danh sach."""
    pnl = position_pnl(position, exit_price, fee_pct)
    guard.record_pnl(position["desk"], pnl)
    positions.remove(position)
    (log_fn or log_decision)(
        position["symbol"], "CLOSE",
        f"Dong {position['direction']} {position['symbol']} @ {exit_price:g} "
        f"P&L {pnl:.2f} USD ({cause})",
        desk=position["desk"], manager=manager)
    return {"position": position, "exit": float(exit_price),
            "pnl": pnl, "cause": cause}


def _entry_bar_time(position):
    """Epoch of the signal bar that opened the position, or None.

    entry_bar_time is written at fill time (Phase D). Adopted
    positions carry opened_epoch (MT5 open time, true UTC after
    Phase D conversion): floor it to the M15 grid — the fill
    happened at/after that bar's close, so bars strictly after
    it are the held bars (backtest entry_index semantics).
    """
    value = position.get("entry_bar_time")
    if value is not None:
        try:
            return int(value)
        except (TypeError, ValueError):
            pass
    opened = position.get("opened_epoch")
    if opened:
        try:
            opened = int(float(opened))
            return opened - (opened % 900)
        except (TypeError, ValueError):
            pass
    return None


def reconcile_positions(guard, positions, desk, symbol, bars, strat,
                        fee_pct=0.0, manager="", log_fn=None,
                        broker_close_fn=None):
    """Dua cac vi the mo cua (desk, symbol) qua cac nen `bars` moi.

    Tra (closed, still_open): danh sach dict lenh da dong (moi dict co
    position/exit/pnl/cause) va danh sach vi the con mo (chinh la
    `positions` sau khi da loai lenh dong, voi SL trailing da cap nhat).
    Khong bao gio raise vi du lieu nen thieu — het nen ma khong cham
    SL/TP thi vi the cu mo.

    Phase D parity: chi xet nen SAU nen vao lenh, thu tu thoat y
    het backtest (trailing -> SL -> TP -> dao chieu -> time_exit),
    ATR trailing tinh tu lich su den nen dang xet. broker_close_fn
    (neu co): fn(position, cause, bar) -> (ok, fill_price|None,
    note). Dong ghi so chi khi ok; fill_price (gia khop that tren
    broker) thay gia suy tu nen khi co. SL/TP cung qua fn de xac
    nhan vi the da dong tren MT5.
    """
    log = log_fn or log_decision
    mine = [p for p in positions if p["desk"] == desk and p["symbol"] == symbol]
    closed = []
    if not mine or not bars:
        still_open = [p for p in positions
                      if p["desk"] == desk and p["symbol"] == symbol]
        return closed, still_open
    highs = [float(b["high"]) for b in bars]
    lows = [float(b["low"]) for b in bars]
    closes = [float(b["close"]) for b in bars]
    _params = getattr(strat, "params", None) or {}
    atr_period = int(_params.get("atr_period", 14) or 14)
    max_hold = int(_params.get("max_hold_bars", 0) or 0)
    for position in list(mine):
        direction = position["direction"]
        sl, tp = float(position["sl"]), float(position["tp"])
        original_sl = sl
        # SL goc cho khoang cach kich hoat trailing (Phase D): ban
        # ghi moi co sl_initial; ban ghi cu suy tu ATR luc vao lenh
        # (sl_dist = atr_sl_mult x ATR); cuoi cung dung SL hien tai.
        sl_initial = position.get("sl_initial")
        if sl_initial is None:
            _atr_entry = float(position.get("atr") or 0.0)
            _mult = float(_params.get("atr_sl_mult", 0) or 0)
            if _atr_entry > 0 and _mult > 0:
                _dist = _mult * _atr_entry
                sl_initial = (float(position["entry"]) - _dist
                              if direction == "BUY"
                              else float(position["entry"]) + _dist)
            else:
                sl_initial = original_sl
        entry_bt = _entry_bar_time(position)
        held = 0
        for idx, bar in enumerate(bars):
            if entry_bt is not None and int(bar["time"]) <= entry_bt:
                continue
            held += 1
            # 1. Trailing SL theo gia dong cua + ATR hien tai (nhu
            # backtest). trailing tat thi tra nguyen SL. Cua so nen
            # ngan hon ATR period (chi xay ra ngoai live 300 nen):
            # dung ATR luc vao lenh lam du phong de trailing khong
            # chet im lang.
            atr_val = _atr(highs[:idx + 1], lows[:idx + 1],
                           closes[:idx + 1], atr_period)
            if not atr_val:
                atr_val = float(position.get("atr") or 0.0) or None
            if atr_val:
                sl = strat.trailing_stop(position["entry"], sl,
                                         direction,
                                         float(bar["close"]), atr_val,
                                         sl_initial=sl_initial)
                position["sl"] = sl
            # 2. SL truoc, TP sau (cung bar cham ca hai -> SL).
            # Phase C: vi the nhan nuoi co the khong co SL/TP tren
            # broker (sl/tp = 0) — bo qua kiem tra tuong ung thay
            # vi dong nham ngay (TP=0 se luon "cham" voi BUY).
            exit_price = None
            cause = None
            if direction == "BUY":
                if sl > 0 and float(bar["low"]) <= sl:
                    exit_price = sl
                    cause = "trailing" if sl != original_sl else "SL"
                elif tp > 0 and float(bar["high"]) >= tp:
                    exit_price, cause = tp, "TP"
            else:  # SELL
                if sl > 0 and float(bar["high"]) >= sl:
                    exit_price = sl
                    cause = "trailing" if sl != original_sl else "SL"
                elif tp > 0 and float(bar["low"]) <= tp:
                    exit_price, cause = tp, "TP"
            # 3. Dao chieu day du tren lich su den nen nay.
            if exit_price is None and strat.reversal_exit(
                    direction, bars[:idx + 1]):
                exit_price, cause = float(bar["close"]), "dao chieu"
            # 4. Time exit: da giu du max_hold nen sau nen vao lenh.
            if exit_price is None and max_hold > 0 and held >= max_hold:
                exit_price, cause = float(bar["close"]), "time_exit"
            if exit_price is None:
                continue
            # Dong that tren broker truoc khi ghi so (Phase D).
            if broker_close_fn is not None:
                ok, fill_price, note = broker_close_fn(
                    position, cause, bar)
                if not ok:
                    log(position["symbol"], "BROKER-CLOSE-FAILED",
                        f"Broker close failed for {direction} "
                        f"{position['symbol']} ticket "
                        f"{position.get('ticket')} ({cause}): {note} "
                        "— position kept open, retry next cycle",
                        desk=position["desk"], manager=manager)
                    break
                if fill_price is not None:
                    exit_price = float(fill_price)
            closed.append(_close_position(
                guard, positions, position, exit_price, cause,
                fee_pct, manager, log))
            break
    still_open = [p for p in positions if p["desk"] == desk and p["symbol"] == symbol]
    return closed, still_open


def _day_start_epoch(date_str):
    """Epoch (giay) luc 0h00 UTC ngay `date_str` (YYYY-MM-DD).

    Phase D: opened_date va deal time deu la UTC (deal time qua
    chuyen doi server->UTC), nen moc ngay cung tinh UTC — truoc
    day dung gio dia phuong cua may (Windows ICT / phone ICT
    cung lech 7h so voi UTC, deal sau nua dem UTC bi loai nham).
    Dung de loai deal cu: deal dong lenh phai xay ra sau ngay mo
    vi the.
    """
    try:
        parsed = datetime.fromisoformat(str(date_str))
        return calendar.timegm(parsed.timetuple())
    except (ValueError, TypeError, OverflowError):
        return 0


def _deal_field(deal, name):
    if isinstance(deal, dict):
        return deal.get(name)
    return getattr(deal, name, None)


def realize_deals(guard, positions, deals, manager="", log_fn=None):
    """Doi chieu vi the mo voi deal da dong tren MT5 (history_deals_get).

    deals: list dict/object co symbol, type (0=BUY, 1=SELL — chieu cua
    deal DONG lenh, nguoc huong vi the mo), price, profit (neu co),
    time (epoch, neu co — deal phai xay ra tu ngay mo vi the tro di,
    tranh deal cu dong nham vi the moi).
    Moi deal dong khop 1 vi the mo cung symbol, nguoc huong: dong vi the
    o gia deal, P&L lay tu deal.profit neu co, khong thi tinh tu gia.
    Tra (closed, unmatched_deals). Vi the khong khop deal nao thi giu
    nguyen de reconcile theo nen xu ly tiep.
    """
    log = log_fn or log_decision
    closed = []
    remaining = list(deals or [])
    for position in list(positions):
        match = None
        opened_ts = _day_start_epoch(position.get("opened_date", ""))
        for deal in remaining:
            d_symbol = _deal_field(deal, "symbol")
            d_type = _deal_field(deal, "type")
            # Deal dong lenh co type nguoc huong vi the mo.
            opposite = 1 if position["direction"] == "BUY" else 0
            if d_symbol != position["symbol"] or d_type != opposite:
                continue
            # Phase D: deal MO lenh (entry=0/IN) khong bao gio dong
            # vi the — deal mo cua vi the nguoc huong khac co type
            # trung "opposite" nhung khong phai deal dong.
            d_entry = _deal_field(deal, "entry")
            if d_entry is not None:
                try:
                    if int(d_entry) == 0:
                        continue
                except (TypeError, ValueError):
                    pass
            # Phase D: vi the co ticket chi khop deal cua CHINH no
            # (position_id) — deal dong cua lenh truoc trong cung
            # ngay khong duoc dong nham vi the moi (replay Phase D
            # bat duoc: so dong ao -> gioi han vi the mo -> xep
            # lenh chong nhau).
            ticket = position.get("ticket")
            d_pos = _deal_field(deal, "position_id")
            if ticket is not None and d_pos is not None:
                try:
                    if int(d_pos) != int(ticket):
                        continue
                except (TypeError, ValueError):
                    pass
            d_time = _deal_field(deal, "time")
            if d_time is not None and float(d_time) < opened_ts:
                continue  # deal cu hon ngay mo vi the — khong phai deal nay
            opened_epoch = position.get("opened_epoch")
            if d_time is not None and opened_epoch:
                if float(d_time) < float(opened_epoch):
                    continue  # deal truoc luc mo vi the nay
            match = deal
            break
        if match is None:
            continue
        remaining.remove(match)
        price = _deal_field(match, "price")
        profit = _deal_field(match, "profit")
        exit_price = float(price) if price is not None else float(position["entry"])
        if profit is not None:
            pnl = float(profit)
        else:
            pnl = position_pnl(position, exit_price)
        guard.record_pnl(position["desk"], pnl)
        positions.remove(position)
        log(position["symbol"], "CLOSE",
            f"Dong {position['direction']} {position['symbol']} @ {exit_price:g} "
            f"P&L {pnl:.2f} USD (MT5 deal)",
            desk=position["desk"], manager=manager)
        closed.append({"position": position, "exit": exit_price,
                       "pnl": pnl, "cause": "MT5 deal"})
    return closed, remaining


def new_position(desk, symbol, direction, entry, sl, tp, volume,
                 contract_size, atr_value, ticket=None,
                 opened_epoch=None, entry_bar_time=None):
    """Ban ghi vi the mo moi, dung dinh dang state da chot (Phase 4).

    Phase D: opened_date theo UTC (khop deal time UTC + adoption);
    ticket/opened_epoch/entry_bar_time ghi khi co (duong dat lenh
    that) de reconcile tinh dung so nen da giu (time_exit) va
    adoption khop dung vi the theo ticket.
    """
    opened_epoch = float(opened_epoch) if opened_epoch else None
    if opened_epoch:
        opened_date = datetime.fromtimestamp(
            opened_epoch, timezone.utc).date().isoformat()
    else:
        opened_date = datetime.now(timezone.utc).date().isoformat()
    entry = {
        "desk": desk,
        "symbol": symbol,
        "direction": direction,
        "entry": float(entry),
        "sl": float(sl),
        # Phase D: SL goc de trailing tinh khoang cach kich hoat
        # (SL hien tai doi dan theo trailing, khong dung lam moc).
        "sl_initial": float(sl),
        "tp": float(tp),
        "volume": float(volume),
        "contract_size": float(contract_size),
        "atr": float(atr_value) if atr_value else 0.0,
        "opened_date": opened_date,
    }
    if ticket is not None:
        entry["ticket"] = ticket
    if opened_epoch:
        entry["opened_epoch"] = opened_epoch
    if entry_bar_time is not None:
        entry["entry_bar_time"] = int(entry_bar_time)
    return entry
