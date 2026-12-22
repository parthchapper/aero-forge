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
  # the sampler only sees fields loaded in the same pass: compute the shear and sample together
  sed -i 's/^fields (p U);/fields (p wallShearStress);/' system/skin
  $P -funcs '(wallShearStress skin)' > log.skin 2>&1 || { echo "skin sampling failed"; tail -20 log.skin; exit 1; }
else
  $P -func skin > log.skin 2>&1 || { echo "skin sampling failed"; tail -20 log.skin; exit 1; }
fi
grep -q "Cannot find registered field" log.skin && { echo "a field is missing from the skin"; exit 1; }
find postProcessing/skin -type f | head
