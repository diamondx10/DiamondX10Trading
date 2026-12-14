"""Phase D shadow report tests: observe artifacts -> arming summary."""
import csv
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "shadow_report", ROOT / "phone-ta" / "shadow_report.py")
shadow = importlib.util.module_from_spec(SPEC)
sys.modules["shadow_report"] = shadow
SPEC.loader.exec_module(shadow)

START = shadow._parse_date("2026-12-15")
END = shadow._parse_date("2026-12-17")
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def _write_artifacts(tmp_path):
    decisions = tmp_path / "decisions-log.csv"
    with open(decisions, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "desk", "symbol", "action", "reason",
                    "manager"])
        w.writerow(["2026-12-15", "xauusd", "XAUUSD",
                    "OBSERVE-WOULD-RECOMMEND",
                    "[OBSERVE] BUY XAUUSD 0.02 lot @ 3801.25 "
                    "(SL 3792.40, TP 3823.38) would be recommended",
                    "Yumi"])
        w.writerow(["2026-12-15", "xauusd", "XAUUSD",
                    "OBSERVE-WOULD-CLOSE",
                    "[OBSERVE] would close ticket 555 (time_exit)",
                    "Yumi"])
        w.writerow(["2026-12-15", "xauusd", "XAUUSD",
                    "LONG-BREAK-FLAT-OBSERVE",
                    "would close before long break", "Yumi"])
        w.writerow(["2026-12-16", "xauusd", "XAUUSD",
                    "ADOPT-POSITION", "adopted ticket 777", "Yumi"])
        w.writerow(["2026-12-16", "xauusd", "XAUUSD",
                    "BROKER-CLOSE-FAILED", "retcode 10018", "Yumi"])
        w.writerow(["2026-12-16", "xauusd", "XAUUSD", "HOLD",
                    "no signal", "Yumi"])
        # Out of range: must be excluded.
        w.writerow(["2026-12-20", "xauusd", "XAUUSD",
                    "OBSERVE-WOULD-RECOMMEND",
                    "BUY XAUUSD 0.02 lot @ 1 (SL 1, TP 1)", "Yumi"])

    ta_dir = tmp_path / "ta-sync"
    ta_dir.mkdir()
    stamps = [("20261215-1300", "HOLD"), ("20261215-1315", "HOLD"),
              ("20261215-1400", "BUY"), ("20261215-1415", "BUY"),
              ("20261216-0900", "SELL")]
    for stamp, signal in stamps:
        (ta_dir / f"xauusd-{stamp}.json").write_text(json.dumps({
            "stamp": stamp, "ta_signal": signal,
            "ta_reason": "test", "cycle_time_utc": "2026-12-15",
        }), encoding="utf-8")
    (ta_dir / "broken.json").write_text("{not json", encoding="utf-8")

    log = tmp_path / "android-live.log"
    log.write_text(
        "OBSERVE MODE: order paths GATED OFF\n"
        "bridge connect failed: [Errno 111] Connection refused\n"
        "watchdog: restart live child (attempt 1)\n"
        "node guard: foreign heartbeat fresh, yielding\n"
        "normal cycle line\n", encoding="utf-8")

    aura = tmp_path / "aura.jsonl"
    aura.write_text(
        json.dumps({"stamp": "20261215-1400", "ta_signal": "BUY"})
        + "\n"
        + json.dumps({"stamp": "20261216-0900", "ta_signal": "HOLD"})
        + "\n", encoding="utf-8")
    return decisions, ta_dir, log, aura


def test_shadow_report_sections_and_counts(tmp_path):
    decisions, ta_dir, log, aura = _write_artifacts(tmp_path)
    report = shadow.build_report(
        start=START, end=END, decisions_path=decisions,
        ta_dir=ta_dir, log_path=log, aura_path=aura, now=NOW)
    assert "TA records (cycles): 5" in report
    assert "BUY 2, SELL 1, HOLD 2" in report
    assert "Decisions-log rows in range: 6" in report
    # Would-be recommendation parsed into the levels table.
    assert "| 2026-12-15 | BUY | XAUUSD | 0.02 | 3801.25 | " \
           "3792.40 | 3823.38 |" in report
    # Would-be closes: engine exit + rule 104.
    assert "OBSERVE-WOULD-CLOSE" in report
    assert "LONG-BREAK-FLAT-OBSERVE" in report
    # Guard events.
    assert "ADOPT-POSITION" in report
    assert "BROKER-CLOSE-FAILED" in report
    # Bridge/node log scan.
    assert "bridge_connect_refused: 1" in report
    assert "observe_banner: 1" in report
    assert "armed_banner" not in report
    # TA freshness: gaps 13:15->14:00 (45m) and overnight.
    assert "gaps > 30 min: 2" in report
    assert "Last record age at generation: 180 min" in report
    # Aura divergence: 20261216-0900 SELL vs HOLD.
    assert "Compared stamps: 2; divergences: 1" in report
    assert "20261216-0900: TA record SELL vs Aura HOLD" in report
    # Out-of-range recommendation excluded.
    assert report.count("3801.25") == 1
    assert "OBSERVE-WOULD-RECOMMEND: 1" in report


def test_shadow_report_missing_artifacts(tmp_path):
    report = shadow.build_report(
        start=START, end=END,
        decisions_path=tmp_path / "nope.csv",
        ta_dir=tmp_path / "nope-dir",
        log_path=tmp_path / "nope.log", now=NOW)
    assert "TA records (cycles): 0" in report
    assert "None in range." in report
    assert "No Aura post file supplied" in report


def test_shadow_report_cli_writes_file(tmp_path):
    decisions, ta_dir, log, aura = _write_artifacts(tmp_path)
    out = tmp_path / "shadow.md"
    rc = shadow.main([
        "--from", "2026-12-15", "--to", "2026-12-17",
        "--decisions", str(decisions), "--ta-dir", str(ta_dir),
        "--log", str(log), "--aura", str(aura),
        "--out", str(out)])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# DX10 shadow report")


def test_committed_sample_exists_and_is_well_formed():
    sample = ROOT / "phone-ta" / "shadow-report-sample.md"
    text = sample.read_text(encoding="utf-8")
    for section in ("## Cycles", "## Would-be recommendations",
                    "## Would-be closes", "## Guard events",
                    "## Bridge / node health (log scan)",
                    "## TA freshness", "## Divergence vs Aura posts"):
        assert section in text
