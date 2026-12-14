"""Listener Telegram — nhan nut DAT LENH / BO QUA tu khuyen nghi (DEMO).

Chay tren CUNG MAY voi MT5 terminal (may Windows / VPS Windows), vi
dat lenh demo can goi MetaTrader5 local qua execution.place_demo_order.
Khong chay duoc tren may khong co MT5 terminal — luc do moi callback
ord: deu bi tu choi (khong xac minh duoc tai khoan demo / gia).

Luong xu ly 1 callback (ord:<id> / skip:<id>):
  1. Chi chat trong config telegram.chat_id moi co quyen (so sanh dang
     str ca 2 ben, vi config luu chat_id dang chuoi).
  2. skip: mark_cancelled + sua tin goc (bo nut, ghi "Ignored").
  3. ord: resolve lenh cho -> kiem tra lai luc dat lenh theo thu tu:
     kill switch -> tai khoan demo -> ky quy -> do lech entry.
     Dat lenh bang tham so DA LUU (symbol/action/volume/SL/TP), gia
     vao lenh la gia thi truong luc dat (KHONG tinh lai SL/TP/volume).
     Dat xong: mark_placed(ticket), ghi decisions log voi marker
     ORDER-PLACED-VIA-TELEGRAM TRUOC khi sua tin nhan, roi sua tin
     (bo nut, them "ORDER PLACED — ticket #...") + tra loi callback.
  4. Dat lenh that bai (MT5 tu choi / loi): lenh cho GIU NGUYEN
     trang thai pending (khong mark placed/cancelled) de co the
     thu lai trong TTL cua no.

An toan:
- Chi DEMO: tai khoan phai vuot chan check_demo_only cua execution.py.
- Log-first: log_decision ghi truoc khi sua tin nhan Telegram.
- Khong bao gio crash vi 1 update xau hay store hong: moi update
  xu ly trong try/except, ghi loi roi xu ly tiep update sau.
- Chi dung stdlib. Khong ghi token / chat_id / mat khau vao log.

Cac ham Telegram (get_updates / answer_callback_query /
edit_message_text / edit_message_reply_markup) va PendingOrderStore
duoc truyen vao (de test) hoac import lazy luc chay — xem run_listener.
"""
import time

from . import execution, killswitch, portfolio_review
from .data.mt5_feed import (build_symbol_map, resolve_mt5_symbol,
                            resolve_mt5_terminal_path)
from .decisions import log_decision
from .i18n import t, tprint

DEFAULT_MAX_ENTRY_DEVIATION_PCT = 1.0
EMPTY_KEYBOARD = {"inline_keyboard": []}

# Quy tac 102 (v70): get_updates loi — throttle canh bao + backoff.
# get_updates tra None khi loi truyen tai (khac [] cua poll lang le).
# Canh bao dung 1 lan / dot loi (lan 1 + tom tat moi 20 lan lien
# tiep); khoi phuc in 1 dong "reconnected". Nghi sau loi tang gap
# doi tu interval_sec, tran LISTENER_BACKOFF_MAX_SEC giay.
LISTENER_BACKOFF_MAX_SEC = 30
LISTENER_WARN_EVERY_N_FAILURES = 20

# Ly do tu kho lenh cho (pending.py, tieng Viet khong dau — giu nguyen
# ben trong store) dich sang ngon ngu Telegram: chi text nguoi dung
# thay tren Telegram moi doi, logic/store khong doi. place_pending_order
# (core dung chung voi web API) luon tra ly do tieng Anh; chi lop
# hien thi Telegram o day moi dich sang tieng Viet khi cau hinh "vi".
_REASON_EN = {
    "khong tim thay lenh": "Order not found",
    "lenh da het han": "Order expired",
    "lenh da duoc xu ly": "Order already processed",
    "khong tim thay khuyen nghi dong": "Close request not found",
    "khuyen nghi dong da het han": "Close request expired",
    "khuyen nghi dong da duoc xu ly": "Close request already processed",
}

_REASON_VI = {
    "khong tim thay lenh": "Không tìm thấy lệnh",
    "lenh da het han": "Lệnh đã hết hạn",
    "lenh da duoc xu ly": "Lệnh đã được xử lý",
    "Order not found": "Không tìm thấy lệnh",
    "Order expired": "Lệnh đã hết hạn",
    "Order already processed": "Lệnh đã được xử lý",
    "khong tim thay khuyen nghi dong": "Không tìm thấy yêu cầu đóng",
    "khuyen nghi dong da het han": "Yêu cầu đóng đã hết hạn",
    "khuyen nghi dong da duoc xu ly": "Yêu cầu đóng đã được xử lý",
    "Close request not found": "Không tìm thấy yêu cầu đóng",
    "Close request expired": "Yêu cầu đóng đã hết hạn",
    "Close request already processed": "Yêu cầu đóng đã được xử lý",
}

# Ly do tieng Anh (tu place_pending_order) -> khoa i18n de dich sang
# tieng Viet o lop hien thi Telegram. Ly do dong (vd "Symbol ... not
# found on MT5 server ...", loi goc tu MT5) khong co trong bang thi
# giu nguyen tieng Anh.
_LISTENER_REASON_KEYS = {
    "Order placed": "listener.order_placed",
    "No permission": "listener.no_permission",
    "Invalid order": "listener.invalid_order",
    "Order not found": "listener.order_not_found",
    "Order expired": "listener.order_expired",
    "Order already processed": "listener.order_processed",
    "Kill switch is ON": "listener.kill_switch_on",
    "Not a demo account": "listener.not_demo",
    "Insufficient margin": "listener.insufficient_margin",
    "Price moved too far from recommendation": "listener.price_moved",
    "Could not get market price": "listener.no_market_price",
    "Ignored": "listener.ignored",
    "Error reading pending order": "listener.error_reading",
    "Position closed": "listener.position_closed",
    "Position no longer open": "listener.position_gone",
    "Position side changed": "listener.position_side_changed",
    "Could not verify the open position": "listener.position_not_verified",
    "Close request not found": "listener.close_not_found",
    "Close request expired": "listener.close_expired",
    "Close request already processed": "listener.close_processed",
    "Error reading pending close": "listener.error_reading",
}


def _to_telegram_reason(reason, lang="en"):
    """Dich ly do noi bo sang ngon ngu Telegram (mac dinh tieng Anh).

    lang="vi": tra ban tieng Viet co dau; lang khac: ban tieng Anh
    (hanh vi cu — core place_pending_order dung mac dinh nay).
    """
    if lang == "vi":
        return _REASON_VI.get(reason or "", reason or "")
    return _REASON_EN.get(reason or "", reason or "")


