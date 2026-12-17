"""Tin TA tho M15 len Telegram truc tiep tu may Windows (muc 105 — v74).

Phu lenh 2026-12-11 (chon Format B — giai thich tieng Viet): cu moi
chu ky M15, ngay sau khi TA duoc tinh, live gui THANG 1 tin TA tho len
kenh DiamondX10 Insights (khong qua VM, khong qua doi viet lai).
Day len GitHub (muc 83) GIU NGUYEN — VM van doc TA tu do de chay
verdict / bat tin hieu; chi phan gui Telegram chuyen tu hook VM sang
may Windows.

Dinh dang B (co dinh, may tu sinh — khong AI viet lai):
  <b>XAUUSD · TA M15 — 09:45 SGT</b>
  Tín hiệu: HOLD (chờ — chưa có lệnh mới)

  • SMA10 3,667.1 < SMA30 3,696.9 → giá ngắn hạn dưới trung bình → đang giảm
  • RSI 34.5 → trên vùng quá bán (30) nhưng vẫn trong vùng chặn bán 30–50
  • ADX 44.5 → xu hướng đang mạnh (trên 35)
  • H1: giảm · D1: giảm
  • Điểm xu hướng TA: 0.000 (0.0%)

  Vì sao HOLD: RSI 34.5 trong vùng 30–50, luật mềm chặn lệnh SELL.
  Không phải lời khuyên đầu tư. — TA hệ thống (raw)

Cac dong giai thich la luat co dinh theo nguong cua luat live
(XA-AW1 tu v77: RSI mua 50–70 / ban 30–50, ADX >= 35). Chu ky BUY/SELL kem them
dong Entry/SL/TP (+ Risk/Vol khi co) va dong bao lenh cho khi co
pending_order_id. Gui bang CUNG duong gui nhu tin khuyen nghi lenh
(telegram.send_message, cung bot/token, parse_mode HTML, escape &<>).

An toan (cung ky luat muc 83/99/104):
- Chi gui khi telegram.enabled bat + co token + block ta_raw_post
  bat (mac dinh bat); thieu thi bo qua lang le.
- Chi XAUUSD — symbol khac khong gui (kenh Insights la kenh vang).
- Moi chu ky chi gui 1 lan: stamp da gui luu o
  decisions/ta-raw-post-state.json; chay lai cung stamp thi bo qua.
- Loi gui KHONG BAO GIO lam hong live: tra False + in canh bao,
  khong raise; day GitHub + tinh TA khong bi anh huong.
"""

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import telegram as telegram_mod

INSIGHTS_CHAT_ID = "-1005620880013"
STATE_FILENAME = "ta-raw-post-state.json"
_SGT_OFFSET = timedelta(hours=8)  # Singapore UTC+8 quanh nam, khong DST

_REPO_ROOT = Path(__file__).resolve().parents[2]

# --- Diem xu huong TA v2 (port trung thuc tu gen-verdict.py cua VM,
# Phu duyet 2026-12-09): 0.5 + 0.5*(0.40*D1 + 0.35*H1 + 0.25*M15);
# M15 tu dau SMA10-SMA30, dead-band 0.05% cua SMA30, fallback ve
# ta_signal khi SMA thieu/khong phai so. Tra dict nhu ban VM
# ({"label", "score", "score_pct", "components", "band"}); khong
# bao gio raise — ban ghi khong phai dict thi 0.5 phang.
TREND_WEIGHTS = {"d1": 0.40, "h1": 0.35, "m15": 0.25}
TREND_STRONG_UP = 0.65
TREND_STRONG_DOWN = 0.35
TREND_LABEL = "Điểm xu hướng TA"
TREND_M15_DEADBAND_FRAC = 0.0005

SIGNAL_GLOSS = {
    "HOLD": "chờ — chưa có lệnh mới",
    "BUY": "mua",
    "SELL": "bán",
}


