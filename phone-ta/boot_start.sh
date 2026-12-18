#!/data/data/com.termux/files/usr/bin/bash
# DX10 boot start (Task 098, 2026-12-17): chay khi dien thoai bat (Termux:Boot).
# Khoi dong agent_loop + toan bo stack MT5/EA/engine. Idempotent: da chay thi bo qua.
set +e
echo "$(date -u +%FT%TZ) boot invoked" >> "$HOME/dx10-boot-invoked.log" 2>/dev/null
for i in 1 2 3 4 5 6; do cd "$HOME/DiamondX10Trading" && break; sleep 10; done
cd "$HOME/DiamondX10Trading" || exit 1
termux-wake-lock 2>/dev/null
# SSH server cho mang noi bo Tailscale (2026-12-19)
pgrep -x sshd >/dev/null 2>&1 || sshd 2>/dev/null || true
STAMP=$(date +%Y%m%d-%H%M)
LOG="$HOME/boot-start-$STAMP.log"
exec > >(tee -a "$LOG") 2>&1
echo "=== DX10 boot start $STAMP $(date -u +%FT%TZ) ==="
sleep 20

echo "--- agent_loop ---"
if pgrep -f "agent_loop.sh" >/dev/null; then echo "agent_loop alive"; else
  setsid nohup bash phone-ta/agent_loop.sh > "$HOME/agent-loop-boot-$STAMP.log" 2>&1 &
  echo "agent_loop started"
fi

echo "--- stack ---"
bash phone-ta/task096_stack2.sh
echo "--- X warm-up (chi dao ong chu 2026-12-18) ---"
am start -a android.intent.action.VIEW -d "https://x.com" >/dev/null 2>&1 || true
echo "NHAC: mo app X (@DiamondX10Spark), luot tay vai phut (trang chu, vai bai vang, thich/theo doi, thong bao, ho so) de lam am phien cho Rich."
echo "--- mo app Muse (chi dao ong chu 2026-12-19) ---"
MPKG=$(pm list packages 2>/dev/null | grep -i muse | head -1 | cut -d: -f2)
if [ -n "$MPKG" ]; then am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p "$MPKG" >/dev/null 2>&1 || true; echo "Muse app: $MPKG"; else echo "Muse app: khong tim thay package"; fi
echo "BOOT DONE"
true
