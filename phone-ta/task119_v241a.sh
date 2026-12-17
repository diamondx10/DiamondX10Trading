#!/data/data/com.termux/files/usr/bin/bash
# Task 119 v241a (2026-12-18): loc Market Watch bang o tim kiem XAUUSD, chup anh.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task119v241a-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 v241a $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119v241a $2" || echo "upload failed: $2"; }
proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
WID=$(xdotool search --name "MetaTrader" 2>/dev/null | head -1)
xdotool windowmap $WID windowraise $WID windowfocus --sync $WID 2>/dev/null
sleep 1
xdotool key Escape; sleep 1
# click o tim kiem Market Watch (goc tren trai, canh tieu de Symbol)
xdotool mousemove 60 105 click 1; sleep 1
xdotool type --delay 80 "XAUUSD"; sleep 2
import -window root /tmp/v241a-filtered.png
ls -la /tmp/v241a-filtered.png
'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
cp "$ROOTFS/tmp/v241a-filtered.png" "$HOME/v241a-filtered-$STAMP.png" 2>/dev/null
python3 phone-ta/gh_upload.py "$HOME/v241a-filtered-$STAMP.png" "debug-logs/task119v241a-filtered-$STAMP.png" "v241a filtered" || echo "upload failed filtered"
echo "DONE=1"
UP "$LOG" "task119v241a-$STAMP.txt"
true
