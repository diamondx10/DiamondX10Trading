#!/data/data/com.termux/files/usr/bin/bash
# Task 011 (2026-12-15, v112): authorize the terminal,
# then prove the bridge.
# Task 010 (mt5-stack-20261215-1345, DONE=0 at t+1012s)
# fixed the cross-session wineserver attach: terminal +
# bridge in one supervisor proot session opened port
# 18812 after ~75s. But test-mt5 still FAILED: portable
# initialize start 05:48:59Z died 05:50:44Z elapsed=104s
# (-10003, "Pipe server didn't answer in 60 sec") before
# the terminal journal start segment appeared 05:51:12Z;
# the bare fallback wasted 384s (-10005) with "terminal
# process already started" logged twice. Screenshots
# s2/final show MT5 waiting at the login dialog (login +
# FTMO-Server pre-filled, password empty, save-password
# unchecked), Market Watch 0/0, zero Network/authorized
# journal lines, servers.dat missing. rpyc probe
# connected in 0.2s then timed out on root while the
# bridge was busy inside initialize. Backfill/backtest
# never ran; battery 96% UNPLUGGED at S0.
# Task 011: bridge initialize retries the portable
# attempt 3x (180s, 20s apart) with no bare fallback;
# the supervisor launches the terminal WITH /config
# login ini and waits 420s for journal authorization;
# if that fails, xdotool GUI login types the password,
# ticks save-password and clicks OK, then polls 300s.
# Only then test-mt5 1000s; on "MT5 bridge OK" it runs
# backfill + XA-AW1 backtest. Supervisor stays running;
# uploads after every stage; timeout -k everywhere so
# the 1800s autorun cap cannot eat the final upload.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task011_login.sh
