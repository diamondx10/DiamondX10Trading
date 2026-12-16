"""Tu dong keo verdict PTCB tu kho GitHub (verdicts/) — muc 80,
mo rong theo symbol o muc 90, thu hep theo tap live o muc 93.

May Windows cua Phu chay 2 lenh moi:
- `verdict-pull`: git pull trong thu muc repo (loi thi van dung file
  local + canh bao), chon file verdict moi nhat, kiem tra bang
  `validate_verdict` roi nap vao kho
  `decisions/fundamental-verdicts.json` qua dung duong luu cua
  `verdict --file` (`save_verdict`). Khong can MT5.
  Mac dinh (khong --desk/--symbol): keo verdict cua cac symbol
  DUOC LIVE (live.enabled_symbols — muc 93, v58: XAUUSD / EURUSD
  / BTCUSD; xem `watched_symbols`) tu file
  verdicts/<symbol-thuong>-latest.json (muc 90, moi symbol 1
  verdict rieng). --desk X thi keo kieu cu theo desk (file
  verdicts/<desk>-latest.json); --symbol Y thi chi keo 1 symbol.
- `verdict-watch`: lap vo han. Mac dinh keo MO 30 phut (moi moc
  :00/:30) cho moi symbol trong config — crypto giao dich 24/7 nen khong the
  ngu theo gio thi truong nhu truoc. Truyen --desk thi giu hanh vi
  cu: chi keo tai cac slot dong bo gio thi truong XAUUSD (v52, muc
  88): pre-open Chu nhat 22:30 UTC (mua dong) / 21:30 UTC (mua he),
  trong phien moi 30 phut tu Chu nhat 23:30 UTC (dong) / 22:30 UTC
  (he) den Thu sau 21:30 UTC (dong) / 20:30 UTC (he), post-close
  Thu sau 22:30 UTC (dong) / 21:30 UTC (he) — 239/tuan; ngoai slot
  thi ngu yen toi slot ke tiep. Cua DST My tu dong (EDT bat dau
  14/03/2027).
  Kho verdict tren GitHub do script `gen-verdict.py` tren
  VM cap nhat (xem docs/verdict-auto.md).

Thu tu uu tien khi chon file (desk xauusd): `xauusd-latest.json`
neu co; khong thi file dated `xauusd-YYYYMMDD-HHMM.json` moi nhat
cua hom nay (UTC); khong thi file dated moi nhat noi chung. File
theo symbol cung thu tu do voi stem = symbol viet thuong.
`save_verdict` chi ghi de khi verdict keo ve moi hon ban da luu
nen verdict cu trong kho khong bao gio bi ghi de bang ban cu hon.
"""
import json
import re
import subprocess
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path

from .i18n import tprint
from .live import live_enabled_symbols
from .synthesis import _parse_created_utc, save_verdict, validate_verdict

REPO_ROOT = Path(__file__).resolve().parents[2]
VERDICT_DIRNAME = "verdicts"
GIT_PULL_TIMEOUT_SECONDS = 60

_DATED_RE = re.compile(r"^(?P<desk>[a-z_]+)-(?P<stamp>\d{8}-\d{4})\.json$")
_SYMBOL_DATED_RE = re.compile(
    r"^(?P<stem>[a-z0-9]+)-(?P<stamp>\d{8}-\d{4})\.json$")

