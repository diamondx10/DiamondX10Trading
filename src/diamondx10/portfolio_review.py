"""Quan ly danh muc vi the MO (muc 99 — Yuling review danh muc).

Van de (Phu, 2026-12-07): khi da co 1 vi the mo, tin hieu 1-2 gio sau
co the NGUOC voi vi the do (hoac voi vi the khac dang mo) ma he thong
khong co luat quan ly danh muc nao cho vi the dang mo — chi co cong
mo lenh moi. Module nay la lop quan ly do:

- Sau moi chu ky live (TA + FA da tong hop), review TUNG vi the dang
  mo tren MT5 (doc qua mt5.positions_get) va quyet dinh tung ticket:
  hold (cho tiep) | watch (canh bao theo doi) | close (de xuat DONG
  SOM, kem ly do). Vi the doi xung (hedge) duoc xet DOC LAP theo
  tung ticket.
- Moi review (moi vi the, moi chu ky) deu ghi 1 dong decisions log
  PORTFOLIO-REVIEW — dau vet bang chung. Telegram chi gui theo CANH
  (edge-triggered), khong spam moi chu ky:
  * close: tao 1 lenh cho dong trong decisions/pending-closes.json +
    gui tin kem nut [Close now] / [Keep holding] (listener xu ly
    callback cls:<id> / keep:<id> — xem listener.py). Toi da 1 lenh
    cho dong dang song cho moi vi the; Phu da bam Keep voi CUNG tap
    ly do thi khong nhac lai (chi nhac khi tap ly do thay doi, hoac
    lenh cho cu het han ma mau thuan con do).
  * watch: gui 1 tin thong tin (khong nut) khi vi the BUOC VAO trang
    thai watch; vao lai sau khi da ra thi gui lai.
- Nguong dong som / watch doc tu config `portfolio:` (muc 99):
  close_on_ta_flip, close_on_fa_strong_opposite (nguong rule 39:
  FA nguoc huong + confidence >= synthesis.fa_high_confidence),
  watch_loss_r (P/L tam tinh <= -watch_loss_r R; R = rui ro ke hoach
  tu khoang SL x volume x contract size), watch_age_frac (tuoi vi
  the >= frac x max_hold_bars cua symbol).
- Loi doc vi the / gui Telegram KHONG bao gio raise ra ngoai lam hong
  chu ky live: doc vi the loi thi tra danh sach rong, gui loi thi tra
  False (live con boc them try/except o diem goi).
"""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import telegram as telegram_mod
from .decisions import log_decision
from .execution import CONTRACT_SIZES

DEFAULT_CLOSE_PATH = (Path(__file__).resolve().parents[2] / "decisions"
                      / "pending-closes.json")
DEFAULT_STATE_PATH = (Path(__file__).resolve().parents[2] / "decisions"
                      / "portfolio-review-state.json")

CLOSE_FIELDS = ("desk", "manager", "symbol", "ticket", "side", "entry",
                "sl", "tp", "volume", "reasons")

ERR_NOT_FOUND = "khong tim thay khuyen nghi dong"
ERR_EXPIRED = "khuyen nghi dong da het han"
ERR_PROCESSED = "khuyen nghi dong da duoc xu ly"

# Trang thai ket thuc cua 1 khuyen nghi dong (single-use nhu lenh cho).
TERMINAL_STATUSES = ("closed", "kept", "gone", "refused", "failed",
                     "expired")


# ---------------------------------------------------------------- config
def portfolio_cfg(cfg):
    """Giai config `portfolio:` (muc 99) voi mac dinh dung ban ship.

    Thieu block / thieu khoa / gia tri hong thi roi ve mac dinh cua
    ban ship trong config.example.yaml — khong bao gio raise.
    """
    raw = (cfg or {}).get("portfolio")
    if not isinstance(raw, dict):
        raw = {}

    def _bool(key, default):
        value = raw.get(key, default)
        return value if isinstance(value, bool) else bool(value)

    def _float(key, default):
        try:
            return float(raw.get(key, default))
        except (TypeError, ValueError):
            return default

    return {
        "enabled": _bool("enabled", True),
        "close_on_ta_flip": _bool("close_on_ta_flip", True),
        "close_on_fa_strong_opposite": _bool(
            "close_on_fa_strong_opposite", True),
        "watch_loss_r": _float("watch_loss_r", 0.5),
        "watch_age_frac": _float("watch_age_frac", 0.75),
        "telegram_ttl_min": _float("telegram_ttl_min", 15),
    }


