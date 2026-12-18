#!/data/data/com.termux/files/usr/bin/bash
# Task 122 (2026-12-18): giam tai MT5 - an symbol thua, MaxBars 5000, do CPU truoc/sau.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task122-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 122 $STAMP ==="
echo "--- pin + CPU TRUOC ---"
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -14
echo "--- an symbol thua (chi giu XAUUSD) ---"
python3 - <<'PYEOF'
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret",""))
print("initialize:", mt5.initialize())
syms = mt5.symbols_get()
print("symbols total:", len(syms) if syms else 0)
hidden = 0
for s in (syms or []):
    name = s.name if hasattr(s, "name") else str(s)
    if name != "XAUUSD":
        try:
            if mt5.symbol_select(name, False): hidden += 1
        except Exception as e:
            print("hide fail", name, e)
print("hidden:", hidden)
print("XAUUSD tick:", mt5.symbol_info_tick("XAUUSD"))
rates = mt5.copy_rates_from_pos("XAUUSD", 15, 0, 5)
print("XAUUSD M15 rates:", len(rates) if rates is not None else None)
PYEOF
echo "--- dung stack, sua MaxBars ---"
pkill -f dx10_supervisor.sh; sleep 2
proot-distro login ubuntu -- bash -lc 'pkill -f terminal6[4].exe; pkill -f bridge_server; sleep 3; echo stopped'
sleep 5
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
INI="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/config/terminal.ini"
ls -l "$INI" && grep -in "maxbars\|MaxBars" "$INI" | head -3
cp "$INI" "$HOME/terminal.ini.bak-$STAMP"
python3 - "$INI" <<'PYEOF'
import sys
p = sys.argv[1]
raw = open(p, "rb").read()
enc = "utf-16-le" if raw[:2] in (b"\xff\xfe",) or b"\x00" in raw[:100] else "utf-8"
text = raw.decode(enc, errors="replace")
print("encoding:", enc)
lines = text.splitlines()
out, done, in_charts = [], False, False
for ln in lines:
    s = ln.strip()
    if s.startswith("[") and s.endswith("]"):
        if in_charts and not done:
            out.append("MaxBars=5000"); done = True
        in_charts = s.lower() == "[charts]"
    if in_charts and s.lower().startswith("maxbars="):
        out.append("MaxBars=5000"); done = True; continue
    out.append(ln)
if not done:
    out.append("[Charts]"); out.append("MaxBars=5000")
open(p, "wb").write(("\r\n".join(out) + "\r\n").encode(enc))
print("MaxBars set")
PYEOF
grep -a -in "MaxBars" "$INI" | head -3
echo "--- khoi dong lai stack + gan EA ---"
bash phone-ta/task096_stack2.sh
bash phone-ta/ea_attach_gui.sh
python3 - <<'PYEOF'
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret",""))
print("initialize:", mt5.initialize())
print("positions:", mt5.positions_get())
print("order_check XAUUSD:", mt5.order_check(symbol="XAUUSD", volume=0.01, type=0, price=3700.0))
print("XAUUSD tick:", mt5.symbol_info_tick("XAUUSD"))
PYEOF
echo "--- cho 180s do SAU ---"
sleep 180
termux-battery-status 2>/dev/null
top -b -n 1 2>/dev/null | head -14
uptime
echo "DONE=1"
python3 phone-ta/gh_upload.py "$LOG" "debug-logs/task122-$STAMP.txt" "task122 mt5 load reduction" || echo "upload failed"
true
