#!/bin/bash
# Solve a new case on an existing decomposed mesh (copied, the source is not touched).
# usage: reuse_mesh.sh <mesh case in WSL> <windows case dir as /mnt/...> <name> <iterations>
. /usr/lib/openfoam/openfoam2606/etc/bashrc  # before set -e: it returns non-zero
set -e
D=~/p6diag/$3
[ -e $D ] && { echo "$D exists, not overwriting"; exit 3; }
mkdir -p $D && cd $D
cp -r "$2/system" "$2/0.orig" .
mkdir constant && cp -r "$2/constant/." constant/
cp -r $1/constant/polyMesh constant/ 2>/dev/null || true
for p in $1/processor*; do n=$(basename $p); mkdir $n; cp -r $p/constant $n/constant; cp -r 0.orig $n/0; done
sed -i "s/^endTime .*/endTime $4;/" system/controlDict
P="mpirun --use-hwthread-cpus -np 16 simpleFoam -parallel"
T0=$(date +%s)
$P > log.simpleFoam 2>&1 || { tail -30 log.simpleFoam; exit 1; }
echo "$(( $(date +%s) - T0 )) s solver" | tee timing.log
