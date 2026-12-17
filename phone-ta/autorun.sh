#!/data/data/com.termux/files/usr/bin/bash
# Task 107 (2026-12-17, v224): xac nhan Termux:Boot + mo app + kiem tra boot script.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task107_boot_verify.sh
