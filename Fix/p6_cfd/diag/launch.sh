#!/bin/bash
# Copy a case written on Windows into WSL (~/p6diag/<name>) and run it with the trial's run_case.sh.
# usage: launch.sh <windows case dir as /mnt/... path> <name> <iterations> [ranks]
set -e
mkdir -p ~/p6diag
[ -e ~/p6diag/$2 ] && { echo "~/p6diag/$2 exists, not overwriting"; exit 3; }
cp -r "$1" ~/p6diag/$2
tr -d '\r' < /mnt/c/dev/aero-forge-bundle/Fix/p6_cfd/run_case.sh > ~/p6diag/run_case.sh
bash ~/p6diag/run_case.sh ~/p6diag/$2 ${4:-16} $3
