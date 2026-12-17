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
MT5_TRADE_RETCODE_DONE_PARTIAL = 10010

# Phase D: ten retcode MT5 de thong bao loi doc duoc tren Telegram
# + test khoa mapping (requote/invalid stops/market closed/...).
RETCODE_NAMES = {
    10004: "REQUOTE", 10006: "REJECT", 10007: "CANCEL",
    10008: "PLACED", 10009: "DONE", 10010: "DONE_PARTIAL",
    10011: "ERROR", 10012: "TIMEOUT", 10013: "INVALID_REQUEST",
    10014: "INVALID_VOLUME", 10015: "INVALID_PRICE",
    10016: "INVALID_STOPS", 10017: "TRADE_DISABLED",
    10018: "MARKET_CLOSED", 10019: "NO_MONEY",
    10020: "PRICE_CHANGED", 10021: "PRICE_OFF",
    10022: "INVALID_EXPIRATION", 10023: "ORDER_CHANGED",
    10024: "TOO_MANY_REQUESTS", 10026: "SERVER_DISABLES_AT",
    10027: "AUTOTRADING_DISABLED", 10028: "LOCKED",
    10029: "FROZEN", 10030: "INVALID_FILL", 10031: "NO_CONNECTION",
    10032: "ONLY_REAL", 10033: "LIMIT_ORDERS",
    10034: "LIMIT_VOLUME", 10035: "INVALID_ORDER",
    10036: "POSITION_CLOSED", 10038: "INVALID_CLOSE_VOLUME",
    10039: "CLOSE_ORDER_EXIST", 10040: "LIMIT_POSITIONS",
    10041: "REJECT_CANCEL", 10042: "LONG_ONLY",
    10043: "SHORT_ONLY", 10044: "CLOSE_ONLY",
    10045: "FIFO_CLOSE",
}


def retcode_label(retcode):
    """'10018 (MARKET_CLOSED)' hoac '10018' khi khong biet ten."""
    name = RETCODE_NAMES.get(retcode)
    return f"{retcode} ({name})" if name else f"{retcode}"


def _readback_position(mt5, ticket):
    """Vi the mo theo ticket -> (volume, price_open, sl, tp) | None.

    Dung xac nhan partial fill (Phase D): retcode DONE_PARTIAL
    nghia la lenh khop mot phan — khoi luong/gia that lay tu vi
    the tren MT5, khong doan tu request.
    """
    if ticket is None:
        return None
    get = getattr(mt5, "positions_get", None)
    if not callable(get):
        return None
    try:
        raws = get(ticket=int(ticket))
    except TypeError:
        try:
            raws = [r for r in (get() or [])
                    if _deal_field(r, "ticket") == float(ticket)]
        except Exception:  # noqa: BLE001
            return None
    except Exception:  # noqa: BLE001
        return None
    if not raws:
        return None
    raw = raws[0]

    def _f(name):
        value = raw.get(name) if isinstance(raw, dict) \
            else getattr(raw, name, None)
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    return {"volume": _f("volume"), "price": _f("price_open"),
            "sl": _f("sl"), "tp": _f("tp")}

# Contract size mac dinh theo loai symbol (1 lot = bao nhieu don vi).
CONTRACT_SIZES = {
    "forex": 100000,
    "xauusd": 100,
    "crypto": 1,
    "us_securities": 1,
}
DEFAULT_CONTRACT_SIZE = 100000
MIN_VOLUME = 0.01

# Magic number on every DX10 order (Phase C idempotency/adoption
# attribution). Foreign positions carry any other magic.
DX10_MAGIC = 20261126
DUPLICATE_WINDOW_MIN = 20.0


def _node_guard_gate(cfg=None, node_guard=None):
    """Raise NodeGuardRefused when the node guard refuses orders.

    Defense in depth (Phase C): live/listener pre-check the guard
    for clean refusal semantics; this gate inside execution makes
    sure NO order path (direct, listener tap, rule-104 close,
    webapi) can reach order_send from a yielded node. No active
    guard (legacy/token-less process) -> no-op.
    """
    guard = node_guard
    if guard is None:
        from .node_guard import active_guard

        guard = active_guard()
    if guard is not None:
        guard.require("orders")
    return guard


