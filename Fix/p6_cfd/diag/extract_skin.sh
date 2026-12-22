#!/bin/bash
# Face-based skin export (p, wallShearStress, total pressure) of a finished parallel case, as VTK.
# usage: extract_skin.sh <case dir> <viscous|euler>   (run it on a COPY of a case you want to keep)
. /usr/lib/openfoam/openfoam2606/etc/bashrc
cd "$1" || exit 2
cat > system/skin <<'DICT'
FoamFile { version 2.0; format ascii; class dictionary; object skin; }
type surfaces;
libs ("libsampling.so");
writeControl onEnd;
interpolationScheme cell;
surfaceFormat vtk;
fields (p U);
surfaces ( skin { type patch; patches ("airplane.*"); interpolate false; } );
DICT
P="mpirun --use-hwthread-cpus -np 16 simpleFoam -parallel -postProcess -latestTime"
if [ "$2" = viscous ]; then
  $P -func wallShearStress > log.wss 2>&1 || { echo "wallShearStress failed"; tail -20 log.wss; exit 1; }
  sed -i 's/^fields (p U);/fields (p wallShearStress);/' system/skin
fi
$P -func skin > log.skin 2>&1 || { echo "skin sampling failed"; tail -20 log.skin; exit 1; }
find postProcessing/skin -type f | head
