#!/data/data/com.termux/files/usr/bin/bash
# Task 089 + 090 (2026-12-16, v204): nap timing nhanh, roi lay
# mau pin kiem chung Bao ve pin.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task089_fast_timing.sh
bash phone-ta/task090_battery_sample.sh
