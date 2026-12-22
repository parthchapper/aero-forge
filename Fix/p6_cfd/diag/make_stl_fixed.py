"""The trial's half-model STL of f00, meshed with an absolute deflection.

usage: python make_stl_fixed.py <design dir> <out.stl>

Diagnosis step 1: make_stl.py exports through cq.exporters.export, which calls the OpenCASCADE
mesher with relative=True, so its "0.1 mm" was relative to the edge length (very coarse on 350 mm
panel edges: the mesh did not follow the CAD between the wing sections). Same STEP parts, fuse and
half cut; only the export call differs (relative=False, the numbers below).
"""

import sys
from pathlib import Path

import cadquery as cq
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from make_stl import EPS_MM, PARTS  # noqa: E402  the trial's script

TOL_MM = 0.05
ANG_RAD = 0.1


def main(design: str, out: str) -> None:
    solids = [cq.importers.importStep(f"{design}/parts/{n}.step") for n in PARTS]
    fused = solids[0]
    for s in solids[1:]:
        fused = fused.union(s, clean=True, tol=1e-4)
    box = cq.Workplane("XY").box(4000, 2000, 2000, centered=(True, False, True))
    half = fused.intersect(box.translate((500, -EPS_MM, 0))).val()
    print("valid", half.isValid(), "vol_mm3", round(half.Volume()))
    tmp = out + ".mm.stl"
    half.exportStl(tmp, TOL_MM, ANG_RAD, relative=False)
    mesh = trimesh.load(tmp)
    mesh.apply_scale(0.001)
    mesh.merge_vertices()
    print("triangles", len(mesh.faces), "watertight", mesh.is_watertight, "volume_m3", mesh.volume)
    mesh.export(out)
    Path(tmp).unlink()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
