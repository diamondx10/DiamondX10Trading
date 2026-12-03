"""Tu dong keo verdict PTCB tu kho GitHub (verdicts/) — muc 80.

May Windows cua Phu chay 2 lenh moi:
- `verdict-pull`: git pull trong thu muc repo (loi thi van dung file
  local + canh bao), chon file verdict moi nhat cua desk, kiem tra
  bang `validate_verdict` roi nap vao kho
  `decisions/fundamental-verdicts.json` qua dung duong luu cua
  `verdict --file` (`save_verdict`). Khong can MT5.
- `verdict-watch`: lap vo han; truoc moi phien 30 phut (06:30 /
  16:30 UTC), moi 30 phut trong phien (07:00-10:30, 17:00-19:30
  UTC) va 30 phut sau moi phien (11:30 / 20:30 UTC) thi chay
  `verdict-pull`; ngoai phien thi ngu yen toi slot ke tiep. Kho verdict tren GitHub do script `gen-verdict.py` tren
  VM cap nhat (xem docs/verdict-auto.md).

Thu tu uu tien khi chon file (desk xauusd): `xauusd-latest.json`
neu co; khong thi file dated `xauusd-YYYYMMDD-HHMM.json` moi nhat
cua hom nay (UTC); khong thi file dated moi nhat noi chung.
`save_verdict` chi ghi de khi verdict keo ve moi hon ban da luu
nen verdict cu trong kho khong bao gio bi ghi de bang ban cu hon.
"""
import json
import re
import subprocess
import time
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path

from .i18n import tprint
from .synthesis import _parse_created_utc, save_verdict, validate_verdict

REPO_ROOT = Path(__file__).resolve().parents[2]
VERDICT_DIRNAME = "verdicts"
GIT_PULL_TIMEOUT_SECONDS = 60

_DATED_RE = re.compile(r"^(?P<desk>[a-z_]+)-(?P<stamp>\d{8}-\d{4})\.json$")

# Slot keo verdict (UTC): truoc moi phien 30 phut + moi 30 phut trong
# phien + 30 phut sau moi phien. Phien XAUUSD (soft rule
# xauusd-session-gate): 07:00-11:00 va 17:00-20:00 UTC. 18 slot/ngay
# (2 truoc phien + 8 sang + 1 sau phien sang + 1 truoc phien toi +
# 6 toi + 1 sau phien toi).
VERDICT_SLOTS = (
    [(6, 30)]
    + [(h, m) for h in range(7, 11) for m in (0, 30)]
    + [(11, 30)]
    + [(16, 30)]
    + [(h, m) for h in range(17, 20) for m in (0, 30)]
    + [(20, 30)]
)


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


def next_verdict_slot(now):
    """Slot keo tiep theo (datetime UTC), luon > now.

    Ham thuan (pure) de test: now la datetime co tz UTC.
    """
    today = now.date()
    for (hour, minute) in VERDICT_SLOTS:
        slot = datetime.combine(today, dtime(hour, minute),
                                tzinfo=timezone.utc)
        if slot > now:
            return slot
    return datetime.combine(today + timedelta(days=1), dtime(6, 30),
                            tzinfo=timezone.utc)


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


def cmd_verdict_pull(cfg, desk="xauusd", repo=None, no_git=False, run=None,
                     store_path=None, now=None):
    """Keo 1 verdict moi nhat ve kho local. Tra 0 neu nap duoc, 1 neu loi.

    repo: thu muc repo (mac dinh REPO_ROOT). run: ham chay git pull
    (diem tiem cho test). store_path: kho verdict local (mac dinh
    decisions/fundamental-verdicts.json).
    """
    repo_dir = Path(repo) if repo is not None else REPO_ROOT
    if not no_git:
        ok, detail = _git_pull(repo_dir, run=run)
        if not ok:
            tprint("term.cli.verdict_pull_git_failed", cfg, detail=detail)
    path = pick_verdict_file(repo_dir, desk=desk, now=now)
    if path is None:
        tprint("term.cli.verdict_pull_none", cfg, desk=desk,
               dir=str(_verdict_dir(repo_dir)))
        return 1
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
    tprint("term.cli.verdict_pull_ok", cfg, desk=verdict["desk"],
           direction=verdict["direction"],
           confidence=f"{verdict['confidence']:g}", source=str(path))
    return 0


def cmd_verdict_watch(cfg, desk="xauusd", repo=None, once=False,
                      no_git=False, sleep_fn=None, now_fn=None,
                      store_path=None):
    """Vong lap verdict-watch. Tra 0 khi dung (Ctrl+C / --once).

    sleep_fn / now_fn: diem tiem cho test (mac dinh time.sleep /
    datetime.now UTC). Moi vong: ngu toi slot ke tiep roi keo 1 lan.
    """
    if once:
        return cmd_verdict_pull(cfg, desk=desk, repo=repo, no_git=no_git,
                                store_path=store_path)
    sleep = sleep_fn or time.sleep
    now = now_fn or (lambda: datetime.now(timezone.utc))
    tprint("term.cli.verdict_watch_start", cfg)
    try:
        while True:
            current = now()
            slot = next_verdict_slot(current)
            wait = (slot - current).total_seconds()
            tprint("term.cli.verdict_watch_slot", cfg,
                   slot=slot.strftime("%Y-%m-%d %H:%M"))
            if wait > 0:
                sleep(wait)
            cmd_verdict_pull(cfg, desk=desk, repo=repo, no_git=no_git,
                             store_path=store_path)
    except KeyboardInterrupt:
        tprint("term.cli.verdict_watch_stopped", cfg)
        return 0
