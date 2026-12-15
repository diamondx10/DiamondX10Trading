"""Android backtest kit tests: backfill -> history.db -> backtest-aw1.sh.

End-to-end on the VM: a fake bridge adapter feeds synthetic FTMO
bars through phone-ta/backfill_ftmo.py into a temp history.db, then
phone-ta/backtest-aw1.sh runs one month against it and must produce
the same log shape as the Windows bat (header, month sections,
engine report, XONG line). Also verifies the engine import path
needs no numpy/requests/FastAPI/MetaTrader5 (Termux constraint).
"""
import importlib.util
import math
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from diamondx10.data.history import HistoryStore  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "backfill_ftmo", REPO_ROOT / "phone-ta" / "backfill_ftmo.py")
backfill = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backfill)

STEP = {15: 900, 16385: 3600, 16408: 86400}


def _price(server_epoch):
    """Deterministic 24-day triangular trend + 6-bar sawtooth.

    Slope dominates the sawtooth so ADX clears 35 while pullbacks
    keep RSI inside the XA-AW1 bands; verified to produce real
    trades through the full backtest path (16 in Feb 2024).
    """
    t = server_epoch
    phase = (t % (24 * 86400)) / (24 * 86400)
    tri = 300.0 * (2 * phase if phase < 0.5 else 2 - 2 * phase) - 150.0
    saw = -1.2 * math.sin(t / 900.0 * 2 * math.pi / 6.0)
    return 2100.0 + tri + saw


class FakeAdapter:
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_D1 = 16408

    def last_error(self):
        return (0, "ok")

    def copy_rates_range(self, symbol, tf, date_from, date_to):
        step = STEP[tf]
        out = []
        t = int(date_from) - (int(date_from) % step)
        while t < int(date_to):
            o = _price(t)
            c = _price(t + step)
            subs = [_price(t + step * k / 4) for k in range(5)]
            out.append(SimpleNamespace(
                time=t, open=o, high=max(subs) + 0.3,
                low=min(subs) - 0.3, close=c, tick_volume=9.0,
                spread=2, real_volume=0.0))
            t += step
        return out


