"""Ghi quyet dinh mua/ban vao decisions/decisions-log.csv.
Moi quyet dinh deu duoc thong bao — file nay la ban ghi chinh thuc."""
import csv
import json
import os
from datetime import date
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "decisions" / "decisions-log.csv"
HEADER = ["date", "desk", "symbol", "action", "reason", "manager"]

# Trang thai von + vi the mo (Phase 4): luu duong cong von cua
# DrawdownGuard va danh sach vi the dang mo. File RUNTIME — khong
# commit (da co trong .gitignore).
EQUITY_STATE = Path(__file__).resolve().parents[2] / "decisions" / "equity-state.json"


def log_decision(symbol, action, reason, desk="DEMO", manager=""):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(HEADER)
        w.writerow([date.today().isoformat(), desk, symbol, action, reason, manager])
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