def _to_float(value):
    """float hoac None (gia tri khong phai so -> None, khong raise)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _fmt(value):
    """So 1 so thap phan + dau phan nghin (vd 3667.1 -> '3,667.1')."""
    num = _to_float(value)
    return f"{num:,.1f}" if num is not None else "—"


def _esc(value):
    """Escape HTML (&<>) cho text tu do (ly do may)."""
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def _trend_component(value):
    """1 khung thoi gian ve -1 / 0 / +1. Khong bao gio raise."""
    if value is None or isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return 1 if value > 0 else -1 if value < 0 else 0
    if isinstance(value, dict):
        for key in ("direction", "trend", "signal", "regime"):
            if key in value:
                return _trend_component(value[key])
        return 0
    text = str(value).strip().lower()
    if text in ("up", "buy", "bullish", "long", "uptrend", "tăng"):
        return 1
    if text in ("down", "sell", "bearish", "short", "downtrend",
                "giảm"):
        return -1
    return 0


def _trend_field(record, *keys):
    """Gia tri dau tien co mat trong keys (top-level truoc, roi
    indicators). None khi vang. Khong bao gio raise."""
    if not isinstance(record, dict):
        return None
    indicators = record.get("indicators")
    if not isinstance(indicators, dict):
        indicators = {}
    for key in keys:
        if key in record and record[key] is not None:
            return record[key]
        if key in indicators and indicators[key] is not None:
            return indicators[key]
    return None


def _trend_m15_component(record):
    """M15 v2: dau cua (sma10 - sma30), dead-band 0.05% cua sma30;
    SMA thieu/khong phai so thi fallback ve ta_signal (v1).
    Khong bao gio raise."""
    sma10 = _trend_field(record, "sma10")
    sma30 = _trend_field(record, "sma30")
    if (isinstance(sma10, (int, float))
            and not isinstance(sma10, bool)
            and isinstance(sma30, (int, float))
            and not isinstance(sma30, bool) and sma30 > 0):
        diff = sma10 - sma30
        if abs(diff) <= TREND_M15_DEADBAND_FRAC * sma30:
            return 0
        return 1 if diff > 0 else -1
    return _trend_component(
        _trend_field(record, "ta_signal", "signal", "action"))


def compute_trend_score(ta_record):
    """Diem xu huong TA v2 tu ban ghi TA-sync. Tra dict nhu ban VM;
    khong bao gio raise."""
    components = {"d1": 0, "h1": 0, "m15": 0}
    try:
        components["m15"] = _trend_m15_component(ta_record)
        components["h1"] = _trend_component(
            _trend_field(ta_record, "h1_trend"))
        components["d1"] = _trend_component(
            _trend_field(ta_record, "d1_trend", "d1_regime"))
    except Exception:  # noqa: BLE001 — phong thu: khong bao gio raise
        components = {"d1": 0, "h1": 0, "m15": 0}
    weighted = sum(TREND_WEIGHTS[k] * components[k]
                   for k in TREND_WEIGHTS)
    score = round(0.5 + 0.5 * weighted, 3)
    if score >= TREND_STRONG_UP:
        band = "strong uptrend"
    elif score <= TREND_STRONG_DOWN:
        band = "strong downtrend"
    else:
        band = "ranging/sideways"
    return {"label": TREND_LABEL, "score": score,
            "score_pct": round(score * 100, 1),
            "components": components, "band": band}


def _trend_score_value(ta_record):
    """Diem 0–1 tu compute_trend_score (dict) hoac so thang;
    None neu khong tinh duoc (bo dong diem). Khong bao gio raise."""
    try:
        out = compute_trend_score(ta_record)
        if isinstance(out, dict):
            return _to_float(out.get("score"))
        return _to_float(out)
    except Exception:  # noqa: BLE001 — phong thu
        return None


def _cycle_hhmm(record):
    """Gio chu ky dang HH:MM SGT: tu cycle_time_utc (+8h), lui ve
    stamp (UTC, +8h); khong doc duoc thi '—'."""
    raw = record.get("cycle_time_utc") if isinstance(record, dict) else None
    when = None
    if isinstance(raw, str) and raw:
        try:
            when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            when = None
    if when is not None:
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return (when.astimezone(timezone.utc) + _SGT_OFFSET).strftime("%H:%M")
    stamp = record.get("stamp") if isinstance(record, dict) else None
    if isinstance(stamp, str) and len(stamp) == 13 and stamp[8] == "-":
        try:
            when = datetime.strptime(stamp, "%Y%m%d-%H%M").replace(
                tzinfo=timezone.utc)
            return (when + _SGT_OFFSET).strftime("%H:%M")
        except ValueError:
            pass
    return "—"


def _trend_vi(value):
    """'up' -> 'tăng', 'down' -> 'giảm', khac -> nguyen van, thieu -> '—'."""
    if value is None:
        return "—"
    text = str(value).strip()
    if text.lower() == "up":
        return "tăng"
    if text.lower() == "down":
        return "giảm"
    return text


def _sma_bullet(indicators):
    """• SMA10 {a} < SMA30 {b} → ... (dau theo dead-band v2 nhu diem
    xu huong; thieu so thi chi in so, khong ket luan huong)."""
    sma10 = _to_float(indicators.get("sma10"))
    sma30 = _to_float(indicators.get("sma30"))
    if sma10 is not None and sma30 is not None and sma30 > 0:
        diff = sma10 - sma30
        if abs(diff) <= TREND_M15_DEADBAND_FRAC * sma30:
            sign, gloss = "=", "đi ngang"
        elif diff > 0:
            # Dau </> phai dung thuc the HTML (&lt; / &gt;): tin gui
            # voi parse_mode HTML, dau < tho lam Telegram bao 400
            # "can't parse entities" (loi that o chu ky 12:00/12:15
            # ngay 2026-12-11). Hien thi tren Telegram van la < / >.
            sign, gloss = "&gt;", "giá ngắn hạn trên trung bình → đang tăng"
        else:
            sign, gloss = "&lt;", "giá ngắn hạn dưới trung bình → đang giảm"
        return (f"• SMA10 {_fmt(sma10)} {sign} SMA30 {_fmt(sma30)} "
                f"→ {gloss}")
    return f"• SMA10 {_fmt(sma10)} · SMA30 {_fmt(sma30)}"


def _rsi_bullet(indicators):
    """• RSI {r} → ... (cac dai theo nguong luat live XA-AW1:
    mua 50–70, ban 30–50)."""
    rsi = _to_float(indicators.get("rsi"))
    if rsi is None:
        return "• RSI —"
    if rsi <= 30:
        gloss = "quá bán (≤30) — chưa đủ điều kiện bán"
    elif rsi <= 50:
        gloss = "trên vùng quá bán (30) nhưng vẫn trong vùng chặn bán 30–50"
    elif rsi < 70:
        gloss = "trong vùng mua (50–70)"
    else:
        gloss = "quá mua (≥70) — chưa đủ điều kiện mua"
    return f"• RSI {_fmt(rsi)} → {gloss}"


def _adx_bullet(indicators):
    """• ADX {a} → ... (nguong luat live: xu huong du manh khi >= 35)."""
    adx = _to_float(indicators.get("adx"))
    if adx is None:
        return "• ADX —"
    if adx >= 35:
        return f"• ADX {_fmt(adx)} → xu hướng đang mạnh (trên 35)"
    return f"• ADX {_fmt(adx)} → xu hướng chưa đủ mạnh (dưới 35)"


def _why_line(signal, reason, indicators):
    """Dong 'Vì sao {SIGNAL}: ...' — anh xa xac dinh tu ly do may,
    fallback ve ly do goc (da escape). Ly do rong thi None (bo dong)."""
    text = (reason or "").strip()
    if not text:
        return None
    lower = text.lower()
    if "oversold" in lower or re.search(
            r"rsi[^0-9]{0,12}(<=|<)\s*30", lower):
        return (f"Vì sao {signal}: RSI quá bán (≤30), "
                "chưa đủ điều kiện bán.")
    if "in 30-50" in lower and ("soft rule" in lower
                                or "soft_rule" in lower
                                or "block" in lower):
        rsi = _to_float(indicators.get("rsi"))
        head = f"RSI {_fmt(rsi)}" if rsi is not None else "RSI"
        return (f"Vì sao {signal}: {head} trong vùng 30–50, "
                "luật mềm chặn lệnh SELL.")
    if "awake-window" in lower:
        return (f"Vì sao {signal}: ngoài khung giờ thức "
                "(12:15 SGT–12:00 ET), cổng XA-AW1 chặn lệnh mới.")
    if "adx_min" in lower or re.search(r"adx.{0,25}<\s*35", lower):
        return (f"Vì sao {signal}: ADX dưới 35, xu hướng chưa đủ mạnh, "
                "không có lệnh mới.")
    return f"Vì sao {signal}: {_esc(text)}"


def format_raw_ta_post(record):
    """Xay tin TA tho Format B tu ban ghi TA-sync (ta_sync.build_record).

    Thuan, khong I/O, khong bao gio raise — ban ghi thieu truong thi
    in '—' / bo dong, khong crash. Tra text (HTML, da escape &<>)."""
    if not isinstance(record, dict):
        record = {}
    indicators = record.get("indicators")
    if not isinstance(indicators, dict):
        indicators = {}
    signal = record.get("ta_signal") or "—"
    symbol = str(record.get("symbol") or "XAUUSD")
    lines = [
        f"<b>{_esc(symbol)} · TA M15 — {_cycle_hhmm(record)} SGT</b>",
    ]
    gloss = SIGNAL_GLOSS.get(str(signal))
    if gloss:
        lines.append(f"Tín hiệu: {signal} ({gloss})")
    else:
        lines.append(f"Tín hiệu: {signal}")
    lines.append("")
    lines.append(_sma_bullet(indicators))
    lines.append(_rsi_bullet(indicators))
    lines.append(_adx_bullet(indicators))
    lines.append(f"• H1: {_esc(_trend_vi(indicators.get('h1_trend')))} · "
                 f"D1: {_esc(_trend_vi(indicators.get('d1_trend')))}")
    score = _trend_score_value(record)
    if score is not None:
        lines.append(f"• Điểm xu hướng TA: {score:.3f} "
                     f"({score * 100:.1f}%)")
    lines.append("")
    reason = (record.get("reason") or record.get("ta_reason") or "")
    why = _why_line(str(signal), str(reason), indicators)
    if why is not None:
        lines.append(why)
    price = _to_float(record.get("price"))
    sl = _to_float(record.get("sl"))
    tp = _to_float(record.get("tp"))
    if price is not None and sl is not None and tp is not None:
        entry = (f"Entry {_fmt(price)} · SL {_fmt(sl)} · "
                 f"TP {_fmt(tp)}")
        risk = _to_float(record.get("risk_usd"))
        if risk is not None:
            entry += f" · Risk ${risk:,.0f}"
        volume = _to_float(record.get("volume"))
        if volume is not None:
            entry += f" · Vol {volume:g}"
        lines.append(entry)
    pending = record.get("pending_order_id")
    if pending:
        lines.append("Order recommendation sent to owner "
                     f"(pending {_esc(pending)})")
    lines.append("Không phải lời khuyên đầu tư. — TA hệ thống (raw)")
    return "\n".join(lines)


def _default_state_path():
    """File state mac dinh: decisions/ta-raw-post-state.json."""
    return _REPO_ROOT / "decisions" / STATE_FILENAME


def _load_state(path):
    """Doc state {last_stamp_by_symbol: {symbol: stamp}}; loi / khong
    co file thi {}. Khong bao gio raise."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            marks = data.get("last_stamp_by_symbol")
            if isinstance(marks, dict):
                return {str(k): str(v) for k, v in marks.items()}
    except Exception:  # noqa: BLE001 — state hong thi coi nhu chua gui
        pass
    return {}