def _epoch(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


def _kit_config(root):
    """Copy config.aw1.yaml with history.db_path pinned to the kit DB.

    HistoryStore resolves relative db_path against the real repo
    root (symlinked src), so the test config must carry an absolute
    path for the CLI backtest to read the synthetic kit database.
    """
    text = (REPO_ROOT / "config.aw1.yaml").read_text(encoding="utf-8")
    db_abs = str(root / "data" / "history.db")
    assert "db_path: data/history.db" in text
    text = text.replace("db_path: data/history.db",
                        f"db_path: {db_abs}")
    (root / "config.aw1.yaml").write_text(text, encoding="utf-8")


def _build_kit_root(tmp_path):
    root = tmp_path / "kit"
    (root / "data").mkdir(parents=True)
    (root / "src").symlink_to(REPO_ROOT / "src", target_is_directory=True)
    _kit_config(root)
    with HistoryStore(root / "data" / "history.db") as store:
        backfill.run_backfill(
            FakeAdapter(), store, timeframes=("M15", "H1", "D1"),
            start_epoch=_epoch(2024, 1, 1), end_epoch=_epoch(2024, 4, 1),
            log=lambda *a: None)
    return root


def test_backtest_aw1_sh_one_month_end_to_end(tmp_path):
    root = _build_kit_root(tmp_path)
    env = dict(os.environ)
    env["DX10_AW1_ROOT"] = str(root)
    env["DX10_PYTHON"] = sys.executable
    env["DX10_BACKTEST_MONTHS"] = "2024-02"
    proc = subprocess.run(
        ["bash", str(REPO_ROOT / "phone-ta" / "backtest-aw1.sh")],
        env=env, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr
    log = (root / "backtest-xauusd-aw1-ftmo.log").read_text(
        encoding="utf-8", errors="replace")
    assert "DiamondX10 XA-AW1 backtest - thang: 2024-02" in log
    assert "Nguon: FTMO MT5 qua bridge dien thoai" in log
    assert "==== 2024-02 ====" in log
    assert "BACKTEST" in log
    assert "TONG DESK" in log
    assert "XONG - cac thang da chay xong" in log
    # Synthetic wave bars must actually trade (engine ran end-to-end,
    # not an empty-range error): Full metrics line carries lenh > 0.
    import re
    match = re.search(r"Full: return .*?\| lenh: (\d+)", log)
    assert match is not None
    assert int(match.group(1)) > 0


class FakeMT5ForBridge:
    """MetaTrader5-shaped fake behind the real rpyc whitelist."""

    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 16385
    TIMEFRAME_D1 = 16408
    TRADE_RETCODE_DONE = 10009

    def initialize(self, *args, **kwargs):
        return True

    def login(self, login, password=None, server=None):
        return True

    def shutdown(self):
        pass

    def last_error(self):
        return (0, "ok")

    def account_info(self):
        return SimpleNamespace(login=123, server="FTMO-Server",
                               balance=10000.0, equity=10000.0,
                               trade_mode=2)

    def symbol_info(self, name):
        return SimpleNamespace(name=name) if name == "XAUUSD" else None

    def symbol_select(self, name, enable=True):
        return True

    def symbol_info_tick(self, name):
        return SimpleNamespace(bid=2100.0, ask=2100.3, time=1704067200)

    def copy_rates_from_pos(self, sym, tf, pos, n):
        return self.copy_rates_range(sym, tf, _dt(1704067200),
                                     _dt(1704067200 + n * STEP[tf]))

    def copy_rates_range(self, sym, tf, dfrom, dto):
        import calendar
        start = calendar.timegm(dfrom.timetuple())
        end = calendar.timegm(dto.timetuple())
        step = STEP[tf]
        out = []
        t = start - (start % step)
        while t < end:
            o = _price(t)
            c = _price(t + step)
            subs = [_price(t + step * k / 4) for k in range(5)]
            out.append((t, o, max(subs) + 0.3, min(subs) - 0.3, c,
                        9, 2, 0))
            t += step
        return out

    def order_check(self, req):
        return SimpleNamespace(retcode=0, comment="ok")

    def order_send(self, req):
        return SimpleNamespace(retcode=10009, order=1, comment="done")

    def positions_get(self, symbol=None, group=None, ticket=None):
        return ()

    def history_deals_get(self, *args, **kwargs):
        return ()


def _dt(epoch):
    return datetime.fromtimestamp(epoch, tz=timezone.utc).replace(
        tzinfo=None)


def test_backtest_aw1_sh_via_real_bridge(tmp_path):
    """Full VM chain: rpyc bridge -> adapter -> backfill -> backtest."""
    import threading
    import time as _time

    sys.path.insert(0, str(REPO_ROOT / "phone-ta"))
    import bridge_server
    from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter

    server = bridge_server.make_server(
        mt5_module=FakeMT5ForBridge(), secret="kit-secret", port=0)
    threading.Thread(target=server.start, daemon=True).start()
    _time.sleep(0.5)
    root = tmp_path / "kit"
    (root / "data").mkdir(parents=True)
    (root / "src").symlink_to(REPO_ROOT / "src", target_is_directory=True)
    _kit_config(root)
    try:
        adapter = MT5BridgeAdapter(port=server.port, secret="kit-secret")
        assert adapter.initialize()
        with HistoryStore(root / "data" / "history.db") as store:
            summary = backfill.run_backfill(
                adapter, store, timeframes=("M15", "H1", "D1"),
                start_epoch=_epoch(2024, 1, 1),
                end_epoch=_epoch(2024, 3, 1), log=lambda *a: None)
        adapter.shutdown()
        assert summary["M15"]["coverage"]["count"] == 60 * 96
        env = dict(os.environ)
        env["DX10_AW1_ROOT"] = str(root)
        env["DX10_PYTHON"] = sys.executable
        env["DX10_BACKTEST_MONTHS"] = "2024-02"
        proc = subprocess.run(
            ["bash", str(REPO_ROOT / "phone-ta" / "backtest-aw1.sh")],
            env=env, capture_output=True, text=True, timeout=600)
        assert proc.returncode == 0, proc.stderr
        log = (root / "backtest-xauusd-aw1-ftmo.log").read_text(
            encoding="utf-8", errors="replace")
        assert "==== 2024-02 ====" in log
        assert "BACKTEST" in log and "TONG DESK" in log
    finally:
        server.close()


def test_backtest_aw1_sh_guard_missing_db(tmp_path):
    root = tmp_path / "kit"
    (root / "data").mkdir(parents=True)
    (root / "src").symlink_to(REPO_ROOT / "src", target_is_directory=True)
    shutil.copy(REPO_ROOT / "config.aw1.yaml", root / "config.aw1.yaml")
    env = dict(os.environ)
    env["DX10_AW1_ROOT"] = str(root)
    env["DX10_PYTHON"] = sys.executable
    proc = subprocess.run(
        ["bash", str(REPO_ROOT / "phone-ta" / "backtest-aw1.sh")],
        env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 1
    assert "backfill_ftmo.py" in proc.stdout


def test_engine_imports_without_heavy_deps():
    """Termux constraint: live/backtest path needs stdlib+PyYAML only."""
    code = (
        "import sys\n"
        "for name in ('numpy', 'requests', 'fastapi', 'uvicorn',"
        " 'MetaTrader5'):\n"
        "    sys.modules[name] = None\n"
        "sys.path.insert(0, 'src')\n"
        "import diamondx10.__main__\n"
        "import diamondx10.data.mt5_bridge_adapter\n"
        "import diamondx10.data.mt5_feed\n"
        "print('IMPORTS OK')\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                          capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    assert "IMPORTS OK" in proc.stdout