def _translate_listener_reason(reason, lang):
    """Dich ly do tieng Anh tu place_pending_order sang ngon ngu hien
    thi (lang "vi" | "en"). Ly do khong biet / dong thi giu nguyen."""
    if lang != "vi":
        return reason or ""
    reason = reason or ""
    key = _LISTENER_REASON_KEYS.get(reason)
    if key:
        return t(key, lang)
    failed_prefix = "Order failed: "
    if reason.startswith(failed_prefix):
        return (t("listener.order_failed_prefix", lang)
                + reason[len(failed_prefix):])
    close_prefix = "Close failed: "
    if reason.startswith(close_prefix):
        return (t("listener.close_failed_prefix", lang)
                + reason[len(close_prefix):])
    return reason


def _telegram_cfg(cfg):
    return (cfg or {}).get("telegram") or {}


def _allowed_chat_id(cfg):
    return str(_telegram_cfg(cfg).get("chat_id") or "")


def _max_deviation_pct(cfg):
    try:
        return float(_telegram_cfg(cfg).get(
            "max_entry_deviation_pct") or DEFAULT_MAX_ENTRY_DEVIATION_PCT)
    except (TypeError, ValueError):
        return DEFAULT_MAX_ENTRY_DEVIATION_PCT


def _latest_price(mt5, symbol, price_fn=None, broker_symbol=None):
    """Gia thi truong moi nhat (bid) — giong MT5Feed.latest_price.

    price_fn (neu co, de test): ham lay gia theo symbol (ten chuan).
    Neu khong, doc truc tiep mt5.symbol_info_tick(broker_symbol neu co,
    khong thi symbol). Tra None neu khong lay duoc gia (nguoi goi tu
    choi lenh thay vi doan gia).
    """
    if price_fn is not None:
        try:
            return float(price_fn(symbol))
        except (TypeError, ValueError):
            return None
    if mt5 is None or not hasattr(mt5, "symbol_info_tick"):
        return None
    try:
        tick = mt5.symbol_info_tick(broker_symbol or symbol)
    except Exception:  # noqa: BLE001 — khong lay duoc tick thi tra None
        return None
    if tick is None:
        return None
    for field in ("bid", "ask"):
        try:
            return float(tick[field])
        except (TypeError, KeyError, IndexError):
            pass
        value = getattr(tick, field, None)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
    return None


def _answer(tg, callback_query_id, text, cfg=None):
    """Tra loi callback (best-effort, khong bao gio raise)."""
    if not callback_query_id:
        return False
    try:
        return bool(tg.answer_callback_query(callback_query_id,
                                             text=text, cfg=cfg))
    except Exception as exc:  # noqa: BLE001 — tra loi loi thi chi ghi log
        tprint("term.listener.answer_error", cfg, exc=exc)
        return False


def _edit_message(tg, chat_id, message_id, text, cfg=None):
    """Sua tin goc + go bo nut (inline_keyboard rong).

    Best-effort, khong bao gio raise. Neu edit_message_text loi thi
    thu edit_message_reply_markup de it nhat go duoc nut.
    """
    if chat_id is None or message_id is None:
        return False
    try:
        return bool(tg.edit_message_text(chat_id, message_id, text,
                                         reply_markup=EMPTY_KEYBOARD,
                                         cfg=cfg))
    except Exception as exc:  # noqa: BLE001 — sua tin loi thi chi ghi log
        tprint("term.listener.edit_text_error", cfg, exc=exc)
    try:
        return bool(tg.edit_message_reply_markup(
            chat_id, message_id, reply_markup=EMPTY_KEYBOARD, cfg=cfg))
    except Exception as exc:  # noqa: BLE001 — go nut loi thi chi ghi log
        tprint("term.listener.edit_markup_error", cfg, exc=exc)
        return False


def _refuse(tg, callback_query_id, chat_id, message_id, orig_text, reason,
            cfg=None):
    """Tu choi lenh: tra loi ly do + sua tin goc (bo nut, ghi ly do)."""
    # Rule 68: Telegram is ALWAYS English — never the web-UI language.
    lang = "en"
    reason_t = _translate_listener_reason(reason, lang)
    _answer(tg, callback_query_id, reason_t, cfg=cfg)
    note = "\n\n" + t("listener.could_not_place", lang, reason=reason_t)
    _edit_message(tg, chat_id, message_id, (orig_text or "") + note,
                  cfg=cfg)


def _resolve_order(tg, store, callback_query_id, chat_id, message_id,
                   orig_text, order_id, cfg=None):
    """Resolve lenh cho. Tra (order, True) neu ok, (None, False) neu
    khong xu ly duoc (da tra loi + sua tin roi)."""
    try:
        order, reason = store.resolve(order_id)
    except Exception as exc:  # noqa: BLE001 — store hong cung khong crash
        tprint("term.listener.resolve_error", cfg, order_id=order_id, exc=exc)
        # Rule 68: Telegram is ALWAYS English.
        lang = "en"
        err = t("listener.error_reading", lang)
        _answer(tg, callback_query_id, err, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n" + err + ".",
                      cfg=cfg)
        return None, False
    if order is None:
        # Rule 68: Telegram is ALWAYS English.
        lang = "en"
        reason = _to_telegram_reason(reason or "khong tim thay lenh", lang)
        _answer(tg, callback_query_id, reason, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.could_not_process", lang, reason=reason),
                      cfg=cfg)
        return None, False
    return order, True


def _handle_skip(tg, store, callback_query_id, chat_id, message_id,
                 orig_text, order_id, order, cfg=None):
    try:
        store.mark_cancelled(order_id)
    except Exception as exc:  # noqa: BLE001 — mark loi thi chi ghi log
        tprint("term.listener.mark_cancelled_error", cfg, order_id=order_id, exc=exc)
    # Rule 68: Telegram is ALWAYS English.
    lang = "en"
    ignored = t("listener.ignored", lang)
    _answer(tg, callback_query_id, ignored, cfg=cfg)
    _edit_message(tg, chat_id, message_id,
                  (orig_text or "") + "\n\n" + ignored + ".", cfg=cfg)


def _ensure_mt5_connected(mt5, cfg=None):
    """Ket noi MT5 terminal neu chua noi (listener chay rieng 1 process).

    Listener KHONG ke thua ket noi cua live: moi process phai tu
    initialize(). Neu chua initialize() thi account_info() tra None
    va moi nut [Place order] deu bi chan "Not a demo account" —
    dung terminal da dang nhap demo cung vay. Ham nay thu
    initialize(path=terminal da quet) roi xuong initialize() thuong.
    Tra True neu terminal_info() doc duoc sau do, False neu khong.
    Best-effort: khong bao gio raise (module gia trong test co the
    khong co initialize/terminal_info — luc do tra False va buoc
    kiem tra demo phia sau tu quyet dinh).
    """
    if mt5 is None:
        return False
    terminal_info = getattr(mt5, "terminal_info", None)
    try:
        if callable(terminal_info) and terminal_info() is not None:
            return True
    except Exception:
        pass
    try:
        path = resolve_mt5_terminal_path(cfg)
    except Exception:
        path = None
    try:
        if path is not None:
            ok = mt5.initialize(path=str(path))
        else:
            ok = mt5.initialize()
    except Exception:
        return False
    if not ok:
        return False
    try:
        return callable(terminal_info) and terminal_info() is not None
    except Exception:
        return True  # initialize() OK — coi nhu da noi


