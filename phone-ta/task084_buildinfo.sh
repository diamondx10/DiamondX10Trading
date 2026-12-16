#!/data/data/com.termux/files/usr/bin/bash
# Task 084 (2026-12-16, v195): doc build fingerprint + slot cho
# ke hoach root cuoi tuan (boot.img phai khop build).
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task084-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 084 build fingerprint $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task084 $2" || echo "upload failed: $2"; }
getprop ro.build.fingerprint
getprop ro.build.version.incremental
getprop ro.mi.os.version.name
getprop ro.product.device
getprop ro.boot.slot_suffix
getprop ro.build.ab_update
getprop ro.boot.flash.locked
getprop ro.boot.verifiedbootstate
df -h "$HOME" 2>/dev/null | tail -1
du -sh "$HOME/DiamondX10Trading" 2>/dev/null
du -sh "$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.mt5" 2>/dev/null || echo "mt5 rootfs size unavailable"
echo "DONE=1"
UP "$LOG" "task084-$STAMP.txt"
true
