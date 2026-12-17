#!/data/data/com.termux/files/usr/bin/bash
# Task 119 v242 (2026-12-18): duong profile - chi 1 chart XAUUSD, restart terminal, gan EA GUI.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task119v242-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 v242 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119v242 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
FILES="$MT5/MQL5/Files"
alive_age() { [ -f "$FILES/dx10_alive.txt" ] && echo $(( $(date +%s) - $(stat -c %Y "$FILES/dx10_alive.txt") )) || echo 9999; }
echo "alive truoc: $(alive_age)s; debug: $(head -1 "$FILES/dx10_debug.txt" 2>/dev/null)"
echo "--- CPU truoc ---"; uptime
echo "--- dung supervisor + terminal + bridge ---"
pkill -f dx10_supervisor.sh; sleep 2
proot-distro login ubuntu -- bash -lc 'pkill -f terminal6[4].exe; pkill -f bridge_server; sleep 3; pgrep -af "terminal6[4]|bridge_server" || echo "stack stopped"'
sleep 5
echo "--- sua profile: chi 1 chart XAUUSD ---"
PROF=$(find "$MT5" -type d -path "*Profiles/Charts*" | head -1)
echo "profile root: $PROF"
ls "$PROF"
CUR=$(ls "$PROF" | head -1)
DIR="$PROF/$CUR"
echo "profile dir: $DIR"
cp -r "$DIR" "$HOME/profile-backup-$STAMP" && echo "backup ok"
ls "$DIR"
SRC=$(ls "$DIR"/*.chr 2>/dev/null | head -1)
echo "src chr: $SRC"
cp "$SRC" "$HOME/xau-chart.chr"
sed -i 's/^symbol=.*/symbol=XAUUSD/' "$HOME/xau-chart.chr"
grep -m1 "^symbol=" "$HOME/xau-chart.chr"
rm -f "$DIR"/*.chr
cp "$HOME/xau-chart.chr" "$DIR/chart01.chr"
ls "$DIR"
echo "--- khoi dong lai stack (task096) ---"
bash phone-ta/task096_stack2.sh
echo "--- gan EA GUI ---"
bash phone-ta/ea_attach_gui.sh
echo "alive sau: $(alive_age)s; debug: $(head -2 "$FILES/dx10_debug.txt" 2>/dev/null)"
echo "--- ea_check XAUUSD ---"
python3 - <<'PYEOF'
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg["bridge_secret"] if "bridge_secret" in cfg else "")
print("initialize:", mt5.initialize())
print("positions:", mt5.positions_get())
print("order_check XAUUSD:", mt5.order_check(symbol="XAUUSD", volume=0.01, type=0, price=3700.0))
PYEOF
echo "--- CPU sau 60s ---"; sleep 60; uptime
proot-distro login ubuntu -- bash -lc 'export DISPLAY=:55; import -window root /tmp/v242-after.png'
cp "$ROOTFS/tmp/v242-after.png" "$HOME/v242-after-$STAMP.png" 2>/dev/null
python3 phone-ta/gh_upload.py "$HOME/v242-after-$STAMP.png" "debug-logs/task119v242-after-$STAMP.png" "v242 after" || echo "upload failed after"
echo "DONE=1"
UP "$LOG" "task119v242-$STAMP.txt"
true
