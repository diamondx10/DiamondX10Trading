"""Khop lenh DEMO qua MT5 (Exness demo) — CHI DEMO, KHONG BAO GIO LENH THAT.

Chan DEMO-ONLY (bat buoc, co test):
1. Config phai noi ro demo_only: true; neu config ghi live/real -> tu choi.
2. Tai khoan dang dang nhap tren MT5 phai la tai khoan demo:
   - trade_mode == ACCOUNT_TRADE_MODE_DEMO (0), HOAC
   - account_info().demo == True, HOAC
   - ten server chua 'Demo' / 'Trial' (vd 'Exness-MT5Trial7').
   Tu choi ngay neu trade_mode == REAL, hoac server chua 'Real',
   hoac khong lay duoc thong tin tai khoan.
   NGOAI LE CO PHAM VI (muc 95, Phu lenh 2026-12-07): tai khoan
   KHONG phai demo van duoc chap nhan NEU ho so cua broker DANG
   DUNG (mt5.profiles.<mt5.broker>) co allow_non_demo: true —
   mac dinh false/khong co o moi noi; config ship chi bat cho
   ho so "ftmo" (tai khoan FTMO duoc tai tro cua user). Moi lan
   chap nhan theo ngoai le nay deu in canh bao LOUD va ghi
   decisions log — khong bao gio im lang.
3. Chi goi mt5.order_send() sau khi vuot qua chan tren. Che do dry-run
   (chi tinh toan, khong gui lenh) khong goi order_send().

Dinh co (position sizing): lay tu risk.position_size() — so tien vao
lenh sao cho lo toi da = von desk * max_risk_per_trade_pct — roi doi
sang lot MT5 theo contract size cua symbol (mac dinh 1 lot = 100.000
don vi, vd Forex; XAUUSD 1 lot = 100 oz; co the truyen contract_size
rieng cho tung symbol). Lam tron xuong buoc 0.01 lot, toi thieu 0.01.

Moi lenh (ca dry-run) deu ghi vao decisions log theo dinh dang chung
cua decisions.py: date, desk, symbol, action, reason, manager.
"""
from .decisions import log_decision
from .observe import log_would_be, observe_enabled
from .risk import position_size

# Hang cua MetaTrader5 (dung so that de code van chay khi goi chua cai).
MT5_TRADE_MODE_DEMO = 0
MT5_TRADE_MODE_REAL = 1
MT5_ORDER_TYPE_BUY = 0
MT5_ORDER_TYPE_SELL = 1
MT5_TRADE_RETCODE_DONE = 10009

# Contract size mac dinh theo loai symbol (1 lot = bao nhieu don vi).
CONTRACT_SIZES = {
    "forex": 100000,
    "xauusd": 100,
    "crypto": 1,
    "us_securities": 1,
}
DEFAULT_CONTRACT_SIZE = 100000
MIN_VOLUME = 0.01


class NotDemoAccountError(RuntimeError):
    """Tai khoan khong phai demo (hoac khong xac minh duoc) — tu choi lenh."""


def _trade_mode(mt5, account_info):
    """Doc trade_mode tu account_info; tra None neu khong doc duoc."""
    if account_info is None:
        return None
    mode = getattr(account_info, "trade_mode", None)
    if mode is None and isinstance(account_info, dict):
        mode = account_info.get("trade_mode")
    if isinstance(mode, str):
        return MT5_TRADE_MODE_DEMO if mode.lower() == "demo" else MT5_TRADE_MODE_REAL
    return mode


def _server_name(account_info, server=None):
    if server:
        return str(server)
    if account_info is None:
        return ""
    return str(getattr(account_info, "server", "") or "")


