#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v239): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, dong chart EURUSD. v239 sua loi
# v238 attachfail: Chart Window bang chuot phai, don dep hop thoai,
# khoa chay don.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task119_charts_step2b.sh