def _guard_refusal(node_guard):
    """(refused, reason): node guard blocks order paths (Phase C)."""
    guard = node_guard
    if guard is None:
        from .node_guard import active_guard

        guard = active_guard()
    if guard is not None and not guard.allows("orders"):
        return True, ("Another DX10 node is active — this node "
                      "must not place orders")
    return False, ""


def _foreign_pending(record, node_guard=None):
    """True when a pending record belongs to another node."""
    owner = (record or {}).get("node_id")
    if not owner:
        return False  # legacy record — treated as ours
    guard = node_guard
    if guard is None:
        from .node_guard import active_guard, current_node_id

        guard = active_guard()
        ours = guard.node_id if guard is not None \
            else current_node_id()
    else:
        ours = guard.node_id
    return str(owner) != str(ours)


def place_pending_order(cfg, mt5, store, order_id, kill_switch_path=None,
                        price_fn=None, node_guard=None):
    """Dat 1 lenh cho — phan loai (core) khong phu thuoc Telegram.

    Dung chung cho nut Telegram (listener._handle_place) va API web
    (webapi POST /api/pending/{id}/place): resolve lenh cho roi kiem
    tra lai theo thu tu kill switch -> tai khoan demo -> gia thi
    truong -> ky quy -> do lech entry, sau do dat lenh bang tham so
    DA LUU (gia vao lenh la gia thi truong luc dat, KHONG tinh lai
    SL/TP/volume). Dat xong: mark_placed + ghi decisions log.

    Tra dict {"ok", "ticket", "reason", "kind"}:
      kind "placed"  — dat xong, ticket la so lenh MT5.
      kind "refused" — bi chan o 1 buoc kiem tra (kill switch, demo,
        gia, ky quy, do lech); lenh cho GIU NGUYEN pending.
      kind "failed"  — MT5 tu choi / loi khi dat (them khoa "error"
        la thong bao loi goc); lenh cho GIU NGUYEN pending de thu lai.
      kind "not_found" — resolve that bai (khong co / het han / da xu
        ly); reason la ly do (tieng Anh).
      kind "error"   — store hong, khong doc duoc lenh.
    """
    try:
        order, reason = store.resolve(order_id)
    except Exception as exc:  # noqa: BLE001 — store hong cung khong crash
        tprint("term.listener.resolve_error", cfg, order_id=order_id, exc=exc)
        return {"ok": False, "ticket": None,
                "reason": "Error reading pending order", "kind": "error"}
    if order is None:
        return {"ok": False, "ticket": None,
                "reason": _to_telegram_reason(reason or "khong tim thay lenh"),
                "kind": "not_found"}
    # Node guard (Phase C): lenh cho cua node khac khong bao gio
    # duoc dat o node nay — het han no va tu choi. Node dang
    # nhuong cung tu choi moi lenh dat.
    if _foreign_pending(order, node_guard):
        try:
            store.expire(order_id)
        except Exception:  # noqa: BLE001 — het han loi thi van tu choi
            pass
        log_decision(order.get("symbol") or "?", "FOREIGN-PENDING-EXPIRED",
                     f"Pending order {order_id} belongs to node "
                     f"{order.get('node_id')} — expired without "
                     "placing (node switch safety)",
                     desk=order.get("desk") or "DEMO",
                     manager=order.get("manager") or "")
        return {"ok": False, "ticket": None,
                "reason": "Pending order belongs to another DX10 node",
                "kind": "refused"}
    refused, guard_reason = _guard_refusal(node_guard)
    if refused:
        return {"ok": False, "ticket": None, "reason": guard_reason,
                "kind": "refused"}
    symbol = order.get("symbol")
    action = order.get("action")
    desk = order.get("desk") or "DEMO"
    manager = order.get("manager") or ""
    # 1. Kill switch.
    try:
        engaged = killswitch.is_engaged(kill_switch_path)
    except Exception as exc:  # noqa: BLE001 — doc kill switch loi thi chan
        tprint("term.listener.kill_switch_error", cfg, exc=exc)
        engaged = True
    if engaged:
        return {"ok": False, "ticket": None, "reason": "Kill switch is ON",
                "kind": "refused"}
    # 2. Tai khoan demo (lay account_info 1 lan, dung chung cho ca
    #    chan demo-only, margin check va place_demo_order). Listener
    #    chay rieng 1 process nen phai tu initialize() MT5 truoc —
    #    neu khong account_info() tra None va nut nao cung bi chan.
    _ensure_mt5_connected(mt5, cfg)
    account_info = None
    server = None
    if mt5 is not None and hasattr(mt5, "account_info"):
        try:
            account_info = mt5.account_info()
            server = getattr(account_info, "server", None)
        except Exception as exc:  # noqa: BLE001 — khong doc duoc thi chan
            tprint("term.listener.account_info_error", cfg, exc=exc)
            account_info = None
    try:
        execution.check_demo_only(cfg, mt5, account_info, server)
    except Exception as exc:  # noqa: BLE001 — ghi ro ly do that, dung nuot
        tprint("term.listener.demo_check_failed", cfg, exc=exc)
        if account_info is None:
            reason = ("Not a demo account: MT5 terminal not connected "
                      "(no account info — open the terminal and log into "
                      "the demo account)")
        else:
            reason = "Not a demo account"
        return {"ok": False, "ticket": None,
                "reason": reason, "kind": "refused"}
    # 2c. AutoTrading bat chua (muc 70): nut "Algo Trading" tren
    #    terminal TAT thi MT5 tu choi moi lenh qua API voi retcode
    #    10027. Chan som voi ly do ro rang thay vi de order_send
    #    that bai moi biet. Best-effort: terminal gia / terminal_info
    #    khong co trade_allowed thi bo qua.
    try:
        _terminal_info = getattr(mt5, "terminal_info", None)
        _trade_allowed = None
        if callable(_terminal_info):
            _trade_allowed = getattr(_terminal_info(), "trade_allowed",
                                     None)
        if _trade_allowed is False:
            return {"ok": False, "ticket": None,
                    "reason": ("AutoTrading is disabled in the MT5 "
                               "terminal — turn on Algo Trading "
                               "(Tools → Options → Expert Advisors → "
                               "Allow automated trading)"),
                    "kind": "refused"}
    except Exception:  # noqa: BLE001 — khong doc duoc thi khong chan
        pass
    # 2b. Ten tren broker (vd 'EURUSDm' tren server Trial): giai quyet
    # truoc khi lay gia / kiem tra ky quy / dat lenh. Server uu tien
    # config mt5.server, roi xuong server tai khoan dang dang nhap;
    # suffix tu config mt5.symbol_suffix (mac dinh "auto" — suy ra
    # tu ten server). Khong co ten nao thi tu choi, lenh cho giu
    # nguyen pending.
    mt5_cfg = (cfg or {}).get("mt5") or {}
    resolve_server = mt5_cfg.get("server") or server
    suffix = mt5_cfg.get("symbol_suffix", "auto")
    broker_symbol = symbol
    if mt5 is not None:
        try:
            resolved = build_symbol_map(
                mt5, [symbol], resolve_server, suffix).get(symbol)
        except Exception as exc:  # noqa: BLE001 — khong giai quyet duoc
            tprint("term.listener.symbol_map_error", cfg, exc=exc)
            resolved = None
        if resolved is None:
            tried = resolve_mt5_symbol(symbol, resolve_server, suffix)
            tried_txt = (f"{tried!r} and {symbol!r}" if tried != symbol
                         else f"{tried!r}")
            return {"ok": False, "ticket": None,
                    "reason": f"Symbol {symbol} not found on MT5 server "
                              f"{resolve_server!r} (tried {tried_txt})",
                    "kind": "refused"}
        broker_symbol = resolved
    # 3. Gia thi truong luc dat (dung cho ca margin check, do lech
    #    entry va gia vao lenh).
    price = _latest_price(mt5, symbol, price_fn, broker_symbol=broker_symbol)
    if price is None:
        return {"ok": False, "ticket": None,
                "reason": "Could not get market price", "kind": "refused"}
    # 4. Ky quy (helper cua execution.py).
    try:
        margin_ok, _margin_msg = execution.check_margin(
            mt5, symbol, order.get("volume"), price, account_info,
            broker_symbol=broker_symbol)
    except Exception as exc:  # noqa: BLE001 — kiem tra loi thi chan
        tprint("term.listener.check_margin_error", cfg, exc=exc)
        margin_ok = False
    if not margin_ok:
        return {"ok": False, "ticket": None,
                "reason": "Insufficient margin", "kind": "refused"}
    # 5. Do lech entry so voi khuyen nghi.
    try:
        entry = float(order.get("entry"))
    except (TypeError, ValueError):
        entry = 0.0
    if entry:
        deviation = abs(price - entry) / abs(entry) * 100.0
        if deviation > _max_deviation_pct(cfg):
            return {"ok": False, "ticket": None,
                    "reason": "Price moved too far from recommendation",
                    "kind": "refused"}
    # 5b. Idempotency (Phase C): DX10 vua mo lenh cung
    # symbol+huong trong 20 phut (node kia / tap trung) thi tu
    # choi — execution con chan them 1 lop truoc order_send.
    try:
        is_dup, dup_detail = execution.check_duplicate_order(
            mt5, symbol=symbol, action=action,
            broker_symbol=broker_symbol)
    except Exception:  # noqa: BLE001 — kiem tra loi thi de execution quyet
        is_dup, dup_detail = False, ""
    if is_dup:
        log_decision(symbol, "DUPLICATE-ORDER-BLOCKED",
                     f"Telegram ord:{order_id} refused: {dup_detail}",
                     desk=desk, manager=manager)
        return {"ok": False, "ticket": None,
                "reason": "Duplicate order blocked (recent DX10 "
                          "entry for this symbol+direction)",
                "kind": "refused"}
    # Dat lenh bang tham so DA LUU (khong tinh lai SL/TP/volume);
    # gia vao lenh la gia thi truong luc dat.
    try:
        result = execution.place_demo_order(
            mt5, symbol=symbol, action=action,
            volume=order.get("volume"), price=price,
            sl=order.get("sl"), tp=order.get("tp"),
            desk=desk, manager=manager, cfg=cfg,
            account_info=account_info, server=server,
            broker_symbol=broker_symbol, node_guard=node_guard)
    except Exception as exc:
        # Dat that bai: GIU NGUYEN pending de thu lai trong TTL.
        tprint("term.listener.place_order_error", cfg, order_id=order_id, exc=exc)
        return {"ok": False, "ticket": None,
                "reason": f"Order failed: {exc}", "kind": "failed",
                "error": str(exc)}
    if result.get("observe"):
        # Observe mode: place_demo_order da chan order_send —
        # khong co lenh that nao de danh dau placed (Phase D:
        # chan duong webapi tap trong observe ghi placed ao).
        return {"ok": False, "ticket": None,
                "reason": "Observe mode — orders are not armed "
                          "on this node",
                "kind": "refused"}
    ticket = result.get("order")
    try:
        store.mark_placed(order_id, ticket)
    except Exception as exc:  # noqa: BLE001 — lenh da dat, chi ghi log
        tprint("term.listener.mark_placed_error", cfg, order_id=order_id, exc=exc)
    # Phase D: ghi vi the vua khop vao so local ngay (ticket, gia/
    # khoi luong that, entry_bar_time) de reconcile/review/
    # idempotency thay vi the trong cung tien trinh; ghi so loi
    # thi adoption lan khoi dong sau dung lai tu MT5.
    try:
        from .adoption import record_fill_in_book

        record_fill_in_book(order, result, fill_price=price)
    except Exception as exc:  # noqa: BLE001 — lenh da dat that
        tprint("term.listener.mark_placed_error", cfg,
               order_id=order_id, exc=exc)
    # Log-first: ghi decisions log TRUOC khi sua tin nhan Telegram.
    log_decision(symbol, "ORDER-PLACED-VIA-TELEGRAM",
                 f"Telegram ord:{order_id} ticket {ticket} — DEMO {action} "
                 f"{symbol} {order.get('volume')} lot @ {price} "
                 f"(SL {order.get('sl')}, TP {order.get('tp')})",
                 desk=desk, manager=manager)
    return {"ok": True, "ticket": ticket, "reason": "Order placed",
            "kind": "placed"}


