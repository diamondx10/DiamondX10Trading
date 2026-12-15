#!/data/data/com.termux/files/usr/bin/bash
# Bat AutoTrading (Algo Trading) cho MT5 bang mot lenh.
# Cach lam: doc terminal_info.trade_allowed qua bridge; neu
# dang tat thi gui Ctrl+E vao cua so MT5 (display :55) bang
# xdotool trong proot, roi doc lai de xac nhan. Neu da bat
# thi khong bam gi them (Ctrl+E la nut gat bat/tat).
set -u
cd "$HOME/DiamondX10Trading" || exit 1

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

STATE=$(check_allowed)
echo "AutoTrading hien tai: ${STATE:-khong doc duoc}"
if [ "$STATE" = "ON" ]; then
  echo "Da bat san — khong can lam gi them."
  exit 0
fi
if [ "$STATE" != "OFF" ]; then
  echo "Khong doc duoc trang thai qua bridge — kiem tra MT5/bridge dang chay chua."
  exit 1
fi

echo "Dang gui Ctrl+E vao cua so MT5..."
proot-distro login ubuntu -- bash -lc '
export DISPLAY=:55
command -v xdotool >/dev/null 2>&1 || apt-get install -y xdotool >/dev/null 2>&1
W=$(xdotool search --name "MetaTrader" | head -1)
if [ -z "$W" ]; then echo "khong tim thay cua so MT5"; exit 1; fi
xdotool windowactivate --sync "$W"
sleep 1
xdotool key ctrl+e
sleep 1
echo "da gui Ctrl+E"
' || { echo "Gui phim that bai."; exit 1; }

sleep 3
STATE=$(check_allowed)
echo "AutoTrading sau khi bat: ${STATE:-khong doc duoc}"
if [ "$STATE" = "ON" ]; then
  echo "XONG: AutoTrading DA BAT — lenh [Place order] se duoc MT5 chap nhan."
else
  echo "Van chua bat duoc — mo VNC xem MT5 co hop thoai nao dang cho khong."
  exit 1
fi