def _pos_field(raw, name, default=None):
    if isinstance(raw, dict):
        return raw.get(name, default)
    return getattr(raw, name, default)


def _pos_side(raw):
    ptype = _pos_field(raw, "type")
    if isinstance(ptype, str):
        side = ptype.strip().upper()
        return side if side in ("BUY", "SELL") else None
    if ptype == 0:
        return "BUY"
    if ptype == 1:
        return "SELL"
    return None


def _is_dx10_raw(raw):
    magic = _pos_field(raw, "magic")
    if magic is not None:
        try:
            return int(magic) == DX10_MAGIC
        except (TypeError, ValueError):
            return False
    comment = str(_pos_field(raw, "comment", "") or "")
    return "DiamondX10" in comment


def _opened_epoch(raw):
    value = _pos_field(raw, "time")
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def check_duplicate_order(mt5, *, symbol, action, broker_symbol=None,
                          window_min=DUPLICATE_WINDOW_MIN, now=None):
    """(is_duplicate, detail): a DX10 entry for symbol+direction
    opened within `window_min` already exists (Phase C).

    Checks open positions first, then recent history deals
    (entry IN) so a just-closed duplicate still blocks. MT5 read
    failures degrade to "not duplicate" only when positions are
    unreadable AND deals are unreadable is False — unreadable
    positions alone still consult deals. Never raises.
    """
    import time as _time

    if mt5 is None:
        return False, "no MT5 (simulation)"
    now_ts = float(now) if now is not None else _time.time()
    window_s = float(window_min) * 60.0
    names = {symbol, broker_symbol or symbol}

    def _recent(opened):
        return opened is not None and -60.0 <= (now_ts - opened) <= window_s

    get = getattr(mt5, "positions_get", None)
    if callable(get):
        raws = None
        for kwargs in ({"symbol": broker_symbol or symbol}, {}):
            try:
                raws = get(**kwargs)
            except TypeError:
                continue
            except Exception:  # noqa: BLE001 — thu deals o duoi
                raws = None
                break
            if raws is not None:
                break
        for raw in raws or []:
            if str(_pos_field(raw, "symbol", "") or "") not in names \
                    and _pos_field(raw, "symbol"):
                continue
            if _pos_side(raw) != action:
                continue
            if not _is_dx10_raw(raw):
                continue
            if _recent(_opened_epoch(raw)):
                return True, (
                    f"open DX10 {action} position ticket "
                    f"{_pos_field(raw, 'ticket')} on {symbol} opened "
                    f"within {window_min:g} min")
    deals_fn = getattr(mt5, "history_deals_get", None)
    if callable(deals_fn):
        try:
            deals = deals_fn(int(now_ts - window_s), int(now_ts))
        except Exception:  # noqa: BLE001 — deals chi la lop phu
            deals = None
        for deal in deals or []:
            entry = _pos_field(deal, "entry")
            try:
                entry = int(entry) if entry is not None else None
            except (TypeError, ValueError):
                entry = None
            if entry is not None and entry != 0:
                continue  # only DEAL_ENTRY_IN opens a position
            if str(_pos_field(deal, "symbol", "") or "") not in names \
                    and _pos_field(deal, "symbol"):
                continue
            if _pos_side(deal) != action:
                continue
            if not _is_dx10_raw(deal):
                continue
            if _recent(_opened_epoch(deal)):
                return True, (
                    f"DX10 {action} entry deal on {symbol} within "
                    f"{window_min:g} min (position may already be "
                    "closed)")
    return False, "no recent DX10 entry for symbol+direction"


