"""Nhan dinh co ban (PTCB) theo desk + tong hop Yuling (PTKT + PTCB).

Yuling la nguoi tong hop cuoi: tin hieu ky thuat (PTKT) chi duoc
thanh lenh khi co nhan dinh co ban (PTCB) moi cua desk do dong
thuan hoac khong mau thuan manh. PTCB mot minh KHONG bao gio tao
lenh vao (TA HOLD thi CHO du PTCB co manh den dau).

Nhan dinh luu o decisions/fundamental-verdicts.json (goc repo, cung
quy uoc duong dan nhu decisions.py / killswitch.py: goc repo =
parents[2] cua file nay). File nay la file RUNTIME (nhan dinh moi
theo ngay) — khong commit.

Quy tac tong hop (xem docs/trading-principles.md, muc 37):
  PTKT BUY + PTCB buy tin cay cao -> MUA size 1.0
  PTKT BUY + PTCB buy tin cay thap / neutral -> MUA size 0.5
  PTKT BUY + PTCB sell tin cay cao -> KHONG MUA (chan), size 0
  PTKT BUY + PTCB sell tin cay thap -> MUA size 0.5 (canh bao)
  PTKT SELL doi xung. PTKT HOLD + PTCB bat ky -> CHO, size 0.
  PTCB thieu hoac qua han: size 0.5 theo PTKT; neu require_fa thi
  chan (KHONG MUA, size 0, blocked True).
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from .i18n import tprint

DESKS = ("forex", "xauusd", "crypto", "us_securities", "oil")
DIRECTIONS = ("buy", "sell", "neutral")
TA_ACTIONS = ("BUY", "SELL", "HOLD")

VERDICT_STORE = (Path(__file__).resolve().parents[2] / "decisions"
                 / "fundamental-verdicts.json")

DEFAULT_SYNTHESIS = {"verdict_max_age_hours": 24, "require_fa": False,
                     "fa_high_confidence": 0.6}


def _synthesis_cfg(cfg):
    """Muc `synthesis:` trong config, gop voi mac dinh."""
    merged = dict(DEFAULT_SYNTHESIS)
    merged.update((cfg or {}).get("synthesis") or {})
    return merged


def _parse_created_utc(value, field="created_utc"):
    """Parse ISO timestamp thanh datetime UTC; loi thi ValueError ro rang."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} khong phai chuoi ISO hop le: {value!r}")
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(
            f"{field} khong doc duoc (can ISO, vd 2026-11-27T10:00:00Z): "
            f"{value!r}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _now_utc_iso():
    return datetime.now(timezone.utc).isoformat()


def validate_verdict(data):
    """Kiem tra 1 nhan dinh PTCB, tra dict da chuan hoa.

    Schema: {desk, analyst, direction: buy|sell|neutral,
    confidence: float 0..1, drivers: [str], risks: [str], note: str,
    created_utc: ISO timestamp, news_impacts: [muc tac dong tung tin]
    (tuy chon, vang mat -> []), symbol: str (tuy chon, muc 90 —
    verdict theo tung symbol; vang mat = verdict cap desk)}. Thieu
    created_utc thi dien gio UTC hien tai. Bat ky loi nao cung raise
    ValueError voi thong bao ro rang (khong traceback o CLI —
    cmd_verdict bat va in sach).
    """
    if not isinstance(data, dict):
        raise ValueError("Nhan dinh phai la 1 object JSON (dict), "
                         f"nhan {type(data).__name__}.")
    desk = data.get("desk")
    if not isinstance(desk, str) or desk not in DESKS:
        raise ValueError(
            f"desk khong hop le: {desk!r} (chon trong {list(DESKS)})")
    analyst = data.get("analyst")
    if not isinstance(analyst, str) or not analyst.strip():
        raise ValueError("Thieu analyst (ten nguoi dua nhan dinh, vd "
                         "'Yuling Pan').")
    direction = data.get("direction")
    if not isinstance(direction, str) or direction not in DIRECTIONS:
        raise ValueError(
            f"direction khong hop le: {direction!r} "
            f"(chon buy | sell | neutral)")
    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise ValueError(
            f"confidence phai la so 0..1, nhan {confidence!r}")
    confidence = float(confidence)
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(
            f"confidence phai trong 0..1, nhan {confidence!r}")
    drivers = data.get("drivers", [])
    if not isinstance(drivers, list):
        raise ValueError(f"drivers phai la list, nhan {type(drivers).__name__}.")
    if not all(isinstance(d, str) for d in drivers):
        raise ValueError("drivers phai la list cac chuoi.")
    risks = data.get("risks", [])
    if not isinstance(risks, list):
        raise ValueError(f"risks phai la list, nhan {type(risks).__name__}.")
    if not all(isinstance(r, str) for r in risks):
        raise ValueError("risks phai la list cac chuoi.")
    note = data.get("note", "")
    if not isinstance(note, str):
        raise ValueError(f"note phai la chuoi, nhan {type(note).__name__}.")
    created = data.get("created_utc")
    if created is None:
        created_utc = _now_utc_iso()
    else:
        created_utc = _parse_created_utc(created).isoformat()
    news_impacts = _validate_news_impacts(data.get("news_impacts"))
    cleaned = {"desk": desk, "analyst": analyst.strip(),
               "direction": direction, "confidence": confidence,
               "drivers": list(drivers), "risks": list(risks),
               "note": note, "created_utc": created_utc,
               "news_impacts": news_impacts}
    # Symbol (tuy chon, muc 90 — verdict theo tung symbol): verdict
    # mang ca desk (desk so huu) lan symbol (vd BTCUSD thuoc desk
    # crypto). Thieu -> verdict cap desk nhu cu (khong them khoa,
    # dict tra ve giu nguyen dang cu). Co -> chuan hoa viet hoa.
    symbol = data.get("symbol")
    if symbol is not None:
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError(
                f"symbol khong hop le: {symbol!r} (chuoi khong rong, "
                "vd 'BTCUSD'; bo qua neu la verdict cap desk)")
        cleaned["symbol"] = symbol.strip().upper()
    return cleaned


def _validate_news_impacts(value):
    """Kiem tra nhan dinh tac dong tung tin (per-item impact verdict).

    Schema moi muc: {news_id: str khong rong, impact:
    positive|negative|neutral, direction: buy|sell|neutral,
    confidence: so 0..1, summary: str (duoc rong), affected_symbol:
    str hoac None}. Vang mat -> []. Muc nao sai thi ValueError —
    ca verdict bi loai, khong luu gi (chat nhu validation verdict
    desk). news_id la van CHAP NHAN (verdict co the nhac tin chua
    co tren feed — luc gan len the thi chi khong khop the nao).
    Truong "verdict_created_utc" trong muc (neu co) phai la chuoi
    ISO, duoc giu nguyen; vang mat thi luc gan the, the se lay
    created_utc cua verdict.
    """
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(
            f"news_impacts phai la list, nhan {type(value).__name__}.")
    cleaned = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError(
                "moi muc news_impacts phai la 1 object JSON (dict), "
                f"nhan {type(item).__name__}.")
        news_id = item.get("news_id")
        if not isinstance(news_id, str) or not news_id.strip():
            raise ValueError("moi muc news_impacts can news_id "
                             "(chuoi khong rong, id cua tin trong "
                             "briefing/feed).")
        impact = item.get("impact")
        if impact not in ("positive", "negative", "neutral"):
            raise ValueError(
                f"news_impacts impact khong hop le: {impact!r} "
                "(chon positive | negative | neutral)")
        direction = item.get("direction")
        if direction not in DIRECTIONS:
            raise ValueError(
                f"news_impacts direction khong hop le: {direction!r} "
                "(chon buy | sell | neutral)")
        confidence = item.get("confidence")
        if (isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))):
            raise ValueError(
                "news_impacts confidence phai la so 0..1, "
                f"nhan {confidence!r}")
        confidence = float(confidence)
        if not 0.0 <= confidence <= 1.0:
            raise ValueError(
                "news_impacts confidence phai trong 0..1, "
                f"nhan {confidence!r}")
        summary = item.get("summary", "")
        if not isinstance(summary, str):
            raise ValueError(
                "news_impacts summary phai la chuoi, "
                f"nhan {type(summary).__name__}.")
        affected = item.get("affected_symbol")
        if affected is not None and not isinstance(affected, str):
            raise ValueError(
                "news_impacts affected_symbol phai la chuoi hoac null, "
                f"nhan {affected!r}")
        entry = {"news_id": news_id, "impact": impact,
                 "direction": direction, "confidence": confidence,
                 "summary": summary, "affected_symbol": affected}
        created = item.get("verdict_created_utc")
        if created is not None:
            entry["verdict_created_utc"] = (
                _parse_created_utc(created, "verdict_created_utc")
                .isoformat())
        cleaned.append(entry)
    return cleaned


