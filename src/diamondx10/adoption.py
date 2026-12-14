"""Startup position adoption (Android live parity, Phase C).

When a node becomes active (first start, or a Windows↔Android
switch), its local position book (`decisions/equity-state.json`)
may be empty or stale while MT5 holds real open positions opened
by the other node. Adoption rebuilds the book from MT5 truth:

- DX10 positions (magic 20261126, the magic every DX10 order
  carries) are adopted into the local book with ticket, open
  epoch, SL/TP and volume from MT5, so bar reconcile, time-exit
  age (max_hold from the real open time) and review R multiples
  keep working after the switch. Entry ATR is approximated:
  |entry − SL| / sl_atr_mult when an SL exists (XA-AW1 SL is
  exactly 3.0×ATR), else the caller-supplied current ATR. With
  trailing off this only feeds reversal-exit marginally (audit
  §5).
- Foreign positions (any other magic — ông chủ's manual trades
  or another EA) are adopted as WATCH-ONLY: recorded in the
  adoption audit, visible to portfolio review as watch (never a
  close recommendation), and skipped by rule-104. DX10 never
  closes a position it did not open. (Pre-Phase-C review/104 had
  no magic filter; with zero live trades to date this changes no
  real position's handling, and it is the safe direction.)
- The drawdown guard re-anchors to the live account balance
  when adoption changed the book (same philosophy as the >5%
  re-anchor in live.load_guard_and_positions): a curve carried
  from another node would misstate drawdown.
- The day-loss baseline is seeded from MT5 history deals: the
  incoming node's decisions log has no CLOSE rows for today, so
  `risk.today_pnl_from_log` would read 0 while the account may
  already be down. Adoption stores the offset (MT5 realized
  today − log realized today at adoption time) in
  decisions/adoption-state.json; live adds it to the log figure
  for both the fund day-loss gate and the rule-100 escalation.
- Review contradiction counters reset (documented, safe: a
  close-early recommendation can be delayed one cycle), but
  WATCH state derives from adopted facts — review_position
  computes age_frac / pnl_r from the real open epoch, entry and
  SL, so an aged or losing adopted position watches correctly
  on the first review.

Every adopted/enriched/foreign position writes an audit entry
(decisions log ADOPT-POSITION / ADOPT-FOREIGN-WATCHONLY).
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from . import portfolio_review
from .decisions import log_decision
from .execution import CONTRACT_SIZES
from .positions import new_position

DX10_MAGIC = 20261126

_REPO_ROOT = Path(__file__).resolve().parents[2]
ADOPTION_STATE = _REPO_ROOT / "decisions" / "adoption-state.json"


def _field(raw, name, default=None):
    if isinstance(raw, dict):
        return raw.get(name, default)
    return getattr(raw, name, default)


def _magic_of(raw):
    value = _field(raw, "magic")
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def is_dx10_position(raw_or_pos):
    """True for DX10-opened positions (magic 20261126).

    A missing magic (legacy fakes / minimal MT5 builds) counts as
    DX10 so pre-Phase-C behavior is preserved where MT5 does not
    report the field; a present foreign magic is foreign.
    """
    magic = _magic_of(raw_or_pos)
    return magic is None or magic == DX10_MAGIC


def _read_raw_positions(mt5, symbol, broker_symbol):
    if mt5 is None:
        return []
    get = getattr(mt5, "positions_get", None)
    if not callable(get):
        return []
    for kwargs in ({"symbol": broker_symbol or symbol}, {}):
        try:
            raws = get(**kwargs)
        except TypeError:
            continue
        except Exception:  # noqa: BLE001 — doc vi the loi thi no-op
            return []
        if raws is not None:
            return list(raws)
    return []


def _match_book_entry(positions, desk, symbol, pos):
    """Find the local book entry for an MT5 position, or None."""
    ticket = pos["ticket"]
    for entry in positions:
        if entry.get("ticket") is not None:
            try:
                if int(entry["ticket"]) == ticket:
                    return entry
            except (TypeError, ValueError):
                pass
    opened_date = None
    if pos.get("opened_epoch"):
        opened_date = datetime.fromtimestamp(
            float(pos["opened_epoch"]), timezone.utc).date().isoformat()
    for entry in positions:
        if entry.get("ticket") is not None:
            continue
        if entry.get("desk") != desk or entry.get("symbol") != symbol:
            continue
        if entry.get("direction") != pos["side"]:
            continue
        try:
            if float(entry.get("volume")) != float(pos["volume"]):
                continue
            entry_price = float(entry.get("entry"))
        except (TypeError, ValueError):
            continue
        tolerance = max(0.01, abs(entry_price) * 0.001)
        if abs(entry_price - float(pos["entry"])) > tolerance:
            continue
        if opened_date and entry.get("opened_date") not in (
                None, opened_date):
            continue
        return entry
    return None


def realized_today_from_deals(mt5, now=None):
    """Realized P&L today (UTC) from MT5 history deals, or None.

    Sums profit+swap+commission over closing deals (entry OUT /
    INOUT / OUT_BY; deals without an entry field count by
    profit). None when MT5 history is unreadable.
    """
    if mt5 is None:
        return None
    get = getattr(mt5, "history_deals_get", None)
    if not callable(get):
        return None
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0,
                            microsecond=0)
    try:
        deals = get(int(day_start.timestamp()), int(now.timestamp()))
    except Exception:  # noqa: BLE001 — khong doc duoc thi None
        return None
    if deals is None:
        return None
    total = 0.0
    for deal in deals:
        entry = _field(deal, "entry")
        try:
            entry = int(entry) if entry is not None else None
        except (TypeError, ValueError):
            entry = None
        if entry is not None and entry not in (1, 2, 3):
            continue  # DEAL_ENTRY_IN — not a realization
        for name in ("profit", "swap", "commission"):
            value = _field(deal, name)
            try:
                total += float(value) if value is not None else 0.0
            except (TypeError, ValueError):
                pass
    return total


def adopt_symbol_positions(cfg, desk, symbol, *, mt5, broker_symbol=None,
                           guard=None, positions, atr_value=None,
                           sl_atr_mult=3.0, now=None, log_fn=None):
    """Merge MT5 open positions for (desk, symbol) into the book.

    Mutates `positions` (the live book list) in place. Returns a
    report: {adopted: [tickets], enriched: [tickets],
    foreign: [tickets], changed: bool, realized_today_usd,
    balance, equity}. Never raises on MT5 read failures (returns
    an empty report) — adoption must not crash a live cycle.
    """
    log = log_fn or log_decision
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    report = {"adopted": [], "enriched": [], "foreign": [],
              "changed": False, "realized_today_usd": None,
              "balance": None, "equity": None}
    raws = _read_raw_positions(mt5, symbol, broker_symbol)
    manager = ""
    try:
        manager = ((cfg or {}).get("fund") or {}).get(
            "desks", {}).get(desk, {}).get("manager", "") or ""
    except AttributeError:
        manager = ""
    for raw in raws:
        pos = portfolio_review.normalize_position(raw)
        if pos is None:
            continue
        if pos["symbol"] and pos["symbol"] not in (
                symbol, broker_symbol or symbol):
            continue
        magic = _magic_of(raw)
        pos["magic"] = magic
        pos["comment"] = str(_field(raw, "comment", "") or "")
        if not is_dx10_position(raw):
            report["foreign"].append(pos["ticket"])
            report["changed"] = True
            try:
                log(symbol, "ADOPT-FOREIGN-WATCHONLY",
                    f"Foreign position ticket #{pos['ticket']} "
                    f"{pos['side']} {pos['volume']:g} lot @ "
                    f"{pos['entry']:g} (magic {magic}) adopted "
                    "watch-only: DX10 will never close it "
                    "(review watch + rule-104 skip).",
                    desk=desk, manager=manager)
            except Exception:  # noqa: BLE001
                pass
            continue
        existing = _match_book_entry(positions, desk, symbol, pos)
        opened_epoch = pos.get("opened_epoch")
        if existing is not None:
            existing["ticket"] = pos["ticket"]
            existing["magic"] = magic if magic is not None else DX10_MAGIC
            if opened_epoch:
                existing["opened_epoch"] = float(opened_epoch)
            existing["adopted"] = True
            report["enriched"].append(pos["ticket"])
            report["changed"] = True
            try:
                log(symbol, "ADOPT-POSITION",
                    f"Book entry matched to MT5 ticket "
                    f"#{pos['ticket']} {pos['side']} "
                    f"{pos['volume']:g} lot @ {pos['entry']:g} "
                    "(startup adoption).",
                    desk=desk, manager=manager)
            except Exception:  # noqa: BLE001
                pass
            continue
        atr = None
        if pos.get("sl"):
            try:
                atr = abs(float(pos["entry"]) - float(pos["sl"])) \
                    / float(sl_atr_mult or 3.0)
            except (TypeError, ValueError, ZeroDivisionError):
                atr = None
        if not atr:
            atr = atr_value
        entry = new_position(
            desk, symbol, pos["side"], pos["entry"], pos["sl"],
            pos["tp"], pos["volume"],
            CONTRACT_SIZES.get(desk, 100000), atr)
        entry["ticket"] = pos["ticket"]
        entry["magic"] = magic if magic is not None else DX10_MAGIC
        entry["adopted"] = True
        if opened_epoch:
            entry["opened_epoch"] = float(opened_epoch)
            entry["opened_date"] = datetime.fromtimestamp(
                float(opened_epoch), timezone.utc).date().isoformat()
        positions.append(entry)
        report["adopted"].append(pos["ticket"])
        report["changed"] = True
        age_txt = ""
        if opened_epoch:
            age_h = (now.timestamp() - float(opened_epoch)) / 3600.0
            age_txt = f", age {age_h:.1f}h"
        try:
            log(symbol, "ADOPT-POSITION",
                f"Adopted MT5 ticket #{pos['ticket']} {pos['side']} "
                f"{pos['volume']:g} lot @ {pos['entry']:g} "
                f"(SL {pos['sl']:g}, TP {pos['tp']:g}{age_txt}) "
                "into the local book (startup adoption).",
                desk=desk, manager=manager)
        except Exception:  # noqa: BLE001
            pass
    report["realized_today_usd"] = realized_today_from_deals(
        mt5, now=now)
    account = None
    account_fn = getattr(mt5, "account_info", None) if mt5 else None
    if callable(account_fn):
        try:
            account = account_fn()
        except Exception:  # noqa: BLE001
            account = None
    if account is not None:
        for name in ("balance", "equity"):
            value = _field(account, name)
            try:
                report[name] = float(value) if value is not None \
                    else None
            except (TypeError, ValueError):
                report[name] = None
    return report


def record_fill_in_book(order, result, fill_price=None,
                        state_path=None, now=None, log_fn=None):
    """Ghi vi the vua khop (duong Telegram tap) vao so local.

    Phase D: truoc day listener dat lenh xong chi mark_placed —
    so vi the khong co ban ghi den lan adoption khoi dong sau,
    nen reconcile/review/idempotency trong cung tien trinh
    khong thay vi the vua mo. Ham nay nap equity-state, them
    ban ghi (ticket, gia/khoi luong khop that, opened_epoch,
    entry_bar_time tu signal_bar_time cua pending, atr) va luu
    lai; guard giu nguyen. Tra ban ghi da them, hoac None khi
    khong ghi duoc (loi file — adoption lan sau se dung lai tu
    MT5, lenh that khong bi anh huong). Khong bao gio raise.
    """
    from .decisions import load_equity_state, save_equity_state

    log = log_fn or log_decision
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    try:
        state = load_equity_state(state_path) or {
            "guard": None, "positions": []}
        positions = state.get("positions") or []
        desk = order.get("desk") or "DEMO"
        symbol = order.get("symbol")
        ticket = (result or {}).get("order")
        volume = (result or {}).get("filled_volume") \
            or order.get("volume")
        price = (result or {}).get("fill_price") or fill_price \
            or order.get("entry")
        entry = new_position(
            desk, symbol, order.get("action"), price,
            order.get("sl"), order.get("tp"), volume,
            CONTRACT_SIZES.get(desk, 100000), order.get("atr"),
            ticket=ticket, opened_epoch=now.timestamp(),
            entry_bar_time=order.get("signal_bar_time"))
        entry["magic"] = DX10_MAGIC
        positions.append(entry)
        state["positions"] = positions
        save_equity_state(state, state_path)
        try:
            log(symbol, "FILL-RECORDED",
                f"Fill recorded in book: ticket #{ticket} "
                f"{order.get('action')} {symbol} {volume:g} lot "
                f"@ {float(price):g} (Telegram tap fill, Phase D)",
                desk=desk, manager=order.get("manager") or "")
        except Exception:  # noqa: BLE001 — log loi khong hong ghi so
            pass
        return entry
    except Exception:  # noqa: BLE001 — adoption se dung lai tu MT5
        return None


def reanchor_guard(guard, balance, desk_capitals=None):
    """Re-anchor drawdown curves to the live balance (adoption).

    Returns True when the anchor changed. Desk curves restart at
    their capital share of the balance (desk_capitals when given,
    else the guard's existing desk capitals scaled to balance).
    """
    if guard is None or balance is None:
        return False
    try:
        balance = float(balance)
    except (TypeError, ValueError):
        return False
    if balance <= 0:
        return False
    if (getattr(guard, "fund_capital", None) == balance
            and list(getattr(guard, "fund_curve", []) or [])
            == [balance]):
        return False  # already anchored here — nothing to do
    guard.fund_capital = balance
    guard.fund_curve = [balance]
    caps = dict(desk_capitals or guard.desk_capitals or {})
    total = sum(caps.values())
    if total > 0:
        caps = {d: balance * (c / total) for d, c in caps.items()}
    guard.desk_capitals = caps
    guard.desk_curves = {d: [c] for d, c in caps.items()}
    return True


# ------------------------------------------------------------------
# day-loss baseline (MT5 realized today vs decisions-log realized)
# ------------------------------------------------------------------
def write_day_loss_baseline(realized_today_usd, log_realized_usd,
                            path=None, now=None):
    """Store today's baseline offset (MT5 realized − log realized).

    The incoming node's decisions log lacks the other node's
    CLOSE rows; the offset makes `today_pnl_from_log() + offset`
    equal MT5 truth for today. Returns the offset written, or
    None when MT5 realized is unknown.
    """
    if realized_today_usd is None:
        return None
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    try:
        offset = float(realized_today_usd) - float(log_realized_usd or 0.0)
    except (TypeError, ValueError):
        return None
    target = Path(path) if path else ADOPTION_STATE
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "date_utc": now.date().isoformat(),
            "realized_baseline_offset_usd": offset,
            "mt5_realized_today_usd": float(realized_today_usd),
            "adopted_at_utc": now.isoformat(),
        }, indent=2), encoding="utf-8")
    except OSError:
        return None
    return offset


def day_loss_baseline_offset(path=None, now=None):
    """Today's baseline offset (0.0 when absent/stale/unreadable)."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    target = Path(path) if path else ADOPTION_STATE
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0.0
    if not isinstance(data, dict):
        return 0.0
    if data.get("date_utc") != now.date().isoformat():
        return 0.0
    try:
        return float(data.get("realized_baseline_offset_usd") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def effective_realized_today(log_realized_usd, path=None, now=None):
    """Decisions-log realized P&L + adoption baseline offset."""
    try:
        base = float(log_realized_usd or 0.0)
    except (TypeError, ValueError):
        base = 0.0
    return base + day_loss_baseline_offset(path=path, now=now)