def _save_state(path, marks):
    """Ghi state atomic (tmp + os.replace). Loi thi bo qua, False."""
    try:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"last_stamp_by_symbol": marks},
                       ensure_ascii=False, indent=2),
            encoding="utf-8")
        tmp.replace(path)
        return True
    except Exception:  # noqa: BLE001 — ghi state loi thi bo qua
        return False


def _raw_post_cfg(cfg):
    """(enabled, chat_id) tu block ta_raw_post (mac dinh bat + kenh
    Insights). Block khong phai dict thi dung mac dinh."""
    block = ((cfg or {}).get("ta_raw_post") or {})
    if not isinstance(block, dict):
        block = {}
    enabled = block.get("enabled", True)
    chat_id = str(block.get("insights_chat_id") or INSIGHTS_CHAT_ID)
    return bool(enabled), chat_id


def post_raw_ta(cfg, desk, result, *, telegram=None, state_path=None):
    """Gui tin TA tho Format B cua chu ky nay len kenh Insights.

    result: dict process_symbol tra ve, phai co khoa "ta_sync" (ban
    ghi build_record). telegram: ham gui tuy chon (text) -> bool, chi
    dung cho test; khong truyen thi dung telegram.send_message
    (cung bot/token nhu tin khuyen nghi lenh, parse_mode HTML).
    state_path: file state tuy chon (mac dinh decisions/); de test.

    Tra {"posted": bool, "stamp": str|None, "note": str}. KHONG BAO
    GIO raise — moi loi deu tra posted False + note.
    """
    try:
        record = result.get("ta_sync") if isinstance(result, dict) else None
        if not isinstance(record, dict):
            return {"posted": False, "stamp": None,
                    "note": "no ta_sync record"}
        if str(record.get("symbol") or "") != "XAUUSD":
            return {"posted": False, "stamp": None,
                    "note": "not xauusd"}
        stamp = str(record.get("stamp") or "")
        if not stamp:
            return {"posted": False, "stamp": None, "note": "no stamp"}
        enabled, chat_id = _raw_post_cfg(cfg)
        if not enabled:
            return {"posted": False, "stamp": stamp,
                    "note": "ta_raw_post disabled"}
        if not telegram_mod.telegram_enabled(cfg):
            return {"posted": False, "stamp": stamp,
                    "note": "telegram disabled"}
        path = Path(state_path) if state_path is not None \
            else _default_state_path()
        marks = _load_state(path)
        if marks.get("XAUUSD") == stamp:
            return {"posted": False, "stamp": stamp,
                    "note": "already posted"}
        text = format_raw_ta_post(record)
        try:
            if telegram is not None:
                sent = bool(telegram(text))
            else:
                sent = bool(telegram_mod.send_message(
                    text, chat_id=chat_id, cfg=cfg, parse_mode="HTML"))
        except Exception as exc:  # noqa: BLE001 — gui loi thi bao, khong raise
            print(f"CANH BAO ta-raw-post: gui that bai ({exc}).")
            return {"posted": False, "stamp": stamp,
                    "note": f"send failed: {exc}"[:200]}
        if not sent:
            print("CANH BAO ta-raw-post: gui that bai "
                  f"(stamp {stamp}).")
            return {"posted": False, "stamp": stamp,
                    "note": "send failed"}
        marks["XAUUSD"] = stamp
        _save_state(path, marks)
        return {"posted": True, "stamp": stamp, "note": "posted"}
    except Exception as exc:  # noqa: BLE001 — phong thu lop cuoi
        print(f"CANH BAO ta-raw-post: loi ({exc}).")
        return {"posted": False, "stamp": None,
                "note": f"error: {exc}"[:200]}