def _store_path(path=None):
    return Path(path) if path is not None else VERDICT_STORE


def _verdict_key(verdict):
    """Khoa luu tru cua 1 verdict (muc 90): symbol (viet hoa) neu
    verdict mang symbol, khong thi desk. Verdict cu (chi co desk)
    giu khoa desk nhu truoc — file kho cu doc len van dung."""
    return verdict.get("symbol") or verdict["desk"]


def load_verdicts(store_path=None):
    """Doc kho nhan dinh -> {khoa: verdict} (khoa = symbol neu
    verdict mang symbol, khong thi desk — xem _verdict_key). Moi
    khoa chi giu ban moi nhat. File chua co thi {}."""
    path = _store_path(store_path)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ValueError(f"Khong doc duoc kho nhan dinh {path}: {exc}")
    if isinstance(raw, dict) and isinstance(raw.get("verdicts"), list):
        items = raw["verdicts"]
    elif isinstance(raw, dict):
        items = list(raw.values())
    else:
        raise ValueError(f"Kho nhan dinh {path} sai dinh dang "
                         "(can object {desk: verdict} hoac "
                         "{'verdicts': [...]})")
    out = {}
    for item in items:
        verdict = validate_verdict(item)
        key = _verdict_key(verdict)
        if (key not in out or _parse_created_utc(verdict["created_utc"])
                > _parse_created_utc(out[key]["created_utc"])):
            out[key] = verdict
    return out


