#!/usr/bin/env python3
"""DX10 shadow report (Phase D) — observe-mode evidence summary.

Reads the observe node's local artifacts for a date range and
produces the markdown summary reviewed before arming real orders:

- cycles run (TA records in decisions/ta-sync)
- would-be recommendations with levels (OBSERVE-WOULD-RECOMMEND)
- would-be closes: engine exits (OBSERVE-WOULD-CLOSE), review
  close-early (OBSERVE-WOULD-CLOSE-EARLY), rule-104
  (LONG-BREAK-FLAT-OBSERVE)
- guard events (node-guard blocks, duplicate blocks, adoption,
  broker-close failures, kill-switch blocks)
- bridge disconnects/restarts (android-live.log pattern counts)
- TA freshness (record cadence gaps, last-stamp age)
- divergence vs Aura posts (optional JSONL: {"stamp",
  "ta_signal"} per post — mismatches listed)

Stdlib only; runs on the phone (Termux) and on the VM.

Usage (repo root):
    python3 phone-ta/shadow_report.py --from 2026-12-15 --to 2026-12-22
    python3 phone-ta/shadow_report.py --from 2026-12-15 --to 2026-12-22 \
        --aura aura-posts.jsonl --out shadow-report.md
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

WOULD_RECOMMEND = ("OBSERVE-WOULD-RECOMMEND",)
WOULD_CLOSE = ("OBSERVE-WOULD-CLOSE", "OBSERVE-WOULD-CLOSE-EARLY",
               "LONG-BREAK-FLAT-OBSERVE", "NODE-GUARD-WOULD-CLOSE-EARLY")
GUARD_ACTIONS = ("BLOCKED-NODE-GUARD", "DUPLICATE-ORDER-BLOCKED",
                 "FOREIGN-PENDING-EXPIRED", "ADOPT-POSITION",
                 "ADOPT-FOREIGN-WATCHONLY", "BROKER-CLOSE-FAILED",
                 "BLOCKED-KILL-SWITCH", "LONG-BREAK-FLAT-FAILED",
                 "LONG-BREAK-FLAT-SKIP-FOREIGN")
BRIDGE_PATTERNS = {
    "bridge_connect_refused": re.compile(
        r"connection refused|errno 111", re.I),
    "bridge_restart": re.compile(
        r"restart|watchdog.*(reviv|restart|down)", re.I),
    "bridge_health_fail": re.compile(
        r"bridge.*(fail|down|unreachable|timeout)", re.I),
    "node_guard": re.compile(r"node.?guard|yield|foreign.*fresh", re.I),
    "observe_banner": re.compile(r"OBSERVE MODE", re.I),
    "armed_banner": re.compile(r"ARMED MODE", re.I),
}
_LEVELS_RE = re.compile(
    r"(BUY|SELL)\s+(\S+)\s+([\d.]+)\s+lot\s+@\s+([\d.]+)\s+"
    r"\(SL\s+([\d.]+),\s*TP\s+([\d.]+)\)")


def _parse_date(text):
    return datetime.strptime(text, "%Y-%m-%d").replace(
        tzinfo=timezone.utc)


def _in_range(date_str, start, end):
    try:
        day = _parse_date(str(date_str)[:10])
    except (ValueError, TypeError):
        return False
    return start <= day < end


def read_decisions(path, start, end):
    rows = []
    if not path or not Path(path).exists():
        return rows
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if _in_range(row.get("date"), start, end):
                rows.append(row)
    return rows


def read_ta_records(ta_dir, start, end):
    records = []
    if not ta_dir or not Path(ta_dir).exists():
        return records
    for path in sorted(Path(ta_dir).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        stamp = str(record.get("stamp") or "")
        day = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}" \
            if len(stamp) >= 8 else ""
        if day and _in_range(day, start, end):
            records.append(record)
    records.sort(key=lambda r: str(r.get("stamp") or ""))
    return records


def read_aura_posts(path):
    posts = {}
    if not path or not Path(path).exists():
        return posts
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            post = json.loads(line)
        except ValueError:
            continue
        stamp = str(post.get("stamp") or "")
        if stamp:
            posts[stamp] = post
    return posts


def scan_log(path):
    counts = Counter()
    samples = {}
    if not path or not Path(path).exists():
        return counts, samples
    for line in Path(path).read_text(
            encoding="utf-8", errors="replace").splitlines():
        for name, pattern in BRIDGE_PATTERNS.items():
            if pattern.search(line):
                counts[name] += 1
                samples.setdefault(name, line.strip()[:200])
    return counts, samples


def _stamp_epoch(stamp):
    try:
        return int(datetime.strptime(
            stamp, "%Y%m%d-%H%M").replace(
                tzinfo=timezone.utc).timestamp())
    except (ValueError, TypeError):
        return None


def build_report(*, start, end, decisions_path, ta_dir, log_path,
                 aura_path=None, now=None):
    """Build the shadow summary markdown. Pure file reading."""
    now = now or datetime.now(timezone.utc)
    rows = read_decisions(decisions_path, start, end)
    records = read_ta_records(ta_dir, start, end)
    aura = read_aura_posts(aura_path)
    log_counts, log_samples = scan_log(log_path)

    by_action = Counter(r.get("action") for r in rows)
    recommends = [r for r in rows if r.get("action") in WOULD_RECOMMEND]
    closes = [r for r in rows if r.get("action") in WOULD_CLOSE]
    guard_events = [r for r in rows if r.get("action") in GUARD_ACTIONS]

    # TA freshness: gaps between consecutive stamps > 30 min.
    epochs = [e for e in (_stamp_epoch(r.get("stamp"))
                          for r in records) if e is not None]
    gaps = []
    for prev, cur in zip(epochs, epochs[1:]):
        if cur - prev > 1800:
            gaps.append((prev, cur, (cur - prev) // 60))
    last_age_min = None
    if epochs:
        last_age_min = max(0, int(now.timestamp()) - epochs[-1]) // 60
    signals = Counter(r.get("ta_signal") for r in records)

    # Aura divergence: same stamp, different ta_signal.
    divergences = []
    compared = 0
    for record in records:
        stamp = str(record.get("stamp") or "")
        post = aura.get(stamp)
        if post is None:
            continue
        compared += 1
        if str(post.get("ta_signal") or "") != str(
                record.get("ta_signal") or ""):
            divergences.append(
                (stamp, record.get("ta_signal"),
                 post.get("ta_signal")))

    lines = []
    lines.append(f"# DX10 shadow report — {start.date()} to "
                 f"{end.date()} (exclusive)")
    lines.append("")
    lines.append(f"Generated {now.isoformat()} from observe-node "
                 "artifacts. Arming requires this report reviewed "
                 "plus the PHASE-D-DEVICE.md criteria.")
    lines.append("")
    lines.append("## Cycles")
    lines.append(f"- TA records (cycles): {len(records)}")
    lines.append(f"- Signals: BUY {signals.get('BUY', 0)}, "
                 f"SELL {signals.get('SELL', 0)}, "
                 f"HOLD {signals.get('HOLD', 0)}")
    lines.append(f"- Decisions-log rows in range: {len(rows)}")
    lines.append("")
    lines.append("## Would-be recommendations")
    if recommends:
        lines.append("| date | direction | symbol | volume | entry "
                     "| SL | TP |")
        lines.append("|---|---|---|---|---|---|---|")
        for row in recommends:
            m = _LEVELS_RE.search(row.get("reason") or "")
            if m:
                lines.append(
                    f"| {row.get('date')} | {m.group(1)} | "
                    f"{m.group(2)} | {m.group(3)} | {m.group(4)} | "
                    f"{m.group(5)} | {m.group(6)} |")
            else:
                lines.append(f"| {row.get('date')} | ? | "
                             f"{row.get('symbol')} | | | | |")
    else:
        lines.append("None in range.")
    lines.append("")
    lines.append("## Would-be closes")
    if closes:
        for row in closes:
            lines.append(f"- {row.get('date')} "
                         f"{row.get('action')} "
                         f"{row.get('symbol')}: {row.get('reason')}")
    else:
        lines.append("None in range.")
    lines.append("")
    lines.append("## Guard events")
    if guard_events:
        for row in guard_events:
            lines.append(f"- {row.get('date')} "
                         f"{row.get('action')} "
                         f"{row.get('symbol')}: {row.get('reason')}")
    else:
        lines.append("None in range.")
    lines.append("")
    lines.append("## Bridge / node health (log scan)")
    if log_counts:
        for name in sorted(log_counts):
            lines.append(f"- {name}: {log_counts[name]} "
                         f"(e.g. {log_samples.get(name, '')})")
    else:
        lines.append("- No bridge/node events matched (or no log).")
    lines.append("")
    lines.append("## TA freshness")
    lines.append(f"- Records: {len(records)}; gaps > 30 min: "
                 f"{len(gaps)}")
    for prev, cur, minutes in gaps[:20]:
        lines.append(
            f"  - gap {minutes} min: "
            f"{datetime.fromtimestamp(prev, tz=timezone.utc)} -> "
            f"{datetime.fromtimestamp(cur, tz=timezone.utc)}")
    if last_age_min is not None:
        lines.append(f"- Last record age at generation: "
                     f"{last_age_min} min")
    lines.append("")
    lines.append("## Divergence vs Aura posts")
    if aura:
        lines.append(f"- Compared stamps: {compared}; "
                     f"divergences: {len(divergences)}")
        for stamp, ta_signal, aura_signal in divergences:
            lines.append(f"  - {stamp}: TA record {ta_signal} vs "
                         f"Aura {aura_signal}")
    else:
        lines.append("- No Aura post file supplied "
                     "(--aura aura-posts.jsonl).")
    lines.append("")
    lines.append("## Decisions by action")
    for action, count in sorted(by_action.items()):
        lines.append(f"- {action}: {count}")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="DX10 Phase D shadow report (observe evidence)")
    parser.add_argument("--from", dest="date_from", required=True,
                        help="YYYY-MM-DD (inclusive)")
    parser.add_argument("--to", dest="date_to", required=True,
                        help="YYYY-MM-DD (exclusive)")
    parser.add_argument(
        "--decisions", default=str(
            REPO_ROOT / "decisions" / "decisions-log.csv"))
    parser.add_argument(
        "--ta-dir", default=str(REPO_ROOT / "decisions" / "ta-sync"))
    parser.add_argument(
        "--log", default=str(REPO_ROOT / "logs" / "android-live.log"))
    parser.add_argument("--aura", default=None,
                        help="Aura posts JSONL {stamp, ta_signal}")
    parser.add_argument("--out", default=None,
                        help="output markdown path (default: stdout)")
    args = parser.parse_args(argv)
    report = build_report(
        start=_parse_date(args.date_from),
        end=_parse_date(args.date_to),
        decisions_path=args.decisions, ta_dir=args.ta_dir,
        log_path=args.log, aura_path=args.aura)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"Shadow report written to {args.out}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
