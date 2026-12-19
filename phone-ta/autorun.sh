#!/data/data/com.termux/files/usr/bin/bash
# Task 130 (2026-12-19): khoi dong lai sshd.
set -u
cd "$HOME/DiamondX10Trading" || exit 1
bash phone-ta/task130_sshd_restart.sh
