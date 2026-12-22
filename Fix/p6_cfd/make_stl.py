"""Watertight half-model STL of the p1_ref pick (f00) for the OpenFOAM trial.

usage: python make_stl.py <design dir> <out.stl>

Fuses the outer solids of the build (body, wings, tail, fin; the propeller is left out), keeps the
half y >= -EPS (the symmetry plane is y = 0; the 2 mm of overlap keeps the cut face outside the
domain), tessellates to 0.1 mm, converts mm to m and writes a binary STL. Prints volume, face count, validity.

WARNING: cq.exporters.export meshes with relative=True, so the "0.1 mm" is relative to edge length
and the STL does not follow the CAD between wing sections (diagnosis.md). Use
diag/make_stl_fixed.py.
"""

import sys
from pathlib import Path

import cadquery as cq
import trimesh

PARTS = ["body0", "surface0_L", "surface0_R", "surface1_L", "surface1_R", "surface2"]
EPS_MM = 2.0
TOL_MM = 0.1  # deflection of the tessellation in mm (0.03 left open edges)
ANG_RAD = 0.2


def main(design: str, out: str) -> None:
    solids = [cq.importers.importStep(f"{design}/parts/{n}.step") for n in PARTS]
    fused = solids[0]
    for s in solids[1:]:
        fused = fused.union(s, clean=True, tol=1e-4)
    box = cq.Workplane("XY").box(4000, 2000, 2000, centered=(True, False, True)).translate((500, -EPS_MM, 0))
    half = fused.intersect(box)
    v = half.val()
    print("solids", len(half.solids().vals()), "valid", v.isValid(), "vol_mm3", round(v.Volume()))
    tmp = out + ".mm.stl"
    cq.exporters.export(half, tmp, tolerance=TOL_MM, angularTolerance=ANG_RAD)
    mesh = trimesh.load(tmp)
    mesh.apply_scale(0.001)
    mesh.merge_vertices()
    print("triangles", len(mesh.faces), "watertight", mesh.is_watertight, "volume_m3", mesh.volume)
    mesh.export(out)
    Path(tmp).unlink()
    print("wrote", out, Path(out).stat().st_size // 1024, "kB")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