def _lookup_open_position(mt5, ticket):
    """Tra cuu vi the dang mo theo ticket tren MT5 (muc 99).

    Tra (position_dict | None, verified): verified=False khi khong
    doc duoc MT5 (khong co positions_get / goi loi / vi the khong
    chuan hoa duoc) — nguoi goi TU CHOI thay vi doan; verified=True
    + position None nghia la vi the da dong / bien mat khoi MT5.
    """
    if mt5 is None:
        return None, False
    get = getattr(mt5, "positions_get", None)
    if not callable(get):
        return None, False
    try:
        raws = get(ticket=ticket)
    except TypeError:
        try:
            raws = [raw for raw in (get() or [])
                    if portfolio_review._field(raw, "ticket") == ticket]
        except Exception:  # noqa: BLE001 — khong xac minh duoc
            return None, False
    except Exception:  # noqa: BLE001 — khong xac minh duoc
        return None, False
    if not raws:
        return None, True
    pos = portfolio_review.normalize_position(raws[0])
    if pos is None:
        return None, False
    return pos, True


def close_pending_position(cfg, mt5, store, close_id,
                           kill_switch_path=None, node_guard=None):
    """Dong 1 vi the theo khuyen nghi dong som (muc 99) — phan loai.

    Kiem tra lai khi Phu bam [Close now] (cls:<id>): resolve khuyen
    nghi dong -> kill switch -> cong tai khoan (execution.account_
    gate) -> vi the CON MO dung ticket + dung huong -> dong bang
    execution.close_position (deal nguoc huong, toan bo volume).
    Khuyen nghi dong duoc danh dau da dung (mark_used) o MOI duong
    ket thuc; chi resolve that bai (not_found / error) la khong co
    gi de danh dau.

    Tra {"ok", "ticket", "reason", "kind"} (+ "price"/"pnl" khi dong
    xong, "error" khi MT5 tu choi):
      kind "closed"   — da dong, ticket la ticket vi the.
      kind "gone"     — vi the da dong tu truoc / khong con tren MT5.
      kind "refused"  — kill switch, cong tai khoan, huong da doi,
        hoac khong xac minh duoc vi the.
      kind "failed"   — MT5 tu choi dong (reason chua text retcode).
      kind "not_found" / "error" — resolve that bai / store hong.
    """
    try:
        record, reason = store.resolve(close_id)
    except Exception as exc:  # noqa: BLE001 — store hong cung khong crash
        tprint("term.listener.resolve_error", cfg, order_id=close_id, exc=exc)
        return {"ok": False, "ticket": None,
                "reason": "Error reading pending close", "kind": "error"}
    if record is None:
        return {"ok": False, "ticket": None,
                "reason": _to_telegram_reason(
                    reason or "khong tim thay khuyen nghi dong"),
                "kind": "not_found"}
    ticket = record.get("ticket")
    symbol = record.get("symbol")
    side = record.get("side")
    desk = record.get("desk") or "DEMO"
    manager = record.get("manager") or ""

    def _finish(status, result):
        try:
            store.mark_used(close_id, status)
        except Exception as exc:  # noqa: BLE001 — chi ghi log
            tprint("term.listener.mark_cancelled_error", cfg,
                   order_id=close_id, exc=exc)
        return result

    # Node guard (Phase C): khuyen nghi dong cua node khac khong
    # bao gio duoc thuc thi o node nay; node nhuong cung tu choi.
    if _foreign_pending(record, node_guard):
        log_decision(symbol or "?", "FOREIGN-PENDING-EXPIRED",
                     f"Pending close {close_id} belongs to node "
                     f"{record.get('node_id')} — expired without "
                     "closing (node switch safety)",
                     desk=desk, manager=manager)
        return _finish("expired", {
            "ok": False, "ticket": ticket,
            "reason": "Pending order belongs to another DX10 node",
            "kind": "refused"})
    refused, guard_reason = _guard_refusal(node_guard)
    if refused:
        return _finish("refused", {"ok": False, "ticket": ticket,
                                   "reason": guard_reason,
                                   "kind": "refused"})

    # 1. Kill switch.
    try:
        engaged = killswitch.is_engaged(kill_switch_path)
    except Exception as exc:  # noqa: BLE001 — doc loi thi chan
        tprint("term.listener.kill_switch_error", cfg, exc=exc)
        engaged = True
    if engaged:
        return _finish("refused", {"ok": False, "ticket": ticket,
                                   "reason": "Kill switch is ON",
                                   "kind": "refused"})
    # 2. Cong tai khoan (account_gate: demo, hoac profile duoc phep
    #    non-demo — FTMO; chap nhan qua co thi canh bao nhu luong mo).
    _ensure_mt5_connected(mt5, cfg)
    account_info = None
    server = None
    if mt5 is not None and hasattr(mt5, "account_info"):
        try:
            account_info = mt5.account_info()
            server = getattr(account_info, "server", None)
        except Exception as exc:  # noqa: BLE001 — khong doc duoc thi chan
            tprint("term.listener.account_info_error", cfg, exc=exc)
            account_info = None
    try:
        allowed, via_flag = execution.account_gate(
            cfg, mt5, account_info, server)
    except Exception as exc:  # noqa: BLE001 — kiem tra loi thi chan
        tprint("term.listener.demo_check_failed", cfg, exc=exc)
        allowed, via_flag = False, False
    if not allowed:
        return _finish("refused", {"ok": False, "ticket": ticket,
                                   "reason": "Not a demo account",
                                   "kind": "refused"})
    if via_flag:
        try:
            execution.warn_non_demo_accepted(cfg, account_info, server)
        except Exception:  # noqa: BLE001 — canh bao best-effort
            pass
    # 2b. Ten tren broker (de khop symbol vi the + dong dung symbol).
    mt5_cfg = (cfg or {}).get("mt5") or {}
    resolve_server = mt5_cfg.get("server") or server
    suffix = mt5_cfg.get("symbol_suffix", "auto")
    broker_symbol = symbol
    if mt5 is not None:
        try:
            resolved = build_symbol_map(
                mt5, [symbol], resolve_server, suffix).get(symbol)
        except Exception as exc:  # noqa: BLE001 — roi xuong ten chuan
            tprint("term.listener.symbol_map_error", cfg, exc=exc)
            resolved = None
        if resolved is not None:
            broker_symbol = resolved
    # 3. Vi the con mo dung ticket + dung huong khong?
    pos, verified = _lookup_open_position(mt5, ticket)
    if not verified:
        return _finish("refused", {
            "ok": False, "ticket": ticket,
            "reason": "Could not verify the open position",
            "kind": "refused"})
    if pos is None:
        log_decision(symbol, "PORTFOLIO-CLOSE",
                     f"Telegram cls:{close_id} ticket {ticket} — "
                     f"position already closed or gone, nothing to "
                     f"close",
                     desk=desk, manager=manager)
        return _finish("gone", {"ok": False, "ticket": ticket,
                                "reason": "Position no longer open",
                                "kind": "gone"})
    if (pos.get("side") != side or (pos.get("symbol") and
            pos["symbol"] not in (symbol, broker_symbol))):
        return _finish("refused", {"ok": False, "ticket": ticket,
                                   "reason": "Position side changed",
                                   "kind": "refused"})
    # 4. Dong vi the (deal nguoc huong, toan bo volume).
    try:
        result = execution.close_position(
            mt5, symbol=symbol, position=pos, desk=desk, manager=manager,
            cfg=cfg, account_info=account_info, server=server,
            broker_symbol=broker_symbol, node_guard=node_guard)
    except Exception as exc:
        tprint("term.listener.place_order_error", cfg, order_id=close_id,
               exc=exc)
        return _finish("failed", {"ok": False, "ticket": ticket,
                                  "reason": f"Close failed: {exc}",
                                  "kind": "failed", "error": str(exc)})
    pnl = result.get("pnl")
    try:
        store.mark_used(close_id, "closed",
                        close_price=result.get("price"), pnl=pnl)
    except Exception as exc:  # noqa: BLE001 — da dong, chi ghi log
        tprint("term.listener.mark_placed_error", cfg, order_id=close_id,
               exc=exc)
    pnl_txt = f"{pnl:.2f}" if isinstance(pnl, (int, float)) else str(pnl)
    log_decision(symbol, "PORTFOLIO-CLOSED-VIA-TELEGRAM",
                 f"Telegram cls:{close_id} ticket {ticket} — closed "
                 f"{side} {symbol} {record.get('volume')} lot @ "
                 f"{result.get('price')} (realized P/L {pnl_txt} USD)",
                 desk=desk, manager=manager)
    return {"ok": True, "ticket": ticket, "reason": "Position closed",
            "kind": "closed", "price": result.get("price"), "pnl": pnl}