def account_is_demo(mt5, account_info, server=None):
    """True neu chac chan la tai khoan demo; False neu la that hoac mo ho."""
    if account_info is None:
        return False
    mode = _trade_mode(mt5, account_info)
    name = _server_name(account_info, server).lower()
    if mode == MT5_TRADE_MODE_REAL or "real" in name:
        return False
    if mode == MT5_TRADE_MODE_DEMO:
        return True
    if getattr(account_info, "demo", False) is True:
        return True
    if "demo" in name or "trial" in name:
        return True
    return False


def active_broker_id(cfg):
    """Broker dang dung theo cfg mt5.broker (muc 95); "" neu chua dat."""
    mt5_cfg = (cfg or {}).get("mt5") or {}
    if not isinstance(mt5_cfg, dict):
        return ""
    return str(mt5_cfg.get("broker") or "").strip().lower()


def profile_allows_non_demo(cfg, broker_id=None):
    """True neu ho so cua broker DANG DUNG co allow_non_demo: true
    (muc 95). broker_id truyen vao thi xet ho so do thay vi broker
    dang dung. Chi doc dung ho so cua broker duoc xet — co co o
    ho so KHAC (khong dang dung) thi KHONG tinh. Mac dinh
    false/khong co o moi noi."""
    mt5_cfg = (cfg or {}).get("mt5") or {}
    if not isinstance(mt5_cfg, dict):
        return False
    broker = str(broker_id or active_broker_id(cfg) or "").strip().lower()
    if not broker:
        return False
    profiles = mt5_cfg.get("profiles") or {}
    if not isinstance(profiles, dict):
        return False
    prof = profiles.get(broker) or {}
    return isinstance(prof, dict) and prof.get("allow_non_demo") is True


def account_gate(cfg, mt5, account_info, server=None):
    """Cong tai khoan dung chung cho live / listener / CLI /
    test_run / quickstart (muc 95).

    Tra (allowed, via_flag):
    - tai khoan demo -> (True, False);
    - khong demo NHUNG ho so broker dang dung co allow_non_demo
      -> (True, True) — caller PHAI canh bao LOUD (xem
      warn_non_demo_accepted);
    - con lai (ke ca account_info=None) -> (False, False).
    """
    if account_is_demo(mt5, account_info, server):
        return True, False
    if account_info is not None and profile_allows_non_demo(cfg):
        return True, True
    return False, False


def warn_non_demo_accepted(cfg, account_info=None, server=None):
    """Canh bao LOUD khi tai khoan khong-demo duoc chap nhan qua
    allow_non_demo (muc 95): in ra terminal + ghi decisions log
    (action NON-DEMO-ACCEPTED). Tra chuoi canh bao. Khong bao gio
    raise — ghi log loi thi bo qua, canh bao van da in."""
    broker = active_broker_id(cfg) or "?"
    message = (
        "WARNING: non-demo (funded/real) account accepted via "
        f"profile flag allow_non_demo — broker: {broker}")
    print(message)
    try:
        log_decision(
            "MT5", "NON-DEMO-ACCEPTED",
            f"{message} (server={_server_name(account_info, server)!r}, "
            f"trade_mode={_trade_mode(None, account_info)!r})")
    except Exception:  # noqa: BLE001 — log loi khong duoc nuot canh bao
        pass
    return message


