#!/data/data/com.termux/files/usr/bin/bash
# Task 048 (2026-12-16, v152): EA buoc 9 — expert block da
# chen vao Default/chart01.chr nhung EA khong song. Do:
# profile dang active, expert block con trong .chr sau
# restart khong, log Experts/Journal cua MT5 hom nay.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step9-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 048 EA step9 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task048 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- config files ---"
ls -la "$MT5DIR/config/" 2>/dev/null
echo "--- terminal.ini (profile/expert keys) ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for path in sorted(glob.glob(os.path.join(base, "config", "*.ini"))):
    print("==", path)
    try:
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
    except OSError as exc:
        print("read failed:", exc)
        continue
    for line in text.splitlines():
        low = line.lower()
        if any(k in low for k in ("profile", "expert", "algo", "chart")):
            print(line.strip())
PY
echo "--- symbols tung profile + expert block ---"
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Profiles/Charts")
for path in sorted(glob.glob(os.path.join(base, "*", "chart*.chr"))):
    raw = open(path, "rb").read()
    text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace").lstrip("\ufeff")
    sym = ""
    for line in text.splitlines():
        if line.startswith("symbol="):
            sym = line.split("=", 1)[1].strip()
            break
    has_expert = "<expert>" in text
    print(f"{path}: symbol={sym} expert={'YES' if has_expert else 'no'}")
    if has_expert:
        i = text.find("<expert>")
        print(text[i:i+400])
PY
echo "--- MT5 logs hom nay (Experts/Journal) ---"
ls -la "$MT5DIR/MQL5/Logs/" 2>/dev/null | tail -5
ls -la "$MT5DIR/logs/" 2>/dev/null | tail -5
python3 - <<'PY' 2>&1
import glob, os
base = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5")
for pat in ("MQL5/Logs/*.log", "logs/*.log"):
    for path in sorted(glob.glob(os.path.join(base, pat)))[-2:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln for ln in text.splitlines() if ln.strip()]
        for ln in lines[-40:]:
            print(ln.strip()[:220])
PY
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step9-$STAMP.txt"
true
