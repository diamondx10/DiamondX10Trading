#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 1 (2026-12-18, v236): chup man hinh MT5 de xac dinh chart dang mo.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task119-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 step1 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
echo "--- cac file .chr trong profile ---"
find "$ROOTFS/root/.mt5" -path "*Profiles/Charts*" -name "*.chr" 2>/dev/null | head -20
for f in $(find "$ROOTFS/root/.mt5" -path "*Profiles/Charts*" -name "*.chr" 2>/dev/null); do
  echo "== $f"; grep -a -m2 -i "symbol=\|expert" "$f" | head -3
done
echo "--- chup man hinh ---"
proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
WID=$(xdotool search --name "MetaTrader" 2>/dev/null | head -1)
echo "window: $WID"
xdotool windowmap $WID windowraise $WID windowfocus --sync $WID 2>/dev/null
sleep 2
import -window root /tmp/mt5-charts.png 2>/dev/null || scrot /tmp/mt5-charts.png 2>/dev/null || xwd -root -silent | convert xwd:- /tmp/mt5-charts.png
ls -la /tmp/mt5-charts.png
'
cp "$ROOTFS/tmp/mt5-charts.png" "$HOME/mt5-charts-$STAMP.png" 2>/dev/null
python3 phone-ta/gh_upload.py "$HOME/mt5-charts-$STAMP.png" "debug-logs/mt5-charts-$STAMP.png" "task119 screenshot" || echo "screenshot upload failed"
echo "DONE=1"
UP "$LOG" "task119-$STAMP.txt"
true