def _pick_desk(verdicts, desk):
    """Verdict dai dien cho 1 desk tu dict da doc: ban cap desk
    (khong symbol) neu co; khong thi verdict symbol MOI NHAT cua
    desk do; khong co gi thi None."""
    direct = verdicts.get(desk)
    if direct is not None and not direct.get("symbol"):
        return direct
    best = None
    for verdict in verdicts.values():
        if verdict.get("desk") != desk:
            continue
        if (best is None or _parse_created_utc(verdict["created_utc"])
                > _parse_created_utc(best["created_utc"])):
            best = verdict
    return best


def load_verdict(store_path, desk):
    """Nhan dinh moi nhat cua 1 desk, hoac None neu chua co.

    Ban cap desk (khong symbol) duoc uu tien; neu desk chi co
    verdict theo symbol (muc 90) thi tra ban symbol moi nhat cua
    desk — nguoi goi cap desk (tong hop, hien thi) van thay FA cua
    desk nhu cu."""
    return _pick_desk(load_verdicts(store_path), desk)


def load_verdict_for_symbol(store_path, symbol, desk=None):
    """Nhan dinh theo SYMBOL (muc 90): ban mang dung symbol do neu
    co; khong thi roi ve verdict cap desk cua `desk` (neu truyen);
    khong nua thi None. Live dung ham nay de moi symbol an theo
    dung verdict cua no."""
    verdicts = load_verdicts(store_path)
    if symbol:
        found = verdicts.get(str(symbol).strip().upper())
        if found is not None:
            return found
    if desk:
        return _pick_desk(verdicts, desk)
    return None