def bar_minutes_for_timeframe(timeframe):
    """So phut cua 1 nen theo ten khung (M15 -> 15, H1 -> 60...).

    Khong parse duoc thi mac dinh 15 (M15 — khung live chuan).
    """
    tf = str(timeframe or "M15").strip().upper()
    try:
        if tf.startswith("M"):
            return int(tf[1:])
        if tf.startswith("H"):
            return int(tf[1:]) * 60
        if tf.startswith("D"):
            return int(tf[1:]) * 1440
        if tf.startswith("W"):
            return int(tf[1:]) * 10080
    except ValueError:
        pass
    return 15


# ---------------------------------------------------------------- vi the
def _field(raw, name, default=None):
    """Doc 1 truong tu position MT5 (object co attribute hoac dict)."""
    if isinstance(raw, dict):
        return raw.get(name, default)
    return getattr(raw, name, default)


def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_opened_epoch(value):
    """Thoi gian mo vi the -> epoch giay (float) hoac None.

    MT5 that: truong `time` la epoch giay (int). Ban gia co the la
    ISO string hoac datetime — chap nhan ca 3 dang.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(
            tzinfo=timezone.utc)
        return moment.timestamp()
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    return None


def normalize_position(raw):
    """Chuan hoa 1 vi the MT5 (object/dict) thanh dict noi bo.

    Tra None khi khong doc duoc ticket / huong / entry / volume —
    vi the nhu vay khong review duoc (bo qua, khong doan mo).
    Dict tra ve: {ticket, symbol, side (BUY|SELL), volume, entry,
    current, sl, tp, profit, opened_epoch}.
    """
    ptype = _field(raw, "type")
    if isinstance(ptype, str):
        side = ptype.strip().upper()
        if side not in ("BUY", "SELL"):
            return None
    elif ptype == 0:
        side = "BUY"
    elif ptype == 1:
        side = "SELL"
    else:
        return None
    ticket = _field(raw, "ticket")
    if ticket is None:
        ticket = _field(raw, "identifier")
    try:
        ticket = int(ticket)
    except (TypeError, ValueError):
        return None
    entry = _as_float(_field(raw, "price_open"))
    volume = _as_float(_field(raw, "volume"))
    if entry is None or volume is None:
        return None
    profit = _as_float(_field(raw, "profit"))
    return {
        "ticket": ticket,
        "symbol": str(_field(raw, "symbol", "") or ""),
        "side": side,
        "volume": volume,
        "entry": entry,
        "current": _as_float(_field(raw, "price_current")),
        "sl": _as_float(_field(raw, "sl")) or 0.0,
        "tp": _as_float(_field(raw, "tp")) or 0.0,
        "profit": profit if profit is not None else 0.0,
        "opened_epoch": _parse_opened_epoch(_field(raw, "time")),
    }


def read_open_positions(mt5, symbol, broker_symbol=None):
    """Doc vi the mo cua 1 symbol tu MT5 (positions_get).

    mt5 None / khong co positions_get (che do mo phong, feed gia)
    -> [] (no-op, dung hanh vi muc 99 cho TEST/mo phong). Loi goi
    MT5 -> []. Chi giu vi the co symbol khop ten chuan hoac ten
    broker (vi the khong ghi symbol thi giu — khong loc duoc).
    """
    if mt5 is None:
        return []
    get = getattr(mt5, "positions_get", None)
    if not callable(get):
        return []
    raw_positions = None
    for kwargs in ({"symbol": broker_symbol or symbol}, {}):
        try:
            raw_positions = get(**kwargs)
        except TypeError:
            continue  # ban gia khong nhan kwargs -> thu goi khong doi so
        except Exception:  # noqa: BLE001 — doc vi the loi thi no-op
            return []
        if raw_positions is not None:
            break
    out = []
    for raw in raw_positions or []:
        pos = normalize_position(raw)
        if pos is None:
            continue
        if pos["symbol"] and pos["symbol"] not in (
                symbol, broker_symbol or symbol):
            continue
        out.append(pos)
    return out


# ---------------------------------------------------------------- quyet dinh
def review_position(position, ta_signal, fa_verdict, cfg, now=None, *,
                    max_hold_bars=0, bar_minutes=15, contract_size=100):
    """Quyet dinh THUAN cho 1 vi the (muc 99) — khong doc ghi gi.

    position: dict da chuan hoa (normalize_position). ta_signal:
    "BUY" | "SELL" | "HOLD" | None cua chu ky nay. fa_verdict: dict
    nhan dinh PTCB con tuoi {direction, confidence} hoac None.
    cfg: config day du (doc block `portfolio:` + nguong
    synthesis.fa_high_confidence). now: datetime (mac dinh bay gio
    UTC). max_hold_bars / bar_minutes: de tinh tuoi vi the theo ty
    le thoi gian giu toi da cua symbol. contract_size: de tinh R.

    Tra {action: "hold"|"watch"|"close", reasons: [str, ...],
    pnl_r: float|None, age_frac: float|None}. Dong som (close) khi
    TA lat nguoc vi the hoac FA manh nguoc (rule 39); watch khi lo
    tam tinh cham nguong R hoac tuoi vi the cham nguong max hold.
    """
    pcfg = portfolio_cfg(cfg)
    side = str(position.get("side") or "").upper()
    if now is None:
        now = datetime.now(timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    close_reasons, watch_reasons = [], []
    ta = ta_signal.strip().upper() if isinstance(ta_signal, str) else ""
    if (pcfg["close_on_ta_flip"] and side in ("BUY", "SELL")
            and ta in ("BUY", "SELL") and ta != side):
        close_reasons.append(
            f"TA signal flipped to {ta} against this {side} position")
    if pcfg["close_on_fa_strong_opposite"] and isinstance(fa_verdict, dict):
        fa_dir = str(fa_verdict.get("direction") or "").strip().lower()
        conf = _as_float(fa_verdict.get("confidence"))
        conf = conf if conf is not None else 0.0
        try:
            high = float(((cfg or {}).get("synthesis") or {}).get(
                "fa_high_confidence", 0.6))
        except (TypeError, ValueError):
            high = 0.6
        opposed = ((side == "BUY" and fa_dir == "sell")
                   or (side == "SELL" and fa_dir == "buy"))
        if opposed and conf >= high:
            close_reasons.append(
                f"FA verdict {fa_dir} (confidence {conf:.2f}) strongly "
                f"opposes this {side} position (rule 39 conflict)")
    pnl_r = None
    entry = _as_float(position.get("entry"))
    sl = _as_float(position.get("sl"))
    volume = _as_float(position.get("volume"))
    profit = _as_float(position.get("profit"))
    if entry is not None and sl and volume and profit is not None:
        planned_risk = abs(entry - sl) * volume * float(contract_size)
        if planned_risk > 0:
            pnl_r = profit / planned_risk
            if pnl_r <= -abs(pcfg["watch_loss_r"]):
                watch_reasons.append(
                    f"Floating P/L {pnl_r:+.2f}R is at or beyond the "
                    f"-{abs(pcfg['watch_loss_r']):g}R watch level")
    age_frac = None
    opened = position.get("opened_epoch")
    if max_hold_bars and opened:
        max_age = float(max_hold_bars) * float(bar_minutes) * 60.0
        if max_age > 0:
            age_frac = max(0.0, (now.timestamp() - float(opened))
                           / max_age)
            if age_frac >= pcfg["watch_age_frac"]:
                watch_reasons.append(
                    f"Position age is {age_frac:.0%} of max hold "
                    f"({int(max_hold_bars)} bars), beyond the "
                    f"{pcfg['watch_age_frac']:.0%} watch level")
    action = ("close" if close_reasons else
              "watch" if watch_reasons else "hold")
    return {"action": action, "reasons": close_reasons + watch_reasons,
            "pnl_r": pnl_r, "age_frac": age_frac}


# ---------------------------------------------------------------- store dong cho
def _parse_time(value):
    """Parse ISO timestamp -> datetime (aware UTC); loi thi None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _as_utc(moment):
    """datetime (naive coi nhu UTC) hoac None -> now UTC."""
    if moment is None:
        return datetime.now(timezone.utc)
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment


class PendingCloseStore:
    """Store khuyen nghi DONG SOM cho (muc 99) — decisions/pending-closes.json.

    Cung hop dong voi PendingOrderStore (pending.py): file JSON
    {id: record}, ghi atomic-ish (file tam + os.replace), moi thao
    tac doc/sua deu reload truoc (rule 78 — live va listener la 2
    process rieng chung 1 file). File hong/thieu -> store rong,
    khong bao gio raise o _load.
    """

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else DEFAULT_CLOSE_PATH
        self._records = self._load()

    def _load(self):
        try:
            if not self.path.exists():
                return {}
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def reload(self):
        """Doc lai file vao bo nho (rule 78)."""
        self._records = self._load()
        return self._records

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_name(self.path.name + ".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self._records, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.path)
        return self.path

    def create(self, record, ttl_min=15):
        """Tao khuyen nghi dong moi, tra id 8 ky tu hex.

        record: dict co desk/manager/symbol/ticket/side/entry/sl/tp/
        volume/reasons. Gan created_utc/expires_utc + status
        "pending". Doc lai file truoc (rule 78).
        """
        self.reload()
        close_id = secrets.token_hex(4)
        while close_id in self._records:
            close_id = secrets.token_hex(4)
        created = datetime.now(timezone.utc)
        stored = {"id": close_id}
        for field in CLOSE_FIELDS:
            stored[field] = record.get(field)
        stored["created_utc"] = created.isoformat()
        stored["expires_utc"] = (
            created + timedelta(minutes=float(ttl_min))).isoformat()
        stored["status"] = "pending"
        self._records[close_id] = stored
        self._save()
        return close_id

    def get(self, close_id):
        """Tra dict khuyen nghi (ban copy) hoac None neu khong co."""
        self.reload()
        record = self._records.get(close_id)
        return dict(record) if record is not None else None

    def resolve(self, close_id, now=None):
        """Lay khuyen nghi de xu ly, chi khi con pending + chua het han.

        Tra (record, None) khi hop le; (None, ly do) khi khong tim
        thay / da het han (tu danh dau expired) / da xu ly — cung
        hop dong voi PendingOrderStore.resolve.
        """
        self.reload()
        record = self._records.get(close_id)
        if record is None:
            return None, ERR_NOT_FOUND
        if record.get("status") != "pending":
            return None, ERR_PROCESSED
        moment = _as_utc(now)
        expires = _parse_time(record.get("expires_utc"))
        if expires is None or moment > expires:
            record["status"] = "expired"
            self._save()
            return None, ERR_EXPIRED
        return dict(record), None

    def pending_for_ticket(self, ticket, now=None):
        """Khuyen nghi dong dang song (pending, chua het han) cua 1
        ticket — hoac None. Dung de live khong tao khuyen nghi trung:
        toi da 1 lenh cho dong dang song cho moi vi the."""
        self.prune_expired(now)
        for record in self._records.values():
            if (record.get("status") == "pending"
                    and record.get("ticket") == ticket):
                return dict(record)
        return None

    def mark_used(self, close_id, status, **fields):
        """Danh dau khuyen nghi da xu ly xong (trang thai ket thuc).

        status: 1 trong TERMINAL_STATUSES (closed/kept/gone/refused/
        failed). fields bo sung (vd close_price, pnl) ghi kem vao
        record. Tra True neu tim thay record.
        """
        self.reload()
        record = self._records.get(close_id)
        if record is None:
            return False
        record["status"] = status
        record["resolved_utc"] = datetime.now(timezone.utc).isoformat()
        record.update(fields)
        self._save()
        return True

    def prune_expired(self, now=None):
        """Danh dau "expired" cho moi khuyen nghi pending da qua han.
        Tra so record bi danh dau."""
        self.reload()
        moment = _as_utc(now)
        changed = 0
        for record in self._records.values():
            if record.get("status") != "pending":
                continue
            expires = _parse_time(record.get("expires_utc"))
            if expires is None or moment > expires:
                record["status"] = "expired"
                changed += 1
        if changed:
            self._save()
        return changed


# ---------------------------------------------------------------- state canh bao
def load_review_state(path=None):
    """Doc state edge-trigger cua review danh muc (theo ticket).

    File decisions/portfolio-review-state.json:
    {str(ticket): {"watching": bool, "watch_reasons": [...],
                   "declined_reasons": [...]|None}}.
    Thieu file / hong -> {} (khong bao gio raise).
    """
    path = Path(path) if path is not None else DEFAULT_STATE_PATH
    try:
        if not path.exists():
            return {}
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_review_state(state, path=None):
    """Ghi state review (atomic-ish: file tam + os.replace)."""
    path = Path(path) if path is not None else DEFAULT_STATE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)
    return path