def check_demo_only(cfg, mt5, account_info, server=None):
    """Chan DEMO-ONLY. Vuot qua moi cho gui lenh; neu khong -> raise.

    cfg: dict config (load tu config.yaml). mt5: module MetaTrader5
    (de lay hang TRADE_MODE khi co). account_info: ket qua cua
    mt5.account_info().
    """
    mt5_cfg = (cfg or {}).get("mt5") or {}
    if mt5_cfg.get("demo_only") is False:
        raise NotDemoAccountError(
            "Config mt5.demo_only=false — connector nay CHI chay demo, tu choi."
        )
    data_cfg = (cfg or {}).get("data") or {}
    if str(data_cfg.get("provider", "")).lower() in ("live", "real"):
        raise NotDemoAccountError(
            "Config data.provider='live'/'real' — connector nay CHI chay demo, tu choi."
        )
    if account_info is None:
        raise NotDemoAccountError(
            "Khong lay duoc thong tin tai khoan MT5 — khong xac minh duoc "
            "la demo nen tu choi gui lenh."
        )
    if not account_is_demo(mt5, account_info, server):
        # Ngoai le muc 95: ho so broker DANG DUNG co allow_non_demo
        # thi chap nhan — nhung PHAI canh bao LOUD + ghi log truoc.
        if profile_allows_non_demo(cfg):
            warn_non_demo_accepted(cfg, account_info, server)
            return
        raise NotDemoAccountError(
            "Tai khoan MT5 dang dang nhap KHONG phai demo "
            f"(server={_server_name(account_info, server)!r}, "
            f"trade_mode={_trade_mode(mt5, account_info)!r}) — "
            "connector nay CHI chay demo, tu choi gui lenh."
        )


def position_size_lots(capital_usd, risk_pct, entry, stop_loss,
                       contract_size=DEFAULT_CONTRACT_SIZE):
    """Doi position sizing (don vi) sang lot MT5, lam tron xuong 0.01.

    Tra 0.0 neu khong tinh duoc (entry == stop_loss, von <= 0, ...).
    """
    if capital_usd <= 0 or contract_size <= 0:
        return 0.0
    units = position_size(capital_usd, risk_pct, entry, stop_loss)
    if units <= 0:
        return 0.0
    lots = int((units / contract_size) * 100) / 100.0  # tron XUONG buoc 0.01
    return lots if lots >= MIN_VOLUME else 0.0


def _order_type(mt5, action):
    if action == "BUY":
        return getattr(mt5, "ORDER_TYPE_BUY", MT5_ORDER_TYPE_BUY)
    return getattr(mt5, "ORDER_TYPE_SELL", MT5_ORDER_TYPE_SELL)


def check_margin(mt5, symbol, volume, price, account_info=None,
                 broker_symbol=None):
    """Kiem tra ky quy kha dung truoc khi gui lenh (Q3, Phase 4).

    - mt5 co order_check: goi order_check voi request tuong tu lenh that;
      retcode 0 = du ky quy, khac 0 = khong du (ghi retcode vao message).
    - mt5 la None hoac khong co order_check (che do mo phong): bo qua,
      tra (True, ...) voi ghi chu ro rang.
    Tra (ok, message). Khong bao gio raise — place_demo_order quyet dinh.
    broker_symbol: ten tren broker (vd 'EURUSDm' tren Trial); neu co thi
    order_check dung ten do, con log/ly do van dung ten chuan `symbol`.
    """
    if mt5 is None or not hasattr(mt5, "order_check"):
        return True, "skipping margin check in simulation mode (no MT5)"
    request = {
        "action": getattr(mt5, "TRADE_ACTION_DEAL", 1),
        "symbol": broker_symbol or symbol,
        "volume": float(volume),
        "type": getattr(mt5, "ORDER_TYPE_BUY", MT5_ORDER_TYPE_BUY),
        "price": float(price),
        "sl": 0.0,
        "tp": 0.0,
        "deviation": 20,
        "magic": 20261126,
        "comment": "DiamondX10 DEMO margin check",
        "type_time": getattr(mt5, "ORDER_TIME_GTC", 0),
        "type_filling": getattr(mt5, "ORDER_FILLING_IOC", 1),
    }
    result = mt5.order_check(request)
    if result is None:
        return False, "could not check margin (order_check returned None)"
    retcode = getattr(result, "retcode", None)
    if retcode == 0:
        return True, "sufficient margin"
    return False, f"insufficient margin: order_check retcode={retcode}"


