#!/usr/bin/env python3
"""Attach DX10Exec to the EURUSD chart via .chr profile edit.

Runs on the phone (Termux python). Finds the profile whose
charts match the live set (contains EURUSD), backs up the
EURUSD .chr, inserts the <expert> block after </chart>
(UTF-16LE preserved), prints what it did. Idempotent: if
the block already exists, leaves the file untouched.
"""
import glob
import os
import sys

MT5 = os.path.expandvars(
    "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
    "/root/.mt5/drive_c/Program Files/MetaTrader 5")
CHARTS = os.path.join(MT5, "MQL5", "Profiles", "Charts")

EXPERT_BLOCK = (
    "<expert>\r\n"
    "name=DX10Exec\r\n"
    "path=Experts\\DX10Exec.ex5\r\n"
    "expertmode=0\r\n"
    "<inputs>\r\n"
    "</inputs>\r\n"
    "</expert>\r\n"
)


def read_chr(path):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xff\xfe")
    text = raw.decode("utf-16-le" if bom else "utf-8",
                      errors="replace")
    return text.lstrip("\ufeff"), bom


def symbol_of(text):
    for line in text.splitlines():
        if line.startswith("symbol="):
            return line.split("=", 1)[1].strip()
    return ""


def main() -> int:
    # Attach to EVERY EURUSD chart across all profiles: the
    # active profile could not be determined from config
    # (Task 048), so cover all of them. Idempotent per file.
    targets = []
    for chr_path in sorted(glob.glob(
            os.path.join(CHARTS, "*", "chart*.chr"))):
        text, _bom = read_chr(chr_path)
        sym = symbol_of(text)
        print(f"{chr_path}: symbol={sym}", flush=True)
        if sym == "EURUSD":
            targets.append(chr_path)
    if not targets:
        print("NO EURUSD CHART FOUND", flush=True)
        return 1
    rc = 0
    for target in targets:
        text, bom = read_chr(target)
        if "<expert>" in text and "DX10Exec" in text:
            print(f"expert block already present: {target}",
                  flush=True)
            continue
        backup = target + ".bak-dx10"
        if not os.path.exists(backup):
            open(backup, "wb").write(open(target, "rb").read())
            print(f"backup: {backup}", flush=True)
        marker = "</chart>"
        idx = text.find(marker)
        if idx < 0:
            print(f"NO </chart> MARKER: {target}", flush=True)
            rc = 1
            continue
        insert_at = idx + len(marker)
        new_text = (text[:insert_at] + "\r\n" + EXPERT_BLOCK
                    + text[insert_at:])
        data = new_text.encode("utf-16-le")
        if bom:
            data = b"\xff\xfe" + data
        open(target, "wb").write(data)
        print(f"expert block inserted: {target}", flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
