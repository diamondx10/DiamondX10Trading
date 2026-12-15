#!/data/data/com.termux/files/usr/bin/bash
# Task 046 (2026-12-16, v150): EA buoc 7 — GUI het duong
# (treo ca khi bo --sync). Chuyen sang gan EA bang file
# profile chart (.chr): do dinh dang chart01.chr + cau hinh
# Experts cua terminal de chen dung khoi <expert>.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step7-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 046 EA step7 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task046 $2" || echo "upload failed: $2"; }
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
echo "--- Profiles/Charts ---"
ls -la "$MT5DIR/MQL5/Profiles/Charts/" 2>/dev/null || echo "no Charts dir"
for d in "$MT5DIR/MQL5/Profiles/Charts/"*/; do
  echo "profile: $d"
  ls -la "$d" 2>/dev/null | head -12
done
echo "--- chart01.chr (profile dau tien) ---"
CHR=$(ls "$MT5DIR/MQL5/Profiles/Charts/"*/chart01.chr 2>/dev/null | head -1)
echo "CHR=$CHR"
[ -n "$CHR" ] && head -60 "$CHR"
echo "--- khoi expert hien co (neu co) ---"
grep -rn -A6 "<expert>" "$MT5DIR/MQL5/Profiles/Charts/" 2>/dev/null | head -40 || echo "no expert block"
echo "--- terminal.ini Experts ---"
grep -n -i "expert\|algo" "$MT5DIR/config/terminal.ini" 2>/dev/null | head -20 || echo "no terminal.ini match"
ls "$MT5DIR/config/" 2>/dev/null
echo "--- Experts dir ---"
ls -la "$MT5DIR/MQL5/Experts/" | head -15
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step7-$STAMP.txt"
true
