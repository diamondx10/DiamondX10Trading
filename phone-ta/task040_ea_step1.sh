#!/data/data/com.termux/files/usr/bin/bash
# Task 040 (2026-12-16, v144): kich hoat duong EA DX10Exec —
# buoc 1: dong bo bridge_server (co EA fallback), chep EA
# vao MQL5/Experts, bien dich bang metaeditor, mo lai
# bridge, chup man hinh MT5 (Navigator) de dinh vi buoc gan
# EA o task ke tiep. Python trade API -2 o moi phien ban.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/ea-step1-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 040 EA step1 $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task040 $2" || echo "upload failed: $2"; }
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
MT5DIR="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5"
port_open() { python3 -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',18812)); s.close()" 2>/dev/null; }
echo "--- dung bridge, dong bo bridge_server + EA ---"
proot-distro login ubuntu -- bash -lc 'pkill -f bridge_server.py; sleep 2' >/dev/null 2>&1 || true
sleep 3
cp phone-ta/bridge_server.py "$ROOTFS/root/.mt5/drive_c/bridge_server.py" && echo "bridge_server synced" || echo "SYNC FAILED"
mkdir -p "$MT5DIR/MQL5/Experts"
cp phone-ta/ea/DX10Exec.mq5 "$MT5DIR/MQL5/Experts/DX10Exec.mq5" && echo "EA copied" || echo "EA COPY FAILED"
echo "--- bien dich EA ---"
timeout -k 10 600 proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine \"C:\\Program Files\\MetaTrader 5\\metaeditor64.exe\" /compile:\"C:\\Program Files\\MetaTrader 5\\MQL5\\Experts\\DX10Exec.mq5\" /log:\"C:\\dx10-compile.log\"" 2>&1 | tail -5
ls -la "$MT5DIR/MQL5/Experts/" | grep -i dx10 || echo "NO EA FILES"
cat "$ROOTFS/root/.mt5/drive_c/dx10-compile.log" 2>/dev/null | tail -15 || echo "no compile log"
echo "--- mo lai bridge ---"
nohup proot-distro login ubuntu -- bash -lc "$WINE_ENV; wine python -u \"C:\\bridge_server.py\"" > "$HOME/mt5-bridge-$STAMP.log" 2>&1 &
for i in $(seq 1 60); do sleep 2; port_open && break; done
port_open && echo "Bridge up." || echo "BRIDGE DOWN"
echo "--- chup man hinh MT5 (Navigator) ---"
SHOT="$HOME/mt5-nav-$STAMP.png"
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; command -v xdotool >/dev/null || apt-get install -y xdotool >/dev/null 2>&1; W=\$(xdotool search --name 'FTMO-Server' | head -1); echo \"W=\$W\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool key ctrl+n; sleep 2; import -window root /root/mt5-nav-$STAMP.png && echo shot-ok" 2>&1 | tail -4
[ -f "$ROOTFS/root/mt5-nav-$STAMP.png" ] && cp "$ROOTFS/root/mt5-nav-$STAMP.png" "$SHOT" && echo "screenshot: $SHOT" || echo "screenshot FAILED"
pgrep -f "live_android.py" >/dev/null && echo "engine alive" || echo "ENGINE DOWN"
echo "DONE=1"
UP "$LOG" "ea-step1-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-nav-$STAMP.png"
true