def _resolve_close(tg, store, callback_query_id, chat_id, message_id,
                   orig_text, close_id, cfg=None):
    """Resolve khuyen nghi dong — nhu _resolve_order nhung dung thong
    diep dong som (muc 99). Tra (record, True) / (None, False)."""
    try:
        record, reason = store.resolve(close_id)
    except Exception as exc:  # noqa: BLE001 — store hong cung khong crash
        tprint("term.listener.resolve_error", cfg, order_id=close_id, exc=exc)
        # Rule 68: Telegram is ALWAYS English.
        lang = "en"
        err = t("listener.error_reading", lang)
        _answer(tg, callback_query_id, err, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n" + err + ".",
                      cfg=cfg)
        return None, False
    if record is None:
        # Rule 68: Telegram is ALWAYS English.
        lang = "en"
        reason = _to_telegram_reason(
            reason or "khong tim thay khuyen nghi dong", lang)
        _answer(tg, callback_query_id, reason, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.could_not_process_close", lang,
                          reason=reason),
                      cfg=cfg)
        return None, False
    return record, True


def _handle_keep(tg, store, callback_query_id, chat_id, message_id,
                 orig_text, close_id, record, cfg=None):
    """Nut [Keep holding] (keep:<id>, muc 99): tieu thu khuyen nghi
    dong + ghi nho tap ly do da tu choi vao state review (live khong
    nhac lai CUNG tap ly do; tap ly do doi thi nhac lai)."""
    try:
        store.mark_used(close_id, "kept")
    except Exception as exc:  # noqa: BLE001 — chi ghi log
        tprint("term.listener.mark_cancelled_error", cfg,
               order_id=close_id, exc=exc)
    ticket = record.get("ticket")
    try:
        state = portfolio_review.load_review_state()
        entry = state.get(str(ticket)) or {}
        entry["declined_reasons"] = sorted(record.get("reasons") or [])
        state[str(ticket)] = entry
        portfolio_review.save_review_state(state)
    except Exception as exc:  # noqa: BLE001 — ghi nho loi thi chi log
        tprint("term.listener.mark_cancelled_error", cfg,
               order_id=close_id, exc=exc)
    log_decision(record.get("symbol"), "PORTFOLIO-KEEP",
                 f"Telegram keep:{close_id} ticket {ticket} — position "
                 f"kept open by user choice",
                 desk=record.get("desk") or "DEMO",
                 manager=record.get("manager") or "")
    # Rule 68: Telegram is ALWAYS English.
    lang = "en"
    kept = t("listener.position_kept", lang)
    _answer(tg, callback_query_id, kept, cfg=cfg)
    _edit_message(tg, chat_id, message_id,
                  (orig_text or "") + "\n\n" + kept + ".", cfg=cfg)


