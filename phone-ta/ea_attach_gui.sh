#!/data/data/com.termux/files/usr/bin/bash
# Gắn EA DX10Exec vào biểu đồ bằng GUI — đường duy nhất đã kiểm
# chứng (Tasks 057–075, 2026-12-16). File .chr và StartUp /config
# KHÔNG nạp được EA. Tọa độ màn hình 1600x900 (Xvfb :55):
#   mở cây Navigator (13,401) → chuột phải DX10Exec (86,473)
#   → Attach to Chart (155,487) → OK (917,648)
# Hộp thoại có thể vẫn mở khi Journal đã ghi "loaded successfully"
# — EA chỉ chạy sau khi bấm OK. Kiểm chứng: dx10_alive.txt tươi
# (<30s) và dx10_debug.txt có bản ghi init.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
WINE_ENV='export WINEPREFIX=/root/.mt5 WINEDEBUG=-all DISPLAY=:55; export LD_PRELOAD=/usr/local/lib/dx10-execmod-shim.so'
ROOTFS="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs"
FILES="$ROOTFS/root/.mt5/drive_c/Program Files/MetaTrader 5/MQL5/Files"
alive_fresh() {
  [ -f "$FILES/dx10_alive.txt" ] || return 1
  local age=$(( $(date +%s) - $(stat -c %Y "$FILES/dx10_alive.txt") ))
  [ "$age" -lt 30 ]
}
if alive_fresh; then echo "EA already alive"; exit 0; fi
timeout -k 10 300 proot-distro login ubuntu -- bash -lc "$WINE_ENV; PID=\$(pgrep -f 'terminal6[4].exe' | head -1); W=\$(xdotool search --pid \"\$PID\" | tail -1); xdotool windowmap \"\$W\"; xdotool windowraise \"\$W\"; xdotool windowfocus --sync \"\$W\"; sleep 1; xdotool mousemove 13 401 click 1; sleep 2; xdotool mousemove 86 473 click 3; sleep 2; xdotool mousemove 155 487 click 1; sleep 3; xdotool mousemove 917 648 click 1; sleep 3; echo attach-clicks-done" 2>&1 | tail -2
for i in $(seq 1 12); do sleep 5; alive_fresh && break; done
if alive_fresh; then
  echo "EA alive (heartbeat fresh)"
  head -3 "$FILES/dx10_debug.txt" 2>/dev/null || true
else
  echo "EA NOT ALIVE after GUI attach — chụp màn hình để chẩn đoán"
  timeout -k 10 120 proot-distro login ubuntu -- bash -lc "$WINE_ENV; import -window root /root/ea-attach-fail.png && echo shot-ok" 2>&1 | tail -1
  exit 1
fi
