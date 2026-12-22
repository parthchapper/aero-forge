#!/bin/bash
# Mesh and solve one case inside WSL. usage: run_case.sh <case dir> [procs] [iterations]
# Every stage is timed in timing.log (the trial's limit is 60 min from blockMesh on).
# RESUME=1 skips the meshing stages (their log is kept) and continues from the mesh.
# Needs <case>/0.orig, system/ and constant/triSurface/airplane.stl from make_case.py.
. /usr/lib/openfoam/openfoam2606/etc/bashrc
cd "$1" || exit 2
N=${2:-16}
ITERS=${3:-3000}
T0=$(date +%s)
stamp() { echo "$(( $(date +%s) - T0 )) s  $*" | tee -a timing.log; }
run() { stamp "start $1"; shift; "$@" || { stamp "FAILED $*"; exit 1; }; }

sed -i "s/^numberOfSubdomains.*/numberOfSubdomains $N;/" system/decomposeParDict
sed -i "s/^endTime .*/endTime $ITERS;/" system/controlDict
[ -n "$RESUME" ] || run blockMesh blockMesh > log.blockMesh 2>&1
[ -n "$RESUME" ] || run features surfaceFeatureExtract > log.features 2>&1
[ -n "$RESUME" ] || run decompose decomposePar -force > log.decompose0 2>&1
[ -n "$RESUME" ] || run snappy mpirun --use-hwthread-cpus -np "$N" snappyHexMesh -parallel -overwrite > log.snappy 2>&1
for p in processor*; do rm -rf "$p/0"; cp -r 0.orig "$p/0"; done  # restore0Dir is not in this install
stamp "fields copied to the processor directories"
run checkMesh mpirun --use-hwthread-cpus -np "$N" checkMesh -parallel -latestTime > log.checkMesh 2>&1
run solve mpirun --use-hwthread-cpus -np "$N" simpleFoam -parallel > log.simpleFoam 2>&1
stamp "solver done"
run post mpirun --use-hwthread-cpus -np "$N" simpleFoam -parallel -postProcess -latestTime -func yPlus > log.yPlus 2>&1
run vort mpirun --use-hwthread-cpus -np "$N" simpleFoam -parallel -postProcess -latestTime -func vorticity > log.vorticity 2>&1
run sample mpirun --use-hwthread-cpus -np "$N" simpleFoam -parallel -postProcess -latestTime -funcs '(vorticity sampleSurfaces)' > log.sample 2>&1  # no reconstruct: snappy -parallel leaves no addressing
stamp "all done"