def _handle_close(tg, cfg, mt5, store, callback_query_id, chat_id,
                  message_id, orig_text, close_id,
                  kill_switch_path=None, node_guard=None):
    """Dong vi the cls: — goi core close_pending_position roi tra
    loi Telegram theo ket qua (dong xong / da dong tu truoc / tu
    choi / MT5 tu choi kem text retcode)."""
    result = close_pending_position(
        cfg, mt5, store, close_id, kill_switch_path=kill_switch_path,
        node_guard=node_guard)
    kind = result.get("kind")
    reason = result.get("reason") or ""
    # Rule 68: Telegram is ALWAYS English.
    lang = "en"
    reason_t = _translate_listener_reason(reason, lang)
    if kind == "closed":
        pnl = result.get("pnl")
        pnl_txt = (f"{pnl:+.2f}" if isinstance(pnl, (int, float))
                   else "?")
        _edit_message(tg, chat_id, message_id,
                      t("listener.position_closed_heading", lang,
                        ticket=result.get("ticket"))
                      + f"\n{orig_text or ''}"
                      + f"\n\nClosed @ {result.get('price')} — "
                        f"realized P/L {pnl_txt} USD.",
                      cfg=cfg)
        _answer(tg, callback_query_id,
                t("listener.position_closed", lang), cfg=cfg)
        return
    if kind == "gone":
        _answer(tg, callback_query_id,
                t("listener.position_gone", lang), cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.position_gone_note", lang),
                      cfg=cfg)
        return
    if kind == "not_found":
        _answer(tg, callback_query_id, reason_t, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.could_not_process_close", lang,
                          reason=reason_t),
                      cfg=cfg)
        return
    if kind == "error":
        _answer(tg, callback_query_id, reason_t, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n" + reason_t + ".",
                      cfg=cfg)
        return
    if kind == "failed":
        _answer(tg, callback_query_id, reason_t[:180], cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.could_not_close", lang,
                          reason=result.get("error") or reason_t),
                      cfg=cfg)
        return
    # refused
    _answer(tg, callback_query_id, reason_t, cfg=cfg)
    _edit_message(tg, chat_id, message_id,
                  (orig_text or "") + "\n\n"
                  + t("listener.could_not_close", lang, reason=reason_t),
                  cfg=cfg)


def _handle_place(tg, cfg, mt5, store, callback_query_id, chat_id,
                  message_id, orig_text, order_id, order,
                  kill_switch_path=None, price_fn=None, node_guard=None):
    """Dat lenh ord: — goi core place_pending_order roi tra loi Telegram
    theo ket qua (giong hanh vi cu: tu choi / loi / dat xong)."""
    result = place_pending_order(
        cfg, mt5, store, order_id, kill_switch_path=kill_switch_path,
        price_fn=price_fn, node_guard=node_guard)
    kind = result.get("kind")
    reason = result.get("reason") or ""
    # Rule 68: Telegram is ALWAYS English.
    lang = "en"
    reason_t = _translate_listener_reason(reason, lang)
    if kind == "placed":
        _edit_message(tg, chat_id, message_id,
                      t("listener.order_placed_heading", lang,
                        ticket=result.get('ticket'))
                      + f"\n{orig_text or ''}",
                      cfg=cfg)
        _answer(tg, callback_query_id, t("listener.order_placed", lang),
                cfg=cfg)
        return
    if kind == "not_found":
        _answer(tg, callback_query_id, reason_t, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.could_not_process", lang,
                          reason=reason_t),
                      cfg=cfg)
        return
    if kind == "error":
        _answer(tg, callback_query_id, reason_t, cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n" + reason_t + ".",
                      cfg=cfg)
        return
    if kind == "failed":
        _answer(tg, callback_query_id, reason_t[:180], cfg=cfg)
        _edit_message(tg, chat_id, message_id,
                      (orig_text or "") + "\n\n"
                      + t("listener.could_not_place", lang,
                          reason=result.get('error') or reason_t),
                      cfg=cfg)
        return
    _refuse(tg, callback_query_id, chat_id, message_id, orig_text,
            reason, cfg=cfg)