# Slot keo verdict — dong bo voi gio thi truong XAUUSD (v52, muc 88;
# thay ke hoach 18 slot va 27 slot). Quy tac noi bang gio dia phuong
# New York (co dinh quanh nam; chi do lech UTC doi theo DST): mo
# tuan Chu nhat 17:30 ET (pre-open), trong phien Chu nhat 18:30 ET
# den Thu sau 16:30 ET moi :00/:30, dong tuan Thu sau 17:30 ET
# (post-close) — 239/tuan; khong co slot ngay Thu bay / ngay Chu
# nhat (thi truong dong). Mua dong (EST, UTC-5): pre-open Chu nhat
# 22:30 UTC, trong phien Chu nhat 23:30 -> Thu sau 21:30 UTC,
# post-close Thu sau 22:30 UTC. Mua he (EDT, UTC-4): pre-open Chu
# nhat 21:30 UTC, trong phien Chu nhat 22:30 -> Thu sau 20:30 UTC,
# post-close Thu sau 21:30 UTC. Mirror cua quy tac trong
# gen-verdict.py (may VM) — giu hai cho dong bo.
def _nth_weekday_of_month(year, month, weekday, n):
    """Ngay cua `weekday` (Mon=0..Sun=6) thu n trong thang."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7
                             + 7 * (n - 1))


def is_us_dst(now):
    """True neu gio mien Dong My dang la daylight time tai `now` (UTC).

    US DST: Chu nhat thu 2 thang 3 07:00 UTC -> Chu nhat dau tien
    thang 11 06:00 UTC. Lan doi ke tiep: EDT bat dau 14/03/2027,
    ket thuc 07/11/2027. Tu dong theo ngay chay, khong can sua tay.
    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    year = now.year
    start = datetime.combine(
        _nth_weekday_of_month(year, 3, 6, 2), dtime(7, 0),
        tzinfo=timezone.utc)
    end = datetime.combine(
        _nth_weekday_of_month(year, 11, 6, 1), dtime(6, 0),
        tzinfo=timezone.utc)
    return start <= now < end


def _us_eastern_offset(now):
    """Do lech UTC cua gio mien Dong My tai `now` (-4h EDT, -5h EST)."""
    return timedelta(hours=-4 if is_us_dst(now) else -5)


