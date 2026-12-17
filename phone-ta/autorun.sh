#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v240): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, dong chart EURUSD. v240 sua loi
# v239: Chart Window dung toa do (144,158), don dep dong hop thoai
# dat lenh, cong OCR truoc khi gan EA va truoc khi dong EURUSD.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task119_charts_step2b.sh
