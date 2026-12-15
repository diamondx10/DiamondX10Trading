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
    target = None
    for chr_path in sorted(glob.glob(
            os.path.join(CHARTS, "*", "chart*.chr"))):
        text, _bom = read_chr(chr_path)
        sym = symbol_of(text)
        print(f"{chr_path}: symbol={sym}", flush=True)
        if sym == "EURUSD" and target is None:
            target = chr_path
    if target is None:
        print("NO EURUSD CHART FOUND", flush=True)
        return 1
    text, bom = read_chr(target)
    if "<expert>" in text and "DX10Exec" in text:
        print(f"expert block already present: {target}",
              flush=True)
        return 0
    backup = target + ".bak-dx10"
    if not os.path.exists(backup):
        open(backup, "wb").write(open(target, "rb").read())
        print(f"backup: {backup}", flush=True)
    marker = "</chart>"
    idx = text.find(marker)
    if idx < 0:
        print("NO </chart> MARKER", flush=True)
        return 1
    insert_at = idx + len(marker)
    new_text = (text[:insert_at] + "\r\n" + EXPERT_BLOCK
                + text[insert_at:])
    data = new_text.encode("utf-16-le")
    if bom:
        data = b"\xff\xfe" + data
    open(target, "wb").write(data)
    print(f"expert block inserted: {target}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
