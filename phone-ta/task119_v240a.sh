#!/data/data/com.termux/files/usr/bin/bash
# Task 119 v240a (2026-12-18): dong hop thoai dat lenh, mo menu chuot phai XAUUSD, chup anh.
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task119v240a-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 119 v240a $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task119v240a $2" || echo "upload failed: $2"; }
proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
WID=$(xdotool search --name "MetaTrader" 2>/dev/null | head -1)
xdotool windowmap $WID windowraise $WID windowfocus --sync $WID 2>/dev/null
sleep 1
# dong hop thoai dat lenh neu con mo: Esc roi click X goc tren phai hop thoai
xdotool key Escape; sleep 1
xdotool mousemove 1276 262 click 1; sleep 1
xdotool key Escape; sleep 1
import -window root /tmp/v240a-afterclose.png
# chuot phai dong XAUUSD trong Market Watch
xdotool mousemove 80 120 click 3; sleep 2
import -window root /tmp/v240a-ctxmenu.png
ls -la /tmp/v240a-*.png
'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
for n in afterclose ctxmenu; do
  cp "$ROOTFS/tmp/v240a-$n.png" "$HOME/v240a-$n-$STAMP.png" 2>/dev/null
  python3 phone-ta/gh_upload.py "$HOME/v240a-$n-$STAMP.png" "debug-logs/task119v240a-$n-$STAMP.png" "v240a $n" || echo "upload failed $n"
done
echo "DONE=1"
UP "$LOG" "task119v240a-$STAMP.txt"
true