def verdict_slot_kind(now=None):
    """Slot verdict nao `now` roi vao: "pre-open" / "in-session" /
    "post-close", hoac None neu ngoai slot.

    Luot chay co the no som toi 5 phut: tinh la trong slot khi ranh
    :00/:30 GAN NHAT (UTC) roi vao slot (hoa len khi dung giua).
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    minutes = now.hour * 60 + now.minute
    boundary = ((minutes + 15) // 30) * 30
    day = now.date()
    if boundary >= 24 * 60:
        boundary -= 24 * 60
        day = day + timedelta(days=1)
    bdt = datetime.combine(day, dtime(boundary // 60, boundary % 60),
                           tzinfo=timezone.utc)
    et = bdt + _us_eastern_offset(bdt)
    days_since_sunday = (et.weekday() + 1) % 7  # Sunday -> 0
    week_start = (et - timedelta(days=days_since_sunday)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    mins = int((et - week_start).total_seconds() // 60)
    if mins == 17 * 60 + 30:  # Sunday 17:30 ET
        return "pre-open"
    if mins == 5 * 1440 + 17 * 60 + 30:  # Friday 17:30 ET
        return "post-close"
    if 18 * 60 + 30 <= mins <= 5 * 1440 + 16 * 60 + 30:
        return "in-session"  # Sun 18:30 ET .. Fri 16:30 ET
    return None


def is_verdict_slot(now=None):
    """True neu `now` nam trong slot verdict (xem verdict_slot_kind)."""
    return verdict_slot_kind(now) is not None


def _verdict_dir(repo_dir):
    return Path(repo_dir) / VERDICT_DIRNAME


def _latest_name(desk):
    return f"{desk}-latest.json"


def _parse_stamp(stamp):
    """'YYYYMMDD-HHMM' -> datetime UTC; sai dinh dang thi None."""
    try:
        return datetime.strptime(stamp, "%Y%m%d-%H%M").replace(
            tzinfo=timezone.utc)
    except ValueError:
        return None


def pick_verdict_file(repo_dir, desk="xauusd", now=None):
    """File verdict moi nhat cua desk, hoac None neu khong co file nao.

    Uu tien: latest -> dated moi nhat hom nay (UTC) -> dated moi nhat.
    """
    vdir = _verdict_dir(repo_dir)
    latest = vdir / _latest_name(desk)
    if latest.is_file():
        return latest
    if not vdir.is_dir():
        return None
    dated = []
    for path in vdir.iterdir():
        match = _DATED_RE.fullmatch(path.name)
        if match is None or match.group("desk") != desk:
            continue
        stamp = _parse_stamp(match.group("stamp"))
        if stamp is not None and path.is_file():
            dated.append((stamp, path))
    if not dated:
        return None
    today = (now or datetime.now(timezone.utc)).date()
    today_files = [(s, p) for (s, p) in dated if s.date() == today]
    pool = today_files or dated
    return max(pool, key=lambda item: item[0])[1]


def symbol_stem(symbol):
    """Stem ten file verdict cua 1 symbol: viet thuong (XAUUSD ->
    xauusd, UKOIL -> ukoil). File tren GitHub: verdicts/<stem>-
    latest.json + verdicts/<stem>-YYYYMMDD-HHMM.json (muc 90)."""
    return str(symbol).strip().lower()


def pick_symbol_verdict_file(repo_dir, symbol, now=None):
    """File verdict moi nhat cua 1 SYMBOL, hoac None.

    Cung thu tu uu tien nhu pick_verdict_file: <stem>-latest.json
    -> dated moi nhat hom nay (UTC) -> dated moi nhat noi chung.
    """
    stem = symbol_stem(symbol)
    vdir = _verdict_dir(repo_dir)
    latest = vdir / f"{stem}-latest.json"
    if latest.is_file():
        return latest
    if not vdir.is_dir():
        return None
    dated = []
    for path in vdir.iterdir():
        match = _SYMBOL_DATED_RE.fullmatch(path.name)
        if match is None or match.group("stem") != stem:
            continue
        stamp = _parse_stamp(match.group("stamp"))
        if stamp is not None and path.is_file():
            dated.append((stamp, path))
    if not dated:
        return None
    today = (now or datetime.now(timezone.utc)).date()
    today_files = [(s, p) for (s, p) in dated if s.date() == today]
    pool = today_files or dated
    return max(pool, key=lambda item: item[0])[1]


def configured_symbols(cfg, desk=None):
    """Danh sach (desk, symbol) theo config data.symbols — thu tu
    desk theo fund.desks truoc, cac desk con lai theo thu tu trong
    data.symbols. desk != None thi chi lay symbol cua desk do."""
    data_symbols = (cfg.get("data") or {}).get("symbols") or {}
    if desk is not None:
        return [(desk, s) for s in data_symbols.get(desk) or []]
    fund_desks = list(((cfg.get("fund") or {}).get("desks") or {}).keys())
    ordered = [d for d in fund_desks if d in data_symbols]
    ordered += [d for d in data_symbols if d not in ordered]
    out = []
    for d in ordered:
        out.extend((d, s) for s in data_symbols.get(d) or [])
    return out


def watched_symbols(cfg, desk=None):
    """Danh sach (desk, symbol) ma verdict-pull-all / verdict-watch
    mac dinh keo (muc 93, v58).

    desk != None (lenh tay cua nguoi van hanh): giu nguyen
    configured_symbols cua desk do — override, khong loc. desk =
    None: chi cac symbol DUOC LIVE (live.enabled_symbols, muc 91)
    — tu v58 he thong chay chi con 3 symbol da xac nhan tren
    Exness (XAUUSD / EURUSD / BTCUSD) nen watch chi keo verdict
    cua chung; symbol khac van o trong data.symbols (data +
    backtest + nghien cuu) nhung khong sinh verdict nua nen khong
    keo. Config cu khong co khoa enabled_symbols (hoac de rong)
    thi khong loc — keo moi symbol da cau hinh nhu truoc (tuong
    thich nguoc)."""
    pairs = configured_symbols(cfg, desk=desk)
    if desk is not None:
        return pairs
    enabled = live_enabled_symbols(cfg)
    if enabled is None:
        return pairs
    return [(d, s) for (d, s) in pairs if s in enabled]


def next_verdict_slot(now):
    """Slot keo tiep theo (datetime UTC), luon > now.

    Ham thuan (pure) de test: now la datetime co tz UTC. Quet ranh
    :00/:30 ke tiep (toi da 8 ngay) theo quy tac gio thi truong
    (verdict_slot_kind) — khong con danh sach co dinh.
    """
    base = now.replace(second=0, microsecond=0)
    minutes = base.hour * 60 + base.minute
    boundary = ((minutes // 30) + 1) * 30
    day = base.date()
    if boundary >= 24 * 60:
        boundary -= 24 * 60
        day = day + timedelta(days=1)
    cand = datetime.combine(day, dtime(boundary // 60, boundary % 60),
                            tzinfo=timezone.utc)
    for _ in range(8 * 48):
        if is_verdict_slot(cand):
            return cand
        cand += timedelta(minutes=30)
    raise RuntimeError("no verdict slot in the next 8 days")


def _git_pull(repo_dir, run=None):
    """git pull trong repo_dir. Tra (ok, detail). Khong bao gio raise."""
    runner = run or subprocess.run
    try:
        result = runner(["git", "pull"], cwd=str(repo_dir),
                        capture_output=True, text=True,
                        timeout=GIT_PULL_TIMEOUT_SECONDS)
    except FileNotFoundError:
        return False, "git not found"
    except Exception as exc:  # noqa: BLE001 — het gio / loi chay deu la
        # pull hong, phan tren tu quyet dinh dung file local.
        return False, str(exc)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        return False, detail or f"exit {result.returncode}"
    lines = (result.stdout or "").strip().splitlines()
    return True, lines[-1] if lines else "up to date"


def _store_verdict_file(cfg, path, store_path):
    """Doc + validate + luu 1 file verdict vao kho. Tra 0 neu nap
    duoc (ke ca truong hop kho da co ban moi hon), 1 neu loi."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        tprint("term.cli.verdict_pull_invalid", cfg, source=str(path),
               exc=exc)
        return 1
    try:
        verdict = validate_verdict(raw)
    except ValueError as exc:
        tprint("term.cli.verdict_pull_invalid", cfg, source=str(path),
               exc=exc)
        return 1
    stored = save_verdict(verdict, store_path)
    if _parse_created_utc(stored["created_utc"]) > \
            _parse_created_utc(verdict["created_utc"]):
        tprint("term.cli.verdict_pull_kept_newer", cfg,
               stored=stored["created_utc"], source=str(path))
        return 0
    label = verdict.get("symbol") or verdict["desk"]
    tprint("term.cli.verdict_pull_ok", cfg, desk=label,
           direction=verdict["direction"],
           confidence=f"{verdict['confidence']:g}", source=str(path))
    return 0