def _duplicate_alert(cfg, symbol, action, detail):
    """Best-effort Telegram private alert for a blocked duplicate."""
    try:
        from . import telegram as telegram_mod

        if telegram_mod.telegram_enabled(cfg):
            telegram_mod.send_message(
                f"DX10 DUPLICATE ORDER BLOCKED: {action} {symbol} "
                f"refused — {detail}. Possible dual-node overlap; "
                "check the other node is stopped.", cfg=cfg)
    except Exception:  # noqa: BLE001 — alert loi khong hong lenh
        pass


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
        "magic": DX10_MAGIC,
        "comment": "DiamondX10 FTMO margin check",
        "type_time": getattr(mt5, "ORDER_TIME_GTC", 0),
        "type_filling": getattr(mt5, "ORDER_FILLING_IOC", 1),
    }
    result = mt5.order_check(request)
    if result is None:
        # EA vua gan lai: lan goi dau tien cho moi symbol co the
        # timeout (Task 113, 2026-12-17) — thu lai mot lan truoc
        # khi chan lenh.
        result = mt5.order_check(request)
    if result is None:
        return False, "could not check margin (order_check returned None)"
    retcode = getattr(result, "retcode", None)
    if retcode == 0:
        return True, "sufficient margin"
    return False, f"insufficient margin: order_check retcode={retcode}"