def place_demo_order(mt5, *, symbol, action, volume, price, sl, tp=None,
                     desk, manager, cfg=None, account_info=None, server=None,
                     dry_run=False, comment="DiamondX10 DEMO",
                     broker_symbol=None):
    """Dat lenh DEMO qua MT5. Tra ve dict ket qua; dry_run thi khong gui lenh.

    - action: 'BUY' / 'SELL' (khong dat lenh khi 'HOLD').
    - volume: lot MT5. price: gia vao lenh. sl: stop loss (bat buoc).
    - cfg/account_info/server: de chay chan DEMO-ONLY truoc khi gui.
    - Moi lenh (ke ca dry-run) deu ghi vao decisions log.
    - broker_symbol: ten tren broker (vd 'EURUSDm' tren Trial); neu co
      thi request order_send/order_check dung ten do, con log/ly do
      van dung ten chuan `symbol`.
    """
    if action not in ("BUY", "SELL"):
        raise ValueError(f"Cannot place an order with action {action!r} (BUY/SELL only)")
    if volume <= 0:
        raise ValueError(f"Volume must be > 0, got {volume}")
    if sl is None or sl <= 0:
        raise ValueError("Stop loss (sl) is required for every demo order")
    # Chan DEMO-ONLY: chi bo qua khi dry-run VA khong co account_info de kiem.
    if not dry_run or account_info is not None:
        check_demo_only(cfg or {"mt5": {"demo_only": True}}, mt5, account_info, server)
    request = {
        "action": getattr(mt5, "TRADE_ACTION_DEAL", 1),
        "symbol": broker_symbol or symbol,
        "volume": float(volume),
        "type": _order_type(mt5, action),
        "price": float(price),
        "sl": float(sl),
        "tp": float(tp) if tp else 0.0,
        "deviation": 20,
        "magic": 20261126,
        "comment": comment,
        "type_time": getattr(mt5, "ORDER_TIME_GTC", 0),
        "type_filling": getattr(mt5, "ORDER_FILLING_IOC", 1),
    }
    reason = f"DEMO {action} {symbol} {volume} lot @ {price} (SL {sl}, TP {tp or 0.0})"
    if dry_run:
        log_decision(symbol, f"DRY-RUN-{action}", reason + " [dry-run, order not sent]",
                     desk=desk, manager=manager)
        return {"status": "DRY_RUN", "request": request, "order": None}
    # Kiem tra ky quy (Q3, Phase 4): SAU chan DEMO-ONLY, TRUOC order_send.
    # Che do mo phong (khong co MT5/order_check) thi bo qua va ghi ro vao log.
    margin_ok, margin_msg = check_margin(mt5, symbol, volume, price,
                                         account_info,
                                         broker_symbol=broker_symbol)
    if not margin_ok:
        raise RuntimeError(
            f"Insufficient margin to place demo order {symbol} {action} "
            f"{volume} lot @ {price}: {margin_msg}"
        )
    if margin_msg.startswith("skipping"):
        reason += f" [margin: {margin_msg}]"
    # Observe mode (Android parity Phase B): cong tai khoan + ky quy
    # da chay y het duong that, nhung order_send bi chan — ghi
    # would-be vao decisions log, tra OBSERVE, khong lenh nao ra
    # broker. Xem observe.py (arm can ca config + env).
    if observe_enabled(cfg):
        log_would_be(
            symbol, "OBSERVE-WOULD-PLACE",
            f"WOULD PLACE {reason} [observe: order not sent]",
            desk=desk, manager=manager)
        return {"status": "OBSERVE", "observe": True,
                "request": request, "order": None,
                "margin_check": margin_msg}
    result = mt5.order_send(request)
    if result is None:
        raise RuntimeError(f"MT5 order_send returned None. MT5 error: {mt5.last_error()}")
    retcode = getattr(result, "retcode", None)
    done = getattr(mt5, "TRADE_RETCODE_DONE", MT5_TRADE_RETCODE_DONE)
    if retcode != done:
        raise RuntimeError(
            f"MT5 rejected the demo order {symbol} {action}: retcode={retcode}, "
            f"comment={getattr(result, 'comment', '')}"
        )
    log_decision(symbol, action, reason + f" [order {getattr(result, 'order', '')}]",
                 desk=desk, manager=manager)
    return {"status": "SENT", "request": request,
            "order": getattr(result, "order", None), "retcode": retcode,
            "margin_check": margin_msg}