def _handle_callback(tg, cfg, mt5, store, update,
                     kill_switch_path=None, price_fn=None,
                     close_store=None, node_guard=None):
    """Xu ly 1 update co callback_query. Khong raise."""
    cb = update.get("callback_query") or {}
    callback_query_id = cb.get("id")
    message = cb.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    message_id = message.get("message_id")
    orig_text = message.get("text") or ""
    # Chi chat trong config moi co quyen.
    allowed = _allowed_chat_id(cfg)
    if not allowed or str(chat_id) != allowed:
        _answer(tg, callback_query_id,
                t("listener.no_permission", "en"), cfg=cfg)
        tprint("term.listener.unauthorized_callback", cfg, chat_id=chat_id)
        return
    data = cb.get("data") or ""
    # Khuyen nghi dong som (muc 99): cls:<id> / keep:<id> — store
    # rieng (pending-closes.json), cung cong uy quyen chat o tren.
    if data.startswith("cls:") or data.startswith("keep:"):
        close_kind = "cls" if data.startswith("cls:") else "keep"
        close_id = data.split(":", 1)[1]
        if not close_id:
            _answer(tg, callback_query_id,
                    t("listener.invalid_order", "en"), cfg=cfg)
            return
        closes = close_store
        if closes is None:
            closes = portfolio_review.PendingCloseStore()
        record, ok = _resolve_close(tg, closes, callback_query_id,
                                    chat_id, message_id, orig_text,
                                    close_id, cfg=cfg)
        if not ok:
            return
        if close_kind == "keep":
            _handle_keep(tg, closes, callback_query_id, chat_id,
                         message_id, orig_text, close_id, record,
                         cfg=cfg)
        else:
            _handle_close(tg, cfg, mt5, closes, callback_query_id,
                          chat_id, message_id, orig_text, close_id,
                          kill_switch_path=kill_switch_path,
                          node_guard=node_guard)
        return
    if data.startswith("ord:"):
        kind, order_id = "ord", data[len("ord:"):]
    elif data.startswith("skip:"):
        kind, order_id = "skip", data[len("skip:"):]
    else:
        _answer(tg, callback_query_id,
                t("listener.invalid_order", "en"), cfg=cfg)
        return
    if not order_id:
        _answer(tg, callback_query_id,
                t("listener.invalid_order", "en"), cfg=cfg)
        return
    order, ok = _resolve_order(tg, store, callback_query_id, chat_id,
                               message_id, orig_text, order_id, cfg=cfg)
    if not ok:
        return
    if kind == "skip":
        _handle_skip(tg, store, callback_query_id, chat_id, message_id,
                     orig_text, order_id, order, cfg=cfg)
        return
    _handle_place(tg, cfg, mt5, store, callback_query_id, chat_id,
                  message_id, orig_text, order_id, order,
                  kill_switch_path=kill_switch_path, price_fn=price_fn,
                  node_guard=node_guard)


def _handle_update(tg, cfg, mt5, store, update,
                   kill_switch_path=None, price_fn=None,
                   close_store=None, node_guard=None):
    """Xu ly 1 update: chi callback_query moi xu ly, con lai bo qua.
    Khong raise — moi loi deu ghi log roi tra ve."""
    if not isinstance(update, dict):
        tprint("term.listener.bad_update", cfg, update=update)
        return
    if "callback_query" not in update:
        return  # update thuong (tin nhan, ...) — bo qua lang le
    _handle_callback(tg, cfg, mt5, store, update,
                     kill_switch_path=kill_switch_path, price_fn=price_fn,
                     close_store=close_store, node_guard=node_guard)


