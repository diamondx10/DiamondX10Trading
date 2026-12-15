#!/data/data/com.termux/files/usr/bin/bash
# Task 054 (2026-12-16, v158): EA buoc 15 — kiem tra
# data_path that cua terminal. Nghi ngo: MT5 dung thu muc
# du lieu khac thu muc cai dat, nen .chr/.ex5 sua o thu
# muc cai dat khong duoc terminal nhin thay. In
# terminal_info nguyen ban, quet moi thu muc MQL5/Experts
# trong rootfs, neu data_path khac thi gan EA vao dung
# cay du lieu do roi restart + kiem chung.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step15-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 054 EA step15 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task054 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- terminal_info nguyen ban tu bridge ---"
PYTHONPATH=src timeout -k 10 300 python3 -u - <<'PY' 2>&1
import json, sys, time
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
ok = False
for attempt in range(1, 13):
    try:
        ok = bool(mt5.initialize())
    except Exception as exc:  # noqa: BLE001
        print(f"initialize attempt {attempt}: {exc}", flush=True)
    if ok:
        break
    time.sleep(10)
print("initialize:", ok, flush=True)
ti = mt5.terminal_info()
print("terminal_info repr:", repr(ti)[:2000], flush=True)
PY
echo "--- quet moi MQL5/Experts + Profiles trong rootfs ---"
find "$ROOTFS/root/.mt5" -maxdepth 8 -type d -name Experts 2>/dev/null | head -10
find "$ROOTFS/root/.mt5" -maxdepth 8 -type d -path "*Profiles/Charts" 2>/dev/null | head -10
find "$ROOTFS/root/.mt5" -name "DX10Exec.ex5" 2>/dev/null
find "$ROOTFS/root/.mt5" -name "terminal.ini" 2>/dev/null | head -5
echo "--- gan EA vao cay du lieu dung (data_path) ---"
python3 - <<'PY' 2>&1
import glob, os, re, shutil, subprocess, sys
# data_path lay tu bridge o buoc truoc khong truyen duoc sang day;
# suy ra: thu muc chua Config/terminal.ini ma terminal dang dung
# la thu muc co logs/*.log moi nhat.
root = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c")
cands = []
for ini in glob.glob(os.path.join(root, "**", "Config", "terminal.ini"), recursive=True):
    datadir = os.path.dirname(os.path.dirname(ini))
    logs = glob.glob(os.path.join(datadir, "logs", "*.log"))
    mtime = max((os.path.getmtime(p) for p in logs), default=0)
    cands.append((mtime, datadir))
cands.sort(reverse=True)
print("data dir candidates:", cands)
if not cands:
    print("NO DATA DIR FOUND")
    sys.exit(0)
datadir = cands[0][1]
print("chosen data dir:", datadir)
src_ex5 = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Experts/DX10Exec.ex5")
src_mq5 = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Experts/DX10Exec.mq5")
exp_dir = os.path.join(datadir, "MQL5", "Experts")
os.makedirs(exp_dir, exist_ok=True)
for src in (src_ex5, src_mq5):
    if os.path.exists(src):
        shutil.copy2(src, exp_dir)
        print("copied:", src, "->", exp_dir)
    else:
        print("missing source:", src)
BLOCK = ("<expert>\r\n"
         "name=DX10Exec\r\n"
         "path=Experts\\DX10Exec.ex5\r\n"
         "expertmode=1\r\n"
         "<inputs>\r\n"
         "</inputs>\r\n"
         "</expert>\r\n")
charts = glob.glob(os.path.join(datadir, "MQL5", "Profiles", "Charts", "*", "chart*.chr"))
for path in sorted(charts):
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xff\xfe")
    text = raw.decode("utf-16-le" if bom else "utf-8", errors="replace").lstrip("\ufeff")
    if "symbol=EURUSD" not in text:
        continue
    text = re.sub(r"<expert>.*?</expert>\r?\n?", "", text, flags=re.S)
    if not text.endswith("\r\n"):
        text += "\r\n"
    text += BLOCK
    data = text.encode("utf-16-le")
    if bom:
        data = b"\xff\xfe" + data
    open(path, "wb").write(data)
    print("attached:", path)
PY
echo "--- restart terminal + bridge ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "pkill -f 'terminal6[4].exe'; sleep 3" >/dev/null 2>&1 || true
sleep 3
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; nohup wine \"/root/.mt5/drive_c/Program Files/MetaTrader 5/terminal64.exe\" /portable /config:dx10start.ini >/tmp/terminal.log 2>&1 & sleep 45; pgrep -f 'terminal6[4].exe' >/dev/null && echo terminal-up || echo TERMINAL-DOWN" 2>&1 | tail -2
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
sleep 90
echo "--- dx10_alive (quet moi MQL5/Files) ---"
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | while read -r f; do echo "FOUND: $f"; cat "$f"; done
find "$ROOTFS/root/.mt5" -name "dx10_alive.txt" 2>/dev/null | grep -q . || echo "no alive file anywhere"
echo "--- Journal + Experts log (moi cay du lieu) ---"
python3 - <<'PY' 2>&1
import glob, os
root = os.path.expandvars("$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5/drive_c")
for pat in ("**/logs/*.log", "**/MQL5/Logs/*.log"):
    for path in sorted(glob.glob(os.path.join(root, pat), recursive=True))[-3:]:
        print("==", path)
        raw = open(path, "rb").read()
        text = raw.decode("utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-8", errors="replace")
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        hits = [ln for ln in lines if "DX10" in ln or "Expert" in ln or "expert" in ln]
        for ln in (hits[-30:] if hits else lines[-30:]):
            print(ln[:240])
PY
echo "--- diag + ea_probe ---"
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/diag_bridge.py 2>&1 | tail -30
PYTHONPATH=src timeout -k 10 400 python3 -u phone-ta/ea_probe.py 2>&1
echo "probe exit: $?"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step15-$STAMP.txt"
true
