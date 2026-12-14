"""Ghi quyet dinh mua/ban vao decisions/decisions-log.csv.
Moi quyet dinh deu duoc thong bao — file nay la ban ghi chinh thuc."""
import csv
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "decisions" / "decisions-log.csv"
HEADER = ["date", "desk", "symbol", "action", "reason", "manager"]

# Trang thai von + vi the mo (Phase 4): luu duong cong von cua
# DrawdownGuard va danh sach vi the dang mo. File RUNTIME — khong
# commit (da co trong .gitignore).
EQUITY_STATE = Path(__file__).resolve().parents[2] / "decisions" / "equity-state.json"


def utc_today():
    """Ngay UTC hien tai (YYYY-MM-DD) — moc ngay duy nhat cua engine.

    Phase D: decisions log, lo-trong-ngay, opened_date va baseline
    adoption deu theo ngay UTC (truoc day log dung gio dia phuong
    cua may, adoption dung UTC — 2 moc ngay khac nhau tren cung 1
    node, va Windows/Android lech nhau theo mui gio may).
    """
    return datetime.now(timezone.utc).date().isoformat()


def log_decision(symbol, action, reason, desk="DEMO", manager=""):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(HEADER)
        w.writerow([utc_today(), desk, symbol, action, reason, manager])
    return LOG


def load_equity_state(path=None):
    """Doc trang thai von/vi the (Phase 4). Tra dict {"guard": ..., "positions": [...]}
    hoac None neu chua co file (chay lan dau)."""
    path = Path(path) if path is not None else EQUITY_STATE
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_equity_state(state, path=None):
    """Ghi trang thai von/vi the (Phase 4) xuong JSON.

    Ghi kieu atomic-ish (file tam cung thu muc roi os.replace —
    muc 90): nhieu process desk live ghi chung file nay; ghi thang
    co the bi process khac doc phai ban do dang khi ghi do dang.
    """
    path = Path(path) if path is not None else EQUITY_STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)
    return path


def backup_equity_state(suffix, path=None):
    """Sao luu file equity state HIEN TAI sang file backup canh no:
    equity-state.backup-<suffix>.json. suffix duoc lam sach (chi
    giu [A-Za-z0-9._-], ky tu la thay bang '_'; rong thi 'unknown').
    Tra Path file backup, hoac None neu chua co file state.

    Dung khi doi tai khoan MT5 (muc 97): state cua tai khoan cu
    duoc giu lai nguyen ven truoc khi live reset cho tai khoan
    moi — khong xoa mat dau vet."""
    path = Path(path) if path is not None else EQUITY_STATE
    if not path.exists():
        return None
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(suffix or "")).strip("._")
    if not safe:
        safe = "unknown"
    dest = path.with_name(f"{path.stem}.backup-{safe}.json")
    shutil.copyfile(path, dest)
    return dest
