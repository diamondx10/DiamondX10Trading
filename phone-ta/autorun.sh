#!/data/data/com.termux/files/usr/bin/bash
# Task 012 (2026-12-15, v113): bridge-first proof on the
# warm stack, verified-dialog GUI login as fallback.
# Task 011 (agent-20261215-1417, autorun EXIT:124):
# port 18812 opened after ~60s (t+137s), but the /config
# authorization wait timed out at 420s with AUTH=0 and
# network_lines=0 (zero Network attempts), the GUI login
# found no dialog window (only the 1592x866 main window;
# Navigator Accounts node collapsed on the screenshots)
# and its auth wait timed out AUTH=0 at t+1124s, and
# test-mt5 started at t+1133s was killed by the 1800s
# autorun cap before any result. Backfill/backtest
# never ran; battery 97% PLUGGED_AC CHARGING at S0.
# Task 012: S0 diagnostics with redacted ini keys; keep
# the warm stack if the port is open, else cold-restart
# without /config; test-mt5 FIRST (780s) so bridge
# initialize+login runs against the warm terminal; GUI
# fallback only inside budget, opening the dialog via
# the Navigator (keyboard route, then double-click) and
# typing the password only into a verified dialog; on
# "MT5 bridge OK" backfill runs, and the XA-AW1 backtest
# runs only if elapsed <950s, else it is deferred to
# the next task. Worst failure path ~1560s of 1800s.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task012_bridge.sh