# --- Rule 112: tin TA tong hop 3 symbol (chi thi 2026-12-16) ---
# Dien thoai dang 1 tin TA M15 len Aura moi chu ky: XAUUSD hien
# mac dinh, EURUSD/AUDUSD trong blockquote mo rong (bam de xem).
# Bullet RSI/ADX theo luat cua tung symbol: XA-AW1 (vang) dung
# dai mua 50-70 / ban 30-50, ADX >= 35; PROBE-MR dung RSI cuc
# tri <=30 / >=70 va tran ADX (AUDUSD 25, EURUSD 30).
MR_ADX_CAP = {"EURUSD": 30.0, "AUDUSD": 25.0}
COMBINED_ORDER = ["XAUUSD", "EURUSD", "AUDUSD"]
COMBINED_VISIBLE = ["XAUUSD"]


def _rsi_bullet_mr(indicators):
    rsi = _to_float(indicators.get("rsi"))
    if rsi is None:
        return "\u2022 RSI \u2014"
    if rsi <= 30:
        gloss = "quá bán (≤30) — vùng xét mua hồi quy"
    elif rsi >= 70:
        gloss = "quá mua (≥70) — vùng xét bán hồi quy"
    else:
        gloss = "giữa vùng — chưa có cực trị để hồi quy"
    return f"\u2022 RSI {_fmt(rsi)} \u2192 {gloss}"