# ---------------------------------------------------------------- gui Telegram
def _send(send, text, reply_markup=None):
    """Gui qua ham send tiem vao (tuong thich ca 2 dang ky:
    send(text, reply_markup=...) va send(text)). Loi -> False."""
    try:
        if reply_markup is not None:
            try:
                return bool(send(text, reply_markup=reply_markup))
            except TypeError:
                return bool(send(text))
        return bool(send(text))
    except Exception:  # noqa: BLE001 — gui loi khong hong chu ky
        return False


# ---------------------------------------------------------------- vong review
def run_portfolio_review(cfg, desk, symbol, *, mt5=None, feed=None,
                         ta_signal=None, fa_verdict=None, manager="",
                         now=None, close_store=None, state_path=None,
                         send=None, max_hold_bars=0, bar_minutes=15,
                         contract_size=None, log_fn=None):
    """Review moi vi the mo cua `symbol` sau 1 chu ky live (muc 99).

    Doc vi the tu MT5 (feed chi de giai quyet ten broker), quyet
    dinh tung ticket bang review_position(), ghi decisions log
    PORTFOLIO-REVIEW cho MOI vi the, va gui Telegram theo canh:
    close -> tao PendingCloseStore record + tin kem ban phim dong
    som; watch -> tin thong tin khi vi the buoc vao watch.

    send: ham gui Telegram tiem vao (de test) — nhan (text) hoac
    (text, reply_markup=...). None thi khong gui (chi log + store).
    log_fn: ham ghi log tiem vao (mac dinh decisions.log_decision).
    Tra list cac dict review (moi dict = ket qua review_position +
    khoa ticket/position). portfolio.enabled=false hoac khong co vi
    the -> []. Khong bao gio raise vi doc vi the (read_open_positions
    da nuot loi); loi ghi state thi bo qua lang le.
    """
    pcfg = portfolio_cfg(cfg)
    if not pcfg["enabled"]:
        return []
    now = _as_utc(now)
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
    if contract_size is None:
        contract_size = CONTRACT_SIZES.get(desk, 100000)
    store = close_store if close_store is not None else PendingCloseStore()
    state = load_review_state(state_path)
    log = log_fn or log_decision
    reviews = []
    open_keys = set()
    for pos in positions:
        ticket = pos["ticket"]
        key = str(ticket)
        open_keys.add(key)
        decision = review_position(
            pos, ta_signal, fa_verdict, cfg, now,
            max_hold_bars=max_hold_bars, bar_minutes=bar_minutes,
            contract_size=contract_size)
        action = decision["action"]
        reasons = decision["reasons"]
        reason_txt = ("; ".join(reasons) if reasons
                      else "no contradiction — keep waiting")
        log(symbol, "PORTFOLIO-REVIEW",
            f"ticket #{ticket} {pos['side']} {pos['volume']:g} lot "
            f"@ {pos['entry']:g} — {action.upper()}: {reason_txt}",
            desk=desk, manager=manager)
        entry_state = state.get(key) or {}
        if action == "close":
            pending = store.pending_for_ticket(ticket, now)
            declined = entry_state.get("declined_reasons")
            if pending is None and declined != sorted(reasons):
                close_id = store.create(
                    {"desk": desk, "manager": manager, "symbol": symbol,
                     "ticket": ticket, "side": pos["side"],
                     "entry": pos["entry"], "sl": pos["sl"],
                     "tp": pos["tp"], "volume": pos["volume"],
                     "reasons": reasons},
                    ttl_min=pcfg["telegram_ttl_min"])
                entry_state["declined_reasons"] = None
                if send is not None:
                    text = telegram_mod.format_portfolio_close_alert(
                        pos, decision, ta_signal, fa_verdict,
                        symbol=symbol, close_id=close_id,
                        ttl_min=pcfg["telegram_ttl_min"])
                    _send(send, text,
                          telegram_mod.close_keyboard(close_id))
        elif action == "watch":
            if not entry_state.get("watching") and send is not None:
                text = telegram_mod.format_portfolio_watch_alert(
                    pos, decision, ta_signal, fa_verdict, symbol=symbol)
                _send(send, text)
            entry_state["watching"] = True
            entry_state["watch_reasons"] = reasons
        else:  # hold — ra khoi watch, xoa ghi nho Keep cu
            entry_state["watching"] = False
            entry_state["watch_reasons"] = []
            entry_state["declined_reasons"] = None
        state[key] = entry_state
        review = dict(decision)
        review["ticket"] = ticket
        review["position"] = pos
        reviews.append(review)
    for key in list(state):
        if key not in open_keys:
            del state[key]
    try:
        save_review_state(state, state_path)
    except OSError:  # noqa: BLE001 — state loi khong hong chu ky
        pass
    return reviews