def cmd_verdict_pull(cfg, desk="xauusd", repo=None, no_git=False, run=None,
                     store_path=None, now=None, symbol=None):
    """Keo 1 verdict moi nhat ve kho local. Tra 0 neu nap duoc, 1 neu loi.

    repo: thu muc repo (mac dinh REPO_ROOT). run: ham chay git pull
    (diem tiem cho test). store_path: kho verdict local (mac dinh
    decisions/fundamental-verdicts.json). symbol (muc 90): keo file
    verdict cua dung symbol do (verdicts/<stem>-latest.json) thay
    vi file cap desk.
    """
    repo_dir = Path(repo) if repo is not None else REPO_ROOT
    if not no_git:
        ok, detail = _git_pull(repo_dir, run=run)
        if not ok:
            tprint("term.cli.verdict_pull_git_failed", cfg, detail=detail)
    if symbol:
        path = pick_symbol_verdict_file(repo_dir, symbol, now=now)
        label = symbol_stem(symbol)
    else:
        path = pick_verdict_file(repo_dir, desk=desk, now=now)
        label = desk
    if path is None:
        tprint("term.cli.verdict_pull_none", cfg, desk=label,
               dir=str(_verdict_dir(repo_dir)))
        return 1
    return _store_verdict_file(cfg, path, store_path)


