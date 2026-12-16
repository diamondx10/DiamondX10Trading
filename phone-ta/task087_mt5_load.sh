#!/data/data/com.termux/files/usr/bin/bash
# Task 087 (2026-12-16, v199): giam tai CPU cum MT5/Wine —
# kiem so chart/indicator dang mo, do CPU truoc-sau.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task087-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 087 MT5 load audit $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task087 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- CPU snapshot before ---"
ps -A -o pid,pcpu,comm 2>/dev/null | sort -k2 -nr | head -8
echo "--- chart profiles ---"
ls "$MT5DIR/MQL5/Profiles/Charts/" 2>/dev/null
for d in "$MT5DIR/MQL5/Profiles/Charts/"*/; do
  echo "profile: $d"
  ls "$d"*.chr 2>/dev/null | wc -l
  grep -l "expert" "$d"*.chr 2>/dev/null | wc -l
done
echo "--- terminal config (charts/symbols) ---"
grep -iE "maxbars|chart" "$MT5DIR/Config/terminal.ini" 2>/dev/null | head -10 || echo "terminal.ini unreadable"
echo "--- Xvfb ---"
ps -A -o pid,pcpu,comm 2>/dev/null | grep -i xvfb || true
echo "--- battery ---"
termux-battery-status 2>/dev/null | grep -E "percentage|temperature|current" || true
echo "DONE=1"
UP "$LOG" "task087-$STAMP.txt"
true
