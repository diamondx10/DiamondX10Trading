#!/data/data/com.termux/files/usr/bin/bash
# Task 030 (2026-12-16, v131): pin numpy<2 trong Wine Python
# (MetaTrader5 hong duoi numpy 2.x: order_check/order_send
# loi -2), khoi dong lai bridge + kiem chung duong lenh.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task030_numpy.sh