def _adx_bullet_mr(indicators, symbol):
    adx = _to_float(indicators.get("adx"))
    cap = MR_ADX_CAP.get(symbol, 30.0)
    if adx is None:
        return "\u2022 ADX \u2014"
    if adx <= cap:
        return (f"\u2022 ADX {_fmt(adx)} \u2192 xu hướng đủ yếu "
                f"(≤{cap:g}) cho hồi quy")
    return (f"\u2022 ADX {_fmt(adx)} \u2192 xu hướng quá mạnh "
            f"(trên {cap:g}), hồi quy bị chặn")


def format_symbol_section(record, *, header=True):
    """Phan TA Format B cua 1 symbol (khong dong disclaimer).

    Thuan, khong I/O, khong bao gio raise."""
    if not isinstance(record, dict):
        record = {}
    indicators = record.get("indicators")
    if not isinstance(indicators, dict):
        indicators = {}
    signal = record.get("ta_signal") or "\u2014"
    symbol = str(record.get("symbol") or "XAUUSD")
    lines = []
    if header:
        lines.append(
            f"<b>{_esc(symbol)} \u00b7 TA M15 \u2014 "
            f"{_cycle_hhmm(record)} SGT</b>")
    gloss = SIGNAL_GLOSS.get(str(signal))
    lines.append(f"Tín hiệu: {signal} ({gloss})" if gloss
                 else f"Tín hiệu: {signal}")
    lines.append("")
    lines.append(_sma_bullet(indicators))
    if symbol in MR_ADX_CAP:
        lines.append(_rsi_bullet_mr(indicators))
        lines.append(_adx_bullet_mr(indicators, symbol))
    else:
        lines.append(_rsi_bullet(indicators))
        lines.append(_adx_bullet(indicators))
    h1 = indicators.get("h1_trend")
    d1 = indicators.get("d1_trend")
    if h1 is not None or d1 is not None:
        lines.append(f"\u2022 H1: {_esc(_trend_vi(h1))} \u00b7 "
                     f"D1: {_esc(_trend_vi(d1))}")
    score = _trend_score_value(record)
    if score is not None:
        lines.append(f"\u2022 \u0110iểm xu hướng TA: {score:.3f} "
                     f"({score * 100:.1f}%)")
    lines.append("")
    reason = (record.get("reason") or record.get("ta_reason") or "")
    why = _why_line(str(signal), str(reason), indicators)
    if why is not None:
        lines.append(why)
    price = _to_float(record.get("price"))
    sl = _to_float(record.get("sl"))
    tp = _to_float(record.get("tp"))
    if price is not None and sl is not None and tp is not None:
        entry = (f"Entry {_fmt(price)} \u00b7 SL {_fmt(sl)} \u00b7 "
                 f"TP {_fmt(tp)}")
        risk = _to_float(record.get("risk_usd"))
        if risk is not None:
            entry += f" \u00b7 Risk ${risk:,.0f}"
        volume = _to_float(record.get("volume"))
        if volume is not None:
            entry += f" \u00b7 Vol {volume:g}"
        lines.append(entry)
    pending = record.get("pending_order_id")
    if pending:
        lines.append("Order recommendation sent to owner "
                     f"(pending {_esc(pending)})")
    return "\n".join(lines)