def check_symbols_available(mt5, symbols, server=None, suffix=None):
    """Tra ve (co, thieu): danh sach symbol co / khong co tren server demo.

    Tra ve ten CHUAN. Khi truyen server/suffix thi kiem tra TEN TREN
    BROKER (resolve_mt5_symbol); khi khong truyen ca 2 thi giu hanh vi
    cu (kiem tra ten chuan).
    """
    from .data.mt5_feed import resolve_mt5_symbol

    have, missing = [], []
    for symbol in symbols:
        if server is None and suffix is None:
            name = symbol
        else:
            name = resolve_mt5_symbol(symbol, server, suffix)
        (have if mt5.symbol_info(name) is not None else missing).append(symbol)
    return have, missing


def _tick_field(tick, name):
    """Doc 1 truong tick (object co attribute hoac dict) -> float|None."""
    value = tick.get(name) if isinstance(tick, dict) else getattr(
        tick, name, None)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _deal_field(deal, name):
    """Doc 1 truong deal lich su (object/dict) -> float (mac dinh 0)."""
    value = deal.get(name) if isinstance(deal, dict) else getattr(
        deal, name, None)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _realized_pnl(mt5, ticket, fallback):
    """P/L da thuc hien cua 1 vi the vua dong, doc tu lich su deal.

    history_deals_get(position=ticket) -> tong profit + swap +
    commission. Doc khong duoc (ban gia / API loi / khong co deal)
    thi roi ve P/L tam tinh cuoi cung cua vi the (fallback).
    """
    deals_fn = getattr(mt5, "history_deals_get", None)
    if callable(deals_fn):
        try:
            deals = deals_fn(position=ticket)
        except TypeError:
            deals = None
        except Exception:  # noqa: BLE001 — P/L chi de bao cao
            deals = None
        if deals:
            total = 0.0
            for deal in deals:
                total += (_deal_field(deal, "profit")
                          + _deal_field(deal, "swap")
                          + _deal_field(deal, "commission"))
            return total
    try:
        return float(fallback)
    except (TypeError, ValueError):
        return 0.0


