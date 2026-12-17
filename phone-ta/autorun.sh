#!/data/data/com.termux/files/usr/bin/bash
# Task 119 buoc 2b (2026-12-18, v241): mo chart XAUUSD, chuyen EA
# DX10Exec tu EURUSD sang XAUUSD, dong chart EURUSD. v241 sua loi
# v240 (click header Market Watch dao sap xep, mo nham AUDCAD,
# cong OCR vo dung): cong tieu de cua so X, mo chart Home/End co
# kiem chung, Pha 0 dong chart AUDCAD ton tu v240, phan biet hop
# thoai thay EA bang hinh hoc cua so.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task119_charts_step2b.sh