def _stamp_minutes(record):
    """Stamp chu ky (YYYYMMDD-HHMM UTC) -> phut tuyet doi, hoac
    None neu khong doc duoc."""
    try:
        stamp = str((record or {}).get("stamp") or "")
        day, hhmm = stamp.split("-")
        return (int(day) * 1440 + int(hhmm[:2]) * 60
                + int(hhmm[2:4]))
    except Exception:  # noqa: BLE001
        return None


def format_combined_ta_post(records):
    """Tin TA tong hop 1 chu ky: XAUUSD hien mac dinh, cac symbol
    con lai trong blockquote mo rong (Telegram: bam de xem).

    records: dict symbol -> ban ghi ta_sync. Thuan, khong raise."""
    records = records or {}
    xau = records.get("XAUUSD") or {}
    lines = [f"<b>TA M15 \u2014 {_cycle_hhmm(xau)} SGT "
             "\u00b7 DiamondX10</b>", ""]
    lines.append(format_symbol_section(xau, header=False)
                 .replace("Tín hiệu:", "<b>XAUUSD</b> \u00b7 Tín hiệu:",
                          1))
    xau_min = _stamp_minutes(xau)
    for symbol in COMBINED_ORDER:
        if symbol in COMBINED_VISIBLE:
            continue
        record = records.get(symbol)
        if not isinstance(record, dict):
            continue
        # Chi dua symbol cung chu ky tuoi: ban ghi cu hon XAUUSD
        # qua 20 phut la du lieu chet (vd desk da tat) — bo qua
        # (ong chu 2026-12-17: Aura chi XAUUSD).
        rec_min = _stamp_minutes(record)
        if (xau_min is not None and rec_min is not None
                and xau_min - rec_min > 20):
            continue
        lines.append("")
        lines.append("<blockquote expandable>")
        lines.append(format_symbol_section(record))
        lines.append("</blockquote>")
    lines.append("")
    lines.append("Không phải lời khuyên đầu tư. \u2014 TA hệ thống (raw)")
    return "\n".join(lines)


