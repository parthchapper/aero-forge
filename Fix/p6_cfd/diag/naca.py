"""Diagnosis step 2: the NACA 0012 half wing of PROTOCOL.md, its STL, flow file and references.

usage: python naca.py <out dir>     (PYTHONPATH: this repo's plugin/engine/src)
Writes half.stl (m), tunnel.json (the flow block make_case.py reads) and references.json: VLM at
several resolutions and Prandtl lifting line (section slope 2 pi), alpha 5 deg.
"""

import json
import math
import sys
from pathlib import Path

import aerosandbox as asb
import cadquery as cq
import numpy as np
import trimesh

from aeroforge.airfoil import naca_outline
from aeroforge.geom import _wire, checked_solid
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections

CHORD = 0.15498951969105998  # the trial's reference chord
AR = 7.374122467551008  # surface0's aspect ratio
HALF = AR * CHORD / 2
X_LE = 0.25
EPS = 0.002
ALPHA = 5.0
SPEED, RHO = 14.4, 1.2249991558877633


def stl(out: Path) -> None:
    xy = np.array(naca_outline(0.0, 0.0, 0.12, 40))
    loft = BRepOffsetAPI_ThruSections(True, True)
    loft.CheckCompatibility(False)
    for y in (-EPS, HALF):
        pts = np.column_stack([X_LE + CHORD * xy[:, 0], np.full(len(xy), y), CHORD * xy[:, 1]])
        loft.AddWire(_wire(pts * 1000).wrapped)
    loft.Build()
    solid = checked_solid("naca", cq.Shape.cast(loft.Shape()))
    tmp = out / "half.mm.stl"
    solid.exportStl(str(tmp), 0.05, 0.1, relative=False)
    mesh = trimesh.load(tmp)
    mesh.apply_scale(0.001)
    mesh.merge_vertices()
    print("triangles", len(mesh.faces), "watertight", mesh.is_watertight, "bounds", mesh.bounds.tolist())
    mesh.export(out / "half.stl")
    tmp.unlink()


def lifting_line(alpha_deg: float, terms: int = 80) -> tuple[float, float]:
    """CL and induced CD of a rectangular wing: Prandtl's equation, odd Fourier terms."""
    n = np.arange(1, 2 * terms, 2)
    th = (np.arange(1, terms + 1) / terms) * (math.pi / 2)
    mu = 2 * math.pi * CHORD / (4 * 2 * HALF)
    a = math.radians(alpha_deg)
    mat = np.sin(np.outer(th, n)) * (mu * n + np.sin(th)[:, None])
    coef = np.linalg.solve(mat, mu * a * np.sin(th))
    cl = math.pi * AR * coef[0]
    return float(cl), float(math.pi * AR * np.sum(n * coef**2))


def vlm(span: int, chord: int) -> dict:
    af = asb.Airfoil("naca0012")
    wing = asb.Wing(
        xsecs=[asb.WingXSec([X_LE, 0, 0], CHORD, 0, af), asb.WingXSec([X_LE, HALF, 0], CHORD, 0, af)],
        symmetric=True,
    )
    ap = asb.Airplane(wings=[wing], s_ref=2 * HALF * CHORD, c_ref=CHORD, b_ref=2 * HALF,
                      xyz_ref=[X_LE + CHORD / 4, 0, 0])
    o = asb.VortexLatticeMethod(
        ap, asb.OperatingPoint(velocity=SPEED, alpha=ALPHA),
        spanwise_resolution=span, chordwise_resolution=chord).run()
    return {"span": span, "chord": chord, "CL": float(o["CL"]), "CDi": float(o["CD"]),
            "Cm": float(o["Cm"])}


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stl(out)
    flow = {"speed_ms": SPEED, "rho_kg_m3": RHO, "c_ref_m": CHORD, "s_ref_m2": 2 * HALF * CHORD,
            "moment_ref_m": [X_LE + CHORD / 4, 0.0, 0.0]}
    (out / "tunnel.json").write_text(json.dumps({"flow": flow}))
    cl, cdi = lifting_line(ALPHA)
    cf = 1.328 / math.sqrt(SPEED * CHORD / 1.46e-5), 0.074 / (SPEED * CHORD / 1.46e-5) ** 0.2
    refs = {"half_span_m": HALF, "chord_m": CHORD, "Aref_half_m2": HALF * CHORD,
            "lifting_line": {"CL": cl, "CDi": cdi},
            "vlm": [vlm(4, 6), vlm(8, 12), vlm(16, 18), vlm(32, 24)],
            "flat_plate_cf_laminar_turbulent": cf}
    (out / "references.json").write_text(json.dumps(refs, indent=1))
    print(json.dumps(refs, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