def place_demo_order(mt5, *, symbol, action, volume, price, sl, tp=None,
                     desk, manager, cfg=None, account_info=None, server=None,
                     dry_run=False, comment="DiamondX10 FTMO",
                     broker_symbol=None, node_guard=None):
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
        "magic": DX10_MAGIC,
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
    # Node guard (Phase C): node dang nhuong (may kia dang active)
    # thi tu choi moi duong dat lenh — lop phong thu trong cung,
    # sau cong tai khoan + ky quy, truoc observe/order_send.
    _node_guard_gate(cfg, node_guard)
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
    # Idempotency (Phase C): khong mo lenh trung symbol+huong ma
    # DX10 vua mo trong 20 phut (vi the dang mo hoac deal vao
    # lenh gan day) — chan cua so trung lenh khi 2 node chong lan.
    is_dup, dup_detail = check_duplicate_order(
        mt5, symbol=symbol, action=action,
        broker_symbol=broker_symbol)
    if is_dup:
        log_decision(
            symbol, "DUPLICATE-ORDER-BLOCKED",
            f"Duplicate {action} {symbol} refused: {dup_detail}",
            desk=desk, manager=manager)
        _duplicate_alert(cfg, symbol, action, dup_detail)
        from .node_guard import NodeGuardRefused

        raise NodeGuardRefused(
            f"duplicate order blocked: {dup_detail}")
    result = mt5.order_send(request)
    if result is None:
        raise RuntimeError(f"MT5 order_send returned None. MT5 error: {mt5.last_error()}")
    retcode = getattr(result, "retcode", None)
    done = getattr(mt5, "TRADE_RETCODE_DONE", MT5_TRADE_RETCODE_DONE)
    partial_code = getattr(mt5, "TRADE_RETCODE_DONE_PARTIAL",
                           MT5_TRADE_RETCODE_DONE_PARTIAL)
    ticket = getattr(result, "order", None)
    if retcode == partial_code:
        # Phase D: khop mot phan — xac nhan khoi luong/gia that
        # tu vi the tren MT5. Khong xac nhan duoc thi raise (lenh
        # cho giu pending; idempotency + adoption doi chieu sau,
        # khong dat trung).
        readback = _readback_position(mt5, ticket)
        if readback is None or not readback.get("volume"):
            raise RuntimeError(
                f"MT5 partially filled {symbol} {action} "
                f"(retcode={retcode_label(retcode)}, order={ticket}) "
                "but the open position could not be confirmed — "
                "check MT5 before retrying")
        filled_volume = readback["volume"]
        fill_price = readback.get("price") or float(price)
        log_decision(
            symbol, action,
            reason + f" [order {ticket}] PARTIAL FILL: "
            f"{filled_volume:g} of {volume:g} lot @ {fill_price:g}",
            desk=desk, manager=manager)
        return {"status": "SENT", "request": request,
                "order": ticket, "retcode": retcode,
                "margin_check": margin_msg, "partial": True,
                "filled_volume": filled_volume,
                "fill_price": fill_price}
    if retcode != done:
        raise RuntimeError(
            f"MT5 rejected the demo order {symbol} {action}: "
            f"retcode={retcode_label(retcode)}, "
            f"comment={getattr(result, 'comment', '')}"
        )
    # Gia/khoi luong khop that: OrderSendResult.price/volume khi
    # co, khong thi readback vi the; cuoi cung roi ve request.
    filled_volume = getattr(result, "volume", None)
    fill_price = getattr(result, "price", None)
    try:
        filled_volume = float(filled_volume) if filled_volume else None
    except (TypeError, ValueError):
        filled_volume = None
    try:
        fill_price = float(fill_price) if fill_price else None
    except (TypeError, ValueError):
        fill_price = None
    if filled_volume is None or fill_price is None:
        readback = _readback_position(mt5, ticket)
        if readback:
            filled_volume = filled_volume or readback.get("volume")
            fill_price = fill_price or readback.get("price")
    log_decision(symbol, action, reason + f" [order {ticket}]",
                 desk=desk, manager=manager)
    return {"status": "SENT", "request": request,
            "order": ticket, "retcode": retcode,
            "margin_check": margin_msg, "partial": False,
            "filled_volume": filled_volume or float(volume),
            "fill_price": fill_price or float(price)}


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
                   deviation=20, reason_label=None, order_comment=None,
                   node_guard=None):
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
    # Node guard (Phase C): node nhuong khong duoc dong lenh —
    # ke ca dong tat toan rule 104 (node active se dong).
    _node_guard_gate(cfg, node_guard)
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
        "magic": DX10_MAGIC,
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
    # Phase D: DONE_PARTIAL khi dong — doc lai khoi luong con mo
    # va dong tiep phan con lai (toi da 3 lan gui). Van con mo
    # sau 3 lan thi raise ro rang (vi the con X lot) de nguoi goi
    # giu so + bao dong, khong ghi dong ao.
    done_code = getattr(mt5, "TRADE_RETCODE_DONE", 10009)
    partial_code = getattr(mt5, "TRADE_RETCODE_DONE_PARTIAL",
                           MT5_TRADE_RETCODE_DONE_PARTIAL)
    remaining = volume
    attempts = 0
    result = None
    retcode = None
    partial_seen = False
    while attempts < 3:
        attempts += 1
        request = dict(request, volume=remaining)
        result = mt5.order_send(request)
        if result is None:
            raise RuntimeError(
                f"MT5 order_send returned None. MT5 error: "
                f"{mt5.last_error()}")
        retcode = getattr(result, "retcode", None)
        if retcode == done_code:
            remaining = 0.0
            break
        if retcode == partial_code:
            partial_seen = True
            readback = _readback_position(mt5, ticket)
            if readback is None or not readback.get("volume"):
                remaining = 0.0  # khong con vi the mo — da dong het
                break
            remaining = readback["volume"]
            # Gia dong lan tiep theo lay tick moi nhat.
            if callable(tick_fn):
                try:
                    fresh = tick_fn(broker_symbol or symbol)
                    fresh_price = _tick_field(
                        fresh, "bid" if side == "BUY" else "ask") \
                        if fresh is not None else None
                    if fresh_price and fresh_price > 0:
                        price = fresh_price
                        request = dict(request, price=price)
                except Exception:  # noqa: BLE001 — giu gia cu
                    pass
            continue
        comment = getattr(result, "comment", "") or ""
        raise RuntimeError(
            f"MT5 rejected the close of {symbol} ticket {ticket}: "
            f"retcode={retcode_label(retcode)}, comment={comment}")
    if remaining > 0:
        raise RuntimeError(
            f"Close of {symbol} ticket {ticket} partially filled "
            f"after {attempts} attempts: {remaining:g} lot still "
            "open on MT5 — position NOT closed")
    pnl = _realized_pnl(mt5, ticket, position.get("profit"))
    log_decision(
        symbol, "CLOSE",
        f"CLOSE {side} {symbol} {volume:g} lot @ {price} "
        f"(ticket {ticket}) realized P/L {pnl:.2f} USD "
        f"({reason_label or 'portfolio review, rule 99'})"
        + (" [partial fills]" if partial_seen else ""),
        desk=desk, manager=manager)
    return {"status": "CLOSED", "request": request,
            "order": getattr(result, "order", None), "price": price,
            "pnl": pnl, "retcode": retcode, "attempts": attempts,
            "partial": partial_seen}
