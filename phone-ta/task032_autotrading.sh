#!/data/data/com.termux/files/usr/bin/bash
# Task 032 (2026-12-16, v135): tu debug bat AutoTrading qua
# handshake GitHub (Phu chi dao: dung co che handshaking de
# tu debug). Trinh tu: doc trang thai qua bridge, liet ke
# cua so X tren :55, chup man hinh MT5, thu Ctrl+E theo tung
# cach co xac nhan sau moi cach, tai log + anh len debug-logs
# de VM doc va day buoc tiep theo neu can bam chuot theo toa do.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/autotrading-debug-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== Task 032 autotrading debug $STAMP $(date -u +%FT%TZ) ==="
UP() { python3 phone-ta/gh_upload.py "$1" "debug-logs/$2" "task032 $2" || echo "upload failed: $2"; }

check_allowed() {
  PYTHONPATH=src python3 - <<'PY' 2>/dev/null
import json, sys
sys.path.insert(0, "src")
from diamondx10.data.mt5_bridge_adapter import MT5BridgeAdapter
cfg = json.load(open("phone-ta/config.json"))
mt5 = MT5BridgeAdapter(secret=cfg.get("bridge_secret", ""))
if not mt5.initialize():
    print("ERR init")
    raise SystemExit
ti = mt5.terminal_info()
print("ON" if getattr(ti, "trade_allowed", False) else "OFF")
PY
}

echo "--- trang thai truoc ---"
STATE=$(check_allowed); echo "AutoTrading: ${STATE:-khong doc duoc}"
if [ "$STATE" = "ON" ]; then echo "Da bat san."; echo "DONE=1"; UP "$LOG" "autotrading-debug-$STAMP.txt"; exit 0; fi

echo "--- chan doan cua so X :55 ---"
proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
command -v xdotool >/dev/null 2>&1 || apt-get install -y xdotool >/dev/null 2>&1
echo "terminal pids:"; pgrep -af "terminal6[4].exe" || echo "khong thay terminal"
echo "--- tat ca cua so ---"
for W in $(xdotool search --name ".*" 2>/dev/null); do
  echo "W=$W name=[$(xdotool getwindowname "$W" 2>/dev/null)] pid=$(xdotool getwindowpid "$W" 2>/dev/null) geo=$(xdotool getwindowgeometry "$W" 2>/dev/null | tr "\n" " ")"
done
' 2>&1 | tail -40

echo "--- chup man hinh ---"
SHOT="$HOME/mt5-screen-$STAMP.png"
proot-distro login ubuntu -- bash -lc "
export DISPLAY=:55
command -v import >/dev/null 2>&1 || apt-get install -y imagemagick >/dev/null 2>&1
import -window root /root/mt5-screen-$STAMP.png && echo shot-ok
" 2>&1 | tail -3
ROOTFS="$PREFIX/var/lib/proot-distro/installed-rootfs/ubuntu"
[ -f "$ROOTFS/root/mt5-screen-$STAMP.png" ] && cp "$ROOTFS/root/mt5-screen-$STAMP.png" "$SHOT" && echo "screenshot: $SHOT" || echo "screenshot FAILED"

try_ctrl_e() {
  # $1 = cach: focus | window
  proot-distro login ubuntu -- bash -lc "
export DISPLAY=:55
W=\"\"
for pat in MetaTrader FTMO terminal; do
  W=\$(xdotool search --name \"\$pat\" 2>/dev/null | head -1)
  [ -n \"\$W\" ] && break
done
if [ -z \"\$W\" ]; then
  PID=\$(pgrep -f 'terminal6[4].exe' | head -1)
  [ -n \"\$PID\" ] && W=\$(xdotool search --pid \"\$PID\" 2>/dev/null | head -1)
fi
[ -z \"\$W\" ] && { echo 'no-window'; exit 1; }
echo \"window \$W [\$(xdotool getwindowname \"\$W\" 2>/dev/null)]\"
if [ \"$1\" = focus ]; then
  xdotool windowfocus --sync \"\$W\" && sleep 1 && xdotool key ctrl+e
else
  xdotool key --window \"\$W\" ctrl+e
fi
echo sent
" 2>&1 | tail -3
}

echo "--- cach 1: windowfocus + Ctrl+E ---"
try_ctrl_e focus
sleep 3
STATE=$(check_allowed); echo "Sau cach 1: ${STATE:-khong doc duoc}"
if [ "$STATE" != "ON" ]; then
  echo "--- cach 2: key --window Ctrl+E ---"
  try_ctrl_e window
  sleep 3
  STATE=$(check_allowed); echo "Sau cach 2: ${STATE:-khong doc duoc}"
fi
if [ "$STATE" = "ON" ]; then echo "DONE=1"; else echo "DONE=0 can buoc tiep theo (bam chuot theo toa do tu anh chup)"; fi
UP "$LOG" "autotrading-debug-$STAMP.txt"
[ -f "$SHOT" ] && UP "$SHOT" "mt5-screen-$STAMP.png"
true