def run_listener(cfg, telegram=None, mt5_module=None, pending_store=None,
                 once=False, interval_sec=5, kill_switch_path=None,
                 price_fn=None, close_store=None, node_guard=None,
                 guard_wait_max_s=None):
    """Chay listener Telegram: long-poll get_updates, xu ly nut bam.

    Parameters
    ----------
    cfg : dict config (can telegram.chat_id, telegram.max_entry_deviation_pct).
    telegram : module/object co get_updates(offset, timeout, cfg) /
        answer_callback_query(id, text, cfg) / edit_message_text(chat_id,
        message_id, text, reply_markup, cfg) /
        edit_message_reply_markup(chat_id, message_id, reply_markup, cfg)
        — neu None thi import diamondx10.telegram (phai co cac ham nay).
        cfg duoc truyen xuong de telegram.py giai quyet dung ten bien
        moi truong token (config telegram.bot_token_env).
    mt5_module : module MetaTrader5 (that hoac gia) — neu None thi thu
        load that qua data.mt5_feed.load_mt5(); load khong duoc thi
        chay tiep voi mt5=None (moi ord: deu bi tu choi vi khong
        xac minh duoc demo/gia).
    pending_store : PendingOrderStore (that hoac gia) — neu None thi
        tao PendingOrderStore() mac dinh.
    close_store : PendingCloseStore (muc 99, khuyen nghi dong som) —
        neu None thi tao PendingCloseStore() mac dinh; xu ly callback
        cls:<id> / keep:<id> song song voi ord:/skip:.
    once : True thi chi xu ly dung 1 batch (1 lan goi get_updates)
        roi tra ve; False thi lap den khi Ctrl+C.
    interval_sec : nghi giua cac vong long-poll (mac dinh 5).
    get_updates loi (tra None, khac [] cua poll lang le — muc 102):
    canh bao dung 1 lan / dot loi (lan 1 + tom tat moi 20 lan lien
    tiep), nghi sau loi tang gap doi tu interval_sec (tran 30 giay),
    khoi phuc in 1 dong; che do once thi tra 1 ngay sau canh bao.
    kill_switch_path : duong dan file kill-switch.json (mac dinh file
        that); truyen duong dan tam de test.
    price_fn : ham lay gia theo symbol (mac dinh doc
        mt5.symbol_info_tick); chi dung de test.

    Tra 0 khi dung sach (once xong / Ctrl+C), 1 khi get_updates loi
    o che do once. Khong bao gio crash vi 1 update xau.

    Observe mode (Android parity Phase B): TU CHOI poll — node chua
    kiem chung khong duoc la getUpdates consumer cua bot va khong
    nut bam nao duoc xu ly o day. Tra 1 ngay, ghi decisions log.
    (execution.place_demo_order/close_position cung chan order_send
    o observe — day la lop phong thu thu hai.)
    """
    from .observe import log_would_be, observe_enabled

    if observe_enabled(cfg):
        log_would_be(
            "LISTENER", "OBSERVE-LISTENER-REFUSED",
            "Telegram listener refused to start in observe mode: "
            "no getUpdates polling, no tap handling on the "
            "unverified node [observe]",
            desk="LIVE", manager="")
        return 1
    # Node guard (Phase C): listener la PARTICIPANT — khong
    # claim/release, chi poll khi heartbeat la cua node minh.
    # Node kia dang active -> cho + kiem tra lai (once -> tra 1).
    if node_guard is None:
        from .node_guard import build_node_guard

        node_guard = build_node_guard(
            cfg, primary=False, kill_switch_path=kill_switch_path)
    if node_guard is not None:
        from .node_guard import set_active_guard, wait_for_active

        set_active_guard(node_guard)
        decision = node_guard.startup()
        if decision["role"] != "active":
            log_decision(
                "LISTENER", "NODE-GUARD-LISTENER-WAITING",
                f"Listener not polling: node {node_guard.node_id} "
                f"is {decision['role']} ({decision['reason']}).",
                desk="LIVE", manager="")
            if once:
                return 1
            wait_for_active(node_guard, max_wait_s=guard_wait_max_s)
            if node_guard.role != "active":
                return 1
    tg = telegram
    if tg is None:
        from . import telegram as telegram_mod
        tg = telegram_mod
    for name in ("get_updates", "answer_callback_query",
                 "edit_message_text"):
        if not hasattr(tg, name):
            raise RuntimeError(
                f"telegram module chua co ham {name} — can ban cap nhat "
                "cua telegram.py (get_updates / answer_callback_query / "
                "edit_message_text / edit_message_reply_markup).")
    store = pending_store
    if store is None:
        from .pending import PendingOrderStore
        store = PendingOrderStore()
    closes = close_store
    if closes is None:
        closes = portfolio_review.PendingCloseStore()
    mt5 = mt5_module
    if mt5 is None:
        try:
            from .data.mt5_feed import load_mt5
            mt5 = load_mt5()
        except Exception as exc:  # noqa: BLE001 — chay tiep, ord: se bi chan
            tprint("term.listener.mt5_load_warn", cfg, exc=exc)
            mt5 = None
    if mt5 is not None and not _ensure_mt5_connected(mt5, cfg):
        tprint("term.listener.mt5_not_connected", cfg)
    if mt5 is not None:
        try:
            _ti = getattr(mt5, "terminal_info", None)
            if callable(_ti) and getattr(_ti(), "trade_allowed",
                                         None) is False:
                tprint("term.listener.autotrading_off", cfg)
        except Exception:  # noqa: BLE001 — canh bao best-effort
            pass
    offset = None
    failures = 0  # so lan get_updates loi LIEN TIEP (muc 102)
    conflicts = 0  # so lan 409 lien tiep (Phase C)
    try:
        while True:
            # Node guard (Phase C): lam moi heartbeat (throttle
            # 60s); bi nhuong giua chung -> dung poll, cho claim.
            if node_guard is not None:
                decision = node_guard.refresh()
                if decision["role"] != "active":
                    log_decision(
                        "LISTENER", "NODE-GUARD-LISTENER-YIELDED",
                        f"Listener stopped polling: node "
                        f"{node_guard.node_id} is "
                        f"{decision['role']} ({decision['reason']}).",
                        desk="LIVE", manager="")
                    if once:
                        return 1
                    from .node_guard import wait_for_active

                    wait_for_active(
                        node_guard, max_wait_s=guard_wait_max_s)
                    if node_guard.role != "active":
                        return 1
                    failures = 0
                    conflicts = 0
            updates = None
            error = None
            error_kind = None
            try:
                status_fn = getattr(tg, "get_updates_status", None)
                if callable(status_fn):
                    updates, error_kind = status_fn(
                        offset=offset, timeout=30, cfg=cfg)
                else:
                    updates = tg.get_updates(offset=offset,
                                             timeout=30, cfg=cfg)
            except Exception as exc:  # noqa: BLE001 — get_updates loi
                error = exc
                error_kind = "transport"
            if error_kind == "conflict":
                # HTTP 409: mot consumer getUpdates khac dang poll
                # cung bot (node kia). Backoff + kiem tra heartbeat
                # ngay: node kia con tuoi thi nhuong (vong lap
                # tren xu ly), khong thi tiep tuc backoff.
                conflicts += 1
                if conflicts == 1:
                    log_decision(
                        "LISTENER", "TELEGRAM-409-CONFLICT",
                        "Telegram getUpdates returned 409 Conflict "
                        "— another poller is consuming this bot "
                        "(the other DX10 node?). Backing off and "
                        "checking the node heartbeat.",
                        desk="LIVE", manager="")
                if node_guard is not None:
                    node_guard.refresh(force=True)
                if once:
                    return 1
                time.sleep(min(60, interval_sec * 6))
                continue
            if updates is not None:
                conflicts = 0
            if updates is None:
                # Loi lay updates (None) — khac poll lang le ([]):
                # canh bao theo dot + backoff, thay vi in moi chu ky.
                failures += 1
                wait = min(LISTENER_BACKOFF_MAX_SEC,
                           interval_sec * (2 ** (failures - 1)))
                if failures == 1:
                    if error is not None:
                        tprint("term.listener.get_updates_error", cfg,
                               exc=error)
                    else:
                        tprint("term.listener.get_updates_failed", cfg,
                               wait=wait)
                elif failures % LISTENER_WARN_EVERY_N_FAILURES == 0:
                    tprint("term.listener.get_updates_failed_summary",
                           cfg, n=failures)
                if once:
                    return 1
                time.sleep(wait)
                continue
            if failures:
                tprint("term.listener.get_updates_recovered", cfg,
                       n=failures)
                failures = 0
            for update in updates:
                try:
                    _handle_update(tg, cfg, mt5, store, update,
                                   kill_switch_path=kill_switch_path,
                                   price_fn=price_fn, close_store=closes,
                                   node_guard=node_guard)
                except Exception as exc:  # noqa: BLE001 — 1 update xau
                    tprint("term.listener.update_error", cfg, exc=exc)
                if isinstance(update, dict):
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        offset = update_id + 1 if offset is None else max(
                            offset, update_id + 1)
            if once:
                return 0
            time.sleep(interval_sec)
    except KeyboardInterrupt:
        tprint("term.listener.stopped", cfg)
        return 0
