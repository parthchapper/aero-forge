#!/bin/bash
# f00 rerun (run C: fixed STL, symmetry at y = 0): viscous 5.099, then 2.0 on the same mesh.
# usage: chain_f00.sh <windows dir holding the cases, as /mnt/... path>
set -e
HERE=/mnt/c/dev/aero-forge-bundle/Fix/p6_cfd/diag
C=$1
bash $HERE/launch.sh $C/visc_5099 visc51 600 16
echo "== viscous 5.099 done"
bash <(tr -d '\r' < $HERE/reuse_mesh.sh) ~/p6diag/visc51 $C/visc_20 visc2 500
echo "== viscous 2.0 done"
