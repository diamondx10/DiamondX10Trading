#!/data/data/com.termux/files/usr/bin/bash
# Task 097 (2026-12-17, v213): EA chua alive sau GUI attach - chup man hinh + journal + thu lai.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task097-$STAMP.log"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 097 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task097 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- screenshot truoc ---"
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; import -window root /root/ea-before.png && echo shot-ok" 2>&1 | tail -1
cp "$ROOTFS/root/ea-before.png" "$HOME/ea-before-$STAMP.png" 2>/dev/null && UP "$HOME/ea-before-$STAMP.png" "ea-before-$STAMP.png"

echo "--- journal MT5 ---"
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; ls -t /root/.mt5/drive_c/Program\ Files/MetaTrader\ 5/logs/*.log 2>/dev/null | head -1 | xargs -r tail -c 4000 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | tail -30" 2>&1 | tail -32

echo "--- EA files ---"
ls -la "$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Experts/" 2>/dev/null | grep -i dx10
cat "$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files/dx10_debug.txt" 2>/dev/null | tail -5

echo "--- thu attach lai ---"
timeout 300 bash phone-ta/ea_attach_gui.sh 2>&1 | tail -5

echo "--- screenshot sau ---"
timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; import -window root /root/ea-after.png && echo shot-ok" 2>&1 | tail -1
cp "$ROOTFS/root/ea-after.png" "$HOME/ea-after-$STAMP.png" 2>/dev/null && UP "$HOME/ea-after-$STAMP.png" "ea-after-$STAMP.png"

echo "--- EA probe ---"
timeout 180 python3 phone-ta/ea_probe.py 2>&1 | tail -12
cat ta/node-heartbeat.json 2>/dev/null
python3 -c "
import json
for s in ['XAUUSD','EURUSD','AUDUSD']:
    d=json.load(open(f'ta/{s}-latest.json')); print(s, d['stamp'], d['ta_signal'])
" 2>/dev/null
echo "DONE=1"
UP "$LOG" "task097-$STAMP.txt"
true
