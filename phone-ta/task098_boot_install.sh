#!/data/data/com.termux/files/usr/bin/bash
# Task 098 (2026-12-17, v214): cai tu khoi dong khi bat may (Termux:Boot).
set +e
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/task098-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 098 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task098 $2" || echo "upload failed: $2"; }
termux-battery-status 2>/dev/null | grep -E "plugged|percentage|status"

echo "--- Termux:Boot co cai khong ---"
if pm list packages 2>/dev/null | grep -q "com.termux.boot"; then echo "TERMUX_BOOT_INSTALLED=1"; else echo "TERMUX_BOOT_INSTALLED=0"; fi
pm list packages 2>/dev/null | grep -i termux

echo "--- cai boot script ---"
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/dx10-boot.sh" <<'BOOT'
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
sleep 15
bash "$HOME/DiamondX10Trading/phone-ta/boot_start.sh"
BOOT
chmod +x "$HOME/.termux/boot/dx10-boot.sh" phone-ta/boot_start.sh
ls -la "$HOME/.termux/boot/"
head -5 "$HOME/.termux/boot/dx10-boot.sh"

echo "--- kiem tra idempotent (stack dang chay thi bo qua) ---"
pgrep -f "agent_loop.sh" >/dev/null && echo "agent_loop alive" || echo "agent_loop DOWN"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "engine DOWN"
python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close(); print('bridge port open')" 2>/dev/null || echo "bridge port closed"
cat ta/node-heartbeat.json 2>/dev/null
echo "DONE=1"
UP "$LOG" "task098-$STAMP.txt"
true