def save_verdict(verdict, store_path=None):
    """Luu 1 nhan dinh, gop theo khoa (_verdict_key: symbol neu co,
    khong thi desk), giu ban moi nhat moi khoa.

    Tra nhan dinh dang luu cho khoa do (co the la ban cu neu ban
    moi cu hon ban da luu)."""
    cleaned = validate_verdict(verdict)
    path = _store_path(store_path)
    verdicts = load_verdicts(path)
    key = _verdict_key(cleaned)
    current = verdicts.get(key)
    if current is None or (_parse_created_utc(cleaned["created_utc"])
                           > _parse_created_utc(current["created_utc"])):
        verdicts[key] = cleaned
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(verdicts, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return verdicts[key]


def synthesize(ta_action, fa_direction, fa_confidence, cfg, *,
               verdict_age_hours=None):
    """Tong hop Yuling: PTKT + PTCB -> khuyen nghi + he so size.

    ta_action: "BUY" | "SELL" | "HOLD". fa_direction: "buy" | "sell" |
    "neutral" | None (None = chua co PTCB). fa_confidence: float 0..1
    (None = 0.0). verdict_age_hours: tuoi cua nhan dinh PTCB (gio);
    None + co huong PTCB = tuoi khong ro, coi nhu PTCB co; None +
    khong co huong PTCB = chua co PTCB. Qua han verdict_max_age_hours
    thi coi nhu chua co PTCB. Tra dict {recommendation, size, blocked,
    rationale, fa_status}.
    """
    if not isinstance(ta_action, str):
        raise ValueError(f"ta_action khong hop le: {ta_action!r}")
    ta = ta_action.strip().upper()
    if ta not in TA_ACTIONS:
        raise ValueError(f"ta_action khong hop le: {ta_action!r} "
                         "(chon BUY | SELL | HOLD)")
    fa = None
    if fa_direction is not None:
        if not isinstance(fa_direction, str):
            raise ValueError(f"fa_direction khong hop le: {fa_direction!r}")
        fa = fa_direction.strip().lower()
        if fa not in DIRECTIONS:
            raise ValueError(f"fa_direction khong hop le: {fa_direction!r} "
                             "(chon buy | sell | neutral)")
    if fa_confidence is None:
        conf = 0.0
    else:
        if isinstance(fa_confidence, bool) or not isinstance(
                fa_confidence, (int, float)):
            raise ValueError(
                f"fa_confidence phai la so 0..1, nhan {fa_confidence!r}")
        conf = float(fa_confidence)
        if not 0.0 <= conf <= 1.0:
            raise ValueError(
                f"fa_confidence phai trong 0..1, nhan {conf!r}")
    syn = _synthesis_cfg(cfg)
    max_age = float(syn.get("verdict_max_age_hours", 24))
    require_fa = bool(syn.get("require_fa", False))
    high_conf = float(syn.get("fa_high_confidence", 0.6))

    fa_label = f"{fa} (confidence {conf:g})" if fa is not None else "none"
    base = f"TA: {ta}; FA: {fa_label}"

    # PTCB thieu hoac qua han -> coi nhu chua co PTCB moi.
    missing = fa is None
    stale = False
    if (fa is not None and verdict_age_hours is not None
            and float(verdict_age_hours) > max_age):
        missing, stale = True, True
    if missing:
        fa_status = "stale" if stale else "missing"
        age_note = (f"verdict older than {max_age:g}h" if stale
                    else f"no fresh verdict within {max_age:g}h")
        rationale = (f"{base} — no fresh FA verdict ({age_note}); "
                     "TA only, half size." if ta != "HOLD"
                     else f"{base} — no fresh FA verdict ({age_note}); "
                     "TA HOLD, so wait.")
        if ta == "HOLD":
            return {"recommendation": "CHO", "size": 0.0, "blocked": False,
                    "rationale": rationale, "fa_status": fa_status}
        if require_fa:
            return {"recommendation": "KHONG MUA", "size": 0.0,
                    "blocked": True,
                    "rationale": rationale + " Fresh FA verdict required "
                    "(require_fa), so blocked from entering.",
                    "fa_status": fa_status}
        rec = "MUA" if ta == "BUY" else "BAN"
        return {"recommendation": rec, "size": 0.5, "blocked": False,
                "rationale": rationale, "fa_status": fa_status}

    # PTCB co va con moi.
    if ta == "HOLD":
        return {"recommendation": "CHO", "size": 0.0, "blocked": False,
                "rationale": base + " — TA HOLD, so wait; FA alone "
                "never triggers an entry.",
                "fa_status": "ok"}
    aligned = (ta == "BUY" and fa == "buy") or (ta == "SELL" and fa == "sell")
    opposed = (ta == "BUY" and fa == "sell") or (ta == "SELL" and fa == "buy")
    rec = "MUA" if ta == "BUY" else "BAN"
    if aligned:
        if conf >= high_conf:
            return {"recommendation": rec, "size": 1.0, "blocked": False,
                    "rationale": base + " — TA and FA strongly agree, "
                    "full size.",
                    "fa_status": "ok"}
        return {"recommendation": rec, "size": 0.5, "blocked": False,
                "rationale": base + " — TA and FA agree but confidence "
                "is low, half size.",
                "fa_status": "ok"}
    if opposed:
        if conf >= high_conf:
            return {"recommendation": "KHONG MUA", "size": 0.0,
                    "blocked": True,
                    "rationale": base + " — FA strongly conflicts with "
                    "TA, blocked from entering.",
                    "fa_status": "ok"}
        return {"recommendation": rec, "size": 0.5, "blocked": False,
                "rationale": base + " — warning: FA opposes TA but "
                "confidence is low, half size.",
                "fa_status": "ok"}
    # FA neutral.
    return {"recommendation": rec, "size": 0.5, "blocked": False,
            "rationale": base + " — FA neutral, TA leads, "
            "half size.",
            "fa_status": "ok"}


def _verdict_age_hours(verdict, now=None):
    """Tuoi cua nhan dinh (gio) tinh tu created_utc; None neu khong co."""
    if verdict is None:
        return None
    now = now or datetime.now(timezone.utc)
    created = _parse_created_utc(verdict["created_utc"])
    return (now - created).total_seconds() / 3600.0


def cmd_verdict(cfg, file, *, store_path=None, news_card_store=None):
    """Luu nhan dinh PTCB tu file JSON. Tra 0 neu luu duoc, 1 neu loi.

    File chua 1 nhan dinh hoac {"verdicts": [...]}. Loi doc file hay
    nhan dinh khong hop le deu in thong bao tieng Viet ro rang (khong
    traceback) va tra 1; khong luu gi khi co loi.

    Sau moi verdict duoc luu, nhan dinh tac dong tung tin cua no
    (news_impacts) duoc gan len the tin (NewsCardStore.attach_impacts)
    — CHI hien thi tren feed tin, KHONG gui Telegram o day (Telegram
    chi gui qua duong dang bai `synthesize --publish`, xem posts.py).
    Gan len the loi thi chi in canh bao, khong lam hong viec luu
    verdict. news_card_store: diem tiem cho test; mac dinh dung kho
    decisions/news-cards.json.
    """
    path = Path(file)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        tprint("term.muse.file_not_found", cfg, file=file)
        return 1
    except (OSError, ValueError) as exc:
        tprint("term.cli.verdict_read_error", cfg, file=file, exc=exc)
        return 1
    if isinstance(raw, dict) and isinstance(raw.get("verdicts"), list):
        items = raw["verdicts"]
    elif isinstance(raw, dict):
        items = [raw]
    else:
        tprint("term.cli.verdict_bad_shape", cfg)
        return 1
    if not items:
        tprint("term.cli.verdict_empty", cfg)
        return 1
    try:
        verdicts = [validate_verdict(item) for item in items]
    except ValueError as exc:
        tprint("term.cli.verdict_invalid", cfg, exc=exc)
        return 1
    store = _store_path(store_path)
    for verdict in verdicts:
        save_verdict(verdict, store)
        tprint("term.cli.verdict_saved", cfg, desk=verdict['desk'], analyst=verdict['analyst'], direction=verdict['direction'], confidence=f"{verdict['confidence']:g}")
        if verdict.get("news_impacts"):
            try:
                from .newsfeed import NewsCardStore
                cards = (news_card_store if news_card_store is not None
                         else NewsCardStore())
                matched = cards.attach_impacts(
                    verdict["news_impacts"], verdict["created_utc"])
                if matched:
                    tprint("term.muse.impacts_attached", cfg, matched=matched)
            except Exception as exc:  # noqa: BLE001 — gan the loi thi bao, khong hong verdict
                tprint("term.muse.impacts_attach_warn", cfg, exc=exc)
    tprint("term.cli.verdict_store", cfg, store=store)
    return 0


def cmd_synthesize(cfg, desk="forex", symbol=None, *, store_path=None,
                   out_path=None, feed_factory=None, publish=False,
                   post_store=None, posts_path=None,
                   news_card_store=None, test_mode=None):
    """Tong hop Yuling cho 1 desk: PTKT tu feed + PTCB da luu.

    In khuyen nghi moi symbol (recommendation, he so size, rationale
    ghi ca PTKT + PTCB) va luu JSON ra
    decisions/synthesis-<YYYYMMDD>.json (hoac out_path neu truyen).
    Tren may khong co MT5 (provider mt5) thi bao loi sach, tra 1,
    khong traceback. Tra 0 neu xong.

    publish=True: dang them 1 bai phan tich / symbol (xem posts.py):
    ket luan BUY/SELL khi PTKT co huong va khong bi chan, NEUTRAL khi
    HOLD hoac bi chan; bai BUY/SELL thi gui tom tat qua Telegram.
    post_store (PostStore) hoac posts_path (duong dan file kho) chi
    dung cho test; mac dinh dung kho decisions/analysis-posts.json.
    news_card_store: kho the tin (chi dung cho test); mac dinh dung
    kho decisions/news-cards.json — de tim tier cua tin khi xet
    nhan dinh tac dong tung tin cho bai dang.
    test_mode: che do TEST cho lan dang nay (None = doc
    `news.test_mode` trong cfg; True = bat — moi tin co verdict tac
    dong deu duoc dang + gui Telegram, bai danh dau [TEST]).
    Loi dang bai chi in canh bao, khong lam hong ket qua tong hop.
    """
    cfg = cfg or {}
    if desk not in DESKS:
        tprint("term.cli.synth_bad_desk", cfg, desk=desk, desks=list(DESKS))
        return 1
    if symbol:
        symbols = [symbol]
    else:
        symbols = list((cfg.get("data", {}).get("symbols", {}) or {})
                       .get(desk) or [])
    if not symbols:
        tprint("term.cli.synth_no_symbols", cfg, desk=desk)
        return 1
    try:
        verdicts = load_verdicts(store_path)
    except ValueError as exc:
        tprint("term.cli.error", cfg, exc=exc)
        return 1
    verdict = _pick_desk(verdicts, desk)
    age = _verdict_age_hours(verdict)
    fa_direction = verdict["direction"] if verdict else None
    fa_confidence = verdict["confidence"] if verdict else None

    from .data.providers import build_feed
    from .signals import generate_signals

    results, errors = [], []
    for sym in symbols:
        feed = None
        try:
            if feed_factory is not None:
                feed = feed_factory(sym)
            else:
                feed = build_feed(cfg, desk, symbol=sym)
            bars = feed.bars(60)
            sig = generate_signals(desk, bars, symbol=sym, cfg=cfg)
            ta_action = sig["action"]
            ta_reason = sig.get("reason") or ""
            ta_levels = sig.get("levels") or {}
        except (ImportError, ConnectionError, ValueError) as exc:
            tprint("term.cli.symbol_error", cfg, symbol=sym, exc=exc)
            errors.append({"symbol": sym, "error": str(exc)})
            continue
        except Exception as exc:  # noqa: BLE001 — 1 symbol loi khong crash
            tprint("term.cli.symbol_error", cfg, symbol=sym, exc=exc)
            errors.append({"symbol": sym, "error": str(exc)})
            continue
        finally:
            close = getattr(feed, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — dong feed loi thi thoi
                    pass
        try:
            syn = synthesize(ta_action, fa_direction, fa_confidence, cfg,
                             verdict_age_hours=age)
        except ValueError as exc:
            tprint("term.cli.symbol_error", cfg, symbol=sym, exc=exc)
            errors.append({"symbol": sym, "error": str(exc)})
            continue
        entry = {"symbol": sym, "desk": desk, "ta_action": ta_action,
                 "fa_direction": fa_direction,
                 "fa_confidence": fa_confidence,
                 "fa_status": syn["fa_status"],
                 "recommendation": syn["recommendation"],
                 "size": syn["size"], "blocked": syn["blocked"],
                 "rationale": syn["rationale"]}
        results.append(entry)
        tprint("term.cli.synth_line", cfg, sym=sym, ta=ta_action, rec=syn['recommendation'], size=f"{syn['size']:g}", rationale=syn['rationale'])
        if publish:
            try:
                from .posts import PostStore, publish_synthesis_post
                store = (post_store if post_store is not None
                         else PostStore(posts_path))
                post, created = publish_synthesis_post(
                    store, cfg, desk, sym, ta_action, ta_reason,
                    ta_levels, verdict, syn,
                    verdicts=list(verdicts.values()),
                    news_card_store=news_card_store,
                    test_mode=test_mode)
                if created:
                    tprint("term.cli.synth_post_created", cfg, post=post['id'], sym=sym, action=post['action'])
                else:
                    tprint("term.cli.synth_post_exists", cfg, post=post['id'], sym=sym, action=post['action'])
            except Exception as exc:  # noqa: BLE001 — loi dang bai khong hong tong hop
                tprint("term.cli.synth_post_warn", cfg, sym=sym, exc=exc)
    out = {
        "date": datetime.now(timezone.utc).strftime("%Y%m%d"),
        "desk": desk,
        "verdict": verdict,
        "results": results,
        "errors": errors,
    }
    out_file = (Path(out_path) if out_path is not None
                else Path(__file__).resolve().parents[2] / "decisions"
                / f"synthesis-{out['date']}.json")
    try:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(json.dumps(out, ensure_ascii=False, indent=2),
                            encoding="utf-8")
    except OSError as exc:
        tprint("term.cli.synth_write_error", cfg, path=out_file, exc=exc)
        return 1
    tprint("term.cli.synth_saved", cfg, path=out_file)
    if errors:
        tprint("term.cli.synth_errors", cfg, failed=len(errors), total=len(symbols))
        return 1
    return 0