def post_combined_ta(cfg, records, *, telegram=None, state_path=None):
    """Dang tin TA tong hop 3 symbol len Aura (Rule 112).

    Dedup theo stamp chu ky cua XAUUSD (khoa "COMBINED"). Loi gui
    khong bao gio raise. Tra {"posted", "stamp", "note"}."""
    try:
        records = records or {}
        xau = records.get("XAUUSD")
        if not isinstance(xau, dict):
            return {"posted": False, "stamp": None,
                    "note": "no xauusd record"}
        stamp = str(xau.get("stamp") or "")
        if not stamp:
            return {"posted": False, "stamp": None, "note": "no stamp"}
        enabled, chat_id = _raw_post_cfg(cfg)
        if not enabled:
            return {"posted": False, "stamp": stamp,
                    "note": "ta_raw_post disabled"}
        if not telegram_mod.telegram_enabled(cfg):
            return {"posted": False, "stamp": stamp,
                    "note": "telegram disabled"}
        path = Path(state_path) if state_path is not None \
            else _default_state_path()
        marks = _load_state(path)
        if marks.get("COMBINED") == stamp:
            return {"posted": False, "stamp": stamp,
                    "note": "already posted"}
        text = format_combined_ta_post(records)
        try:
            if telegram is not None:
                sent = bool(telegram(text))
            else:
                sent = bool(telegram_mod.send_message(
                    text, chat_id=chat_id, cfg=cfg, parse_mode="HTML"))
        except Exception as exc:  # noqa: BLE001
            print(f"CANH BAO ta-combined-post: gui that bai ({exc}).")
            return {"posted": False, "stamp": stamp,
                    "note": f"send failed: {exc}"[:200]}
        if not sent:
            print("CANH BAO ta-combined-post: gui that bai "
                  f"(stamp {stamp}).")
            return {"posted": False, "stamp": stamp,
                    "note": "send failed"}
        marks["COMBINED"] = stamp
        _save_state(path, marks)
        return {"posted": True, "stamp": stamp, "note": "posted"}
    except Exception as exc:  # noqa: BLE001
        print(f"CANH BAO ta-combined-post: loi ({exc}).")
        return {"posted": False, "stamp": None,
                "note": f"error: {exc}"[:200]}