def close_position(mt5, *, symbol, position, desk, manager, cfg=None,
                   account_info=None, server=None, broker_symbol=None,
                   deviation=20, reason_label=None, order_comment=None):
    """Dong 1 vi the MT5 dang mo (muc 99 — dong som theo review Yuling).

    position: dict vi the da chuan hoa (portfolio_review.normalize_
    position): {ticket, side, volume, profit, ...}. Gui deal NGUOC
    huong cho TOAN BO volume, gan vao ticket (truong "position") de
    MT5 dong dung vi the do (ke ca khi co vi the hedge doi xung).

    Kiem tra tai khoan DEMO truoc nhu place_demo_order (check_demo_
    only — cung cong tai khoan cho ca mo va dong). Gia dong lay tu
    tick: dong LONG bang bid, dong SHORT bang ask. Retcode khac
    TRADE_RETCODE_DONE thi raise RuntimeError kem retcode + comment
    (listener hien nguyen van len Telegram nhu luong dat lenh).

    reason_label / order_comment (muc 104): nhan ly do ghi vao
    decisions log + comment gan len lenh MT5 — mac dinh None giu
    nguyen van ban muc 99 ("portfolio review, rule 99" /
    "DiamondX10 CLOSE (rule 99)"); duong tat toan cuong buc muc 104
    truyen nhan LONG-BREAK-FLAT cua no.

    Tra {"status": "CLOSED", "request", "order", "price", "pnl",
    "retcode"} va ghi 1 dong decisions log "CLOSE".
    """
    side = str(position.get("side") or "").upper()
    ticket = position.get("ticket")
    try:
        volume = float(position.get("volume"))
    except (TypeError, ValueError):
        volume = 0.0
    if side not in ("BUY", "SELL"):
        raise ValueError(f"Khong ro huong vi the de dong: {side!r}")
    if ticket is None:
        raise ValueError("Thieu ticket vi the de dong")
    if volume <= 0:
        raise ValueError(f"Volume vi the khong hop le: {volume}")
    cfg = cfg if cfg is not None else {"mt5": {"demo_only": True}}
    check_demo_only(cfg, mt5, account_info, server)
    tick = None
    tick_fn = getattr(mt5, "symbol_info_tick", None)
    if callable(tick_fn):
        try:
            tick = tick_fn(broker_symbol or symbol)
        except Exception:  # noqa: BLE001 — bao loi ro o duoi
            tick = None
    price = None
    if tick is not None:
        price = _tick_field(tick, "bid" if side == "BUY" else "ask")
    if price is None or price <= 0:
        raise RuntimeError(
            f"Could not get market price to close {symbol} "
            f"ticket {ticket}")
    order_type = (getattr(mt5, "ORDER_TYPE_SELL", 1) if side == "BUY"
                  else getattr(mt5, "ORDER_TYPE_BUY", 0))
    request = {
        "action": getattr(mt5, "TRADE_ACTION_DEAL", 1),
        "symbol": broker_symbol or symbol,
        "volume": volume,
        "type": order_type,
        "position": ticket,
        "price": price,
        "deviation": int(deviation),
        "magic": 20261126,
        "comment": order_comment or "DiamondX10 CLOSE (rule 99)",
        "type_time": getattr(mt5, "ORDER_TIME_GTC", 0),
        "type_filling": getattr(mt5, "ORDER_FILLING_IOC", 1),
    }
    # Observe mode (Android parity Phase B): gia dong + cong tai
    # khoan da chay nhu that, nhung deal dong khong gui — ghi
    # would-be, tra OBSERVE-CLOSED (pnl = P/L tam tinh hien tai,
    # chi de bao cao would-be). Xem observe.py.
    if observe_enabled(cfg):
        try:
            would_pnl = float(position.get("profit") or 0.0)
        except (TypeError, ValueError):
            would_pnl = 0.0
        log_would_be(
            symbol, "OBSERVE-WOULD-CLOSE",
            f"WOULD CLOSE {side} {symbol} {volume:g} lot @ {price} "
            f"(ticket {ticket}) floating P/L {would_pnl:.2f} USD "
            f"({reason_label or 'portfolio review, rule 99'}) "
            "[observe: close not sent]",
            desk=desk, manager=manager)
        return {"status": "OBSERVE-CLOSED", "observe": True,
                "request": request, "order": None, "price": price,
                "pnl": would_pnl, "retcode": None}
    result = mt5.order_send(request)
    if result is None:
        raise RuntimeError(
            f"MT5 order_send returned None. MT5 error: {mt5.last_error()}")
    retcode = getattr(result, "retcode", None)
    if retcode != getattr(mt5, "TRADE_RETCODE_DONE", 10009):
        comment = getattr(result, "comment", "") or ""
        raise RuntimeError(
            f"MT5 rejected the close of {symbol} ticket {ticket}: "
            f"retcode={retcode}, comment={comment}")
    pnl = _realized_pnl(mt5, ticket, position.get("profit"))
    log_decision(
        symbol, "CLOSE",
        f"CLOSE {side} {symbol} {volume:g} lot @ {price} "
        f"(ticket {ticket}) realized P/L {pnl:.2f} USD "
        f"({reason_label or 'portfolio review, rule 99'})",
        desk=desk, manager=manager)
    return {"status": "CLOSED", "request": request,
            "order": getattr(result, "order", None), "price": price,
            "pnl": pnl, "retcode": retcode}