def cmd_verdict_pull_all(cfg, repo=None, no_git=False, run=None,
                         store_path=None, now=None, desk=None):
    """Keo verdict cua cac symbol DUOC WATCH (muc 90 + 93) — git
    pull 1 lan, roi tung symbol chon file rieng + luu vao kho
    (khoa theo symbol). Mac dinh (desk = None) chi keo cac symbol
    trong tap live (live.enabled_symbols — xem watched_symbols);
    desk != None thi chi keo cac symbol cua desk do (override cua
    nguoi van hanh, khong loc).

    Tra 0 neu it nhat 1 symbol nap duoc; 1 neu khong symbol nao co
    file. Loi 1 symbol khong chan cac symbol con lai."""
    repo_dir = Path(repo) if repo is not None else REPO_ROOT
    if not no_git:
        ok, detail = _git_pull(repo_dir, run=run)
        if not ok:
            tprint("term.cli.verdict_pull_git_failed", cfg, detail=detail)
    pairs = watched_symbols(cfg, desk=desk)
    stored = 0
    for _desk, symbol in pairs:
        path = pick_symbol_verdict_file(repo_dir, symbol, now=now)
        if path is None:
            tprint("term.cli.verdict_pull_none", cfg,
                   desk=symbol_stem(symbol),
                   dir=str(_verdict_dir(repo_dir)))
            continue
        if _store_verdict_file(cfg, path, store_path) == 0:
            stored += 1
    return 0 if stored else 1


def _next_pull_slot(now):
    """Moc keo verdict tiep theo: :06/:08/:21/:23/:36/:38/:51/:53
    UTC, luon > now.

    Canh theo lich FA nhanh (ong chu 2026-12-16): FA bat dau
    xx:01 (TA xx:00 len GitHub trong phut dau), verdict len
    GitHub khoang xx:06; keo luc +6 phut sau moi moc chu ky M15
    de bat verdict vua len, keo lai +8 phut lam du phong khong
    sot. Engine con keo o dau moi chu ky va chay mini-cycle khi
    verdict moi toi (verdict.pull_at_cycle_start); watch la
    duong du phong.
    """
    base = now.replace(second=0, microsecond=0)
    minutes = base.hour * 60 + base.minute
    slots = [6, 8, 21, 23, 36, 38, 51, 53]
    hour_start = (minutes // 60) * 60
    for slot in slots:
        candidate = hour_start + slot
        if candidate > minutes:
            boundary = candidate
            break
    else:
        boundary = hour_start + 60 + slots[0]
    day = base.date()
    if boundary >= 24 * 60:
        boundary -= 24 * 60
        day = day + timedelta(days=1)
    return datetime.combine(day, dtime(boundary // 60, boundary % 60),
                            tzinfo=timezone.utc)


def cmd_verdict_watch(cfg, desk=None, repo=None, once=False,
                      no_git=False, sleep_fn=None, now_fn=None,
                      store_path=None):
    """Vong lap verdict-watch. Tra 0 khi dung (Ctrl+C / --once).

    desk = None (mac dinh, muc 90 + 93): che do THEO TAP LIVE —
    moi moc :00/:30 (24/7, vi crypto giao dich ca tuan) keo
    verdict cua cac symbol duoc live (live.enabled_symbols; tu
    v58 la XAUUSD / EURUSD / BTCUSD). desk cu the: hanh vi cu —
    ngu toi slot gio thi truong XAUUSD (next_verdict_slot) roi
    keo file cap desk.
    sleep_fn / now_fn: diem tiem cho test (mac dinh time.sleep /
    datetime.now UTC).
    """
    if once:
        if desk is None:
            return cmd_verdict_pull_all(cfg, repo=repo, no_git=no_git,
                                        store_path=store_path)
        return cmd_verdict_pull(cfg, desk=desk, repo=repo, no_git=no_git,
                                store_path=store_path)
    sleep = sleep_fn or time.sleep
    now = now_fn or (lambda: datetime.now(timezone.utc))
    tprint("term.cli.verdict_watch_start", cfg)
    try:
        while True:
            current = now()
            if desk is None:
                slot = _next_pull_slot(current)
            else:
                slot = next_verdict_slot(current)
            wait = (slot - current).total_seconds()
            tprint("term.cli.verdict_watch_slot", cfg,
                   slot=slot.strftime("%Y-%m-%d %H:%M"))
            if wait > 0:
                sleep(wait)
            if desk is None:
                cmd_verdict_pull_all(cfg, repo=repo, no_git=no_git,
                                     store_path=store_path)
            else:
                cmd_verdict_pull(cfg, desk=desk, repo=repo,
                                 no_git=no_git, store_path=store_path)
    except KeyboardInterrupt:
        tprint("term.cli.verdict_watch_stopped", cfg)
        return 0
