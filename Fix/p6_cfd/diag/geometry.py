"""Diagnosis step 1: four geometries of f00 at cuts of constant y: the exact CAD (the STEP parts'
B-rep), the STL that was meshed (half.stl), the CFD mesh's snapped wall patch and the VLM model.

usage: python geometry.py <design dir> <tunnel/f00.json> <half.stl> <skin.vtp>
(PYTHONPATH must point at this repo's plugin/engine/src.)

Sections are cuts at constant y. LE = the point of smallest x, TE = the mean of the two aftmost
surface points; chord and angle (nose up positive) from those two, thickness across the chord line,
both divided by cos(cant) where the surface is canted. The VLM values are its wing xsecs
(blended_wings) interpolated in y. Mismatch limits are those of PROTOCOL.md step 1.
"""

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
import vtk
import yaml
from vtk.util.numpy_support import vtk_to_numpy

import aeroforge
from aeroforge.airplane import airplane, aero_sections, mac_m
from aeroforge.models import Design, Requirements
from aeroforge.tunnel_body import blended_wings

WING_Y = (0.09, 0.15, 0.22, 0.30, 0.36, 0.45, 0.54)
TAIL_Y = (0.09, 0.15, 0.25, 0.35, 0.44)


def read_vtp(path: str) -> trimesh.Trimesh:
    r = vtk.vtkXMLPolyDataReader()
    r.SetFileName(path)
    f = vtk.vtkTriangleFilter()
    f.SetInputConnection(r.GetOutputPort())
    f.Update()
    p = f.GetOutput()
    faces = vtk_to_numpy(p.GetPolys().GetConnectivityArray()).reshape(-1, 3)
    return trimesh.Trimesh(vtk_to_numpy(p.GetPoints().GetData()), faces, process=False)


def cut(mesh: trimesh.Trimesh, y: float) -> np.ndarray:
    """Segments (n, 2, [x, z]) of the mesh's outline in the plane y."""
    seg = trimesh.intersections.mesh_plane(mesh, plane_normal=(0, 1, 0), plane_origin=(0, y, 0))
    return seg[:, :, [0, 2]]


def section(seg: np.ndarray, x_lo: float, x_hi: float, z_lo: float, z_hi: float, cant: float) -> dict:
    """Chord, angle, thickness and camber of the outline segments inside the box. The angle is the
    chord line's plus the slope of a straight fit to the mean line over 15 to 85 % of chord (the
    nose point of a round leading edge alone is too loose to set it)."""
    mid = seg.mean(axis=1)
    m = (mid[:, 0] > x_lo) & (mid[:, 0] < x_hi) & (mid[:, 1] > z_lo) & (mid[:, 1] < z_hi)
    seg = seg[m]
    p = seg.reshape(-1, 2)
    le = p[p[:, 0].argmin()]
    aft = p[p[:, 0] > p[:, 0].max() - 0.0003]
    te = np.array([p[:, 0].max(), (aft[:, 1].max() + aft[:, 1].min()) / 2])
    d = te - le
    length = float(np.hypot(*d))
    u = d / length
    n = np.array([-u[1], u[0]])
    s, h = (seg - le) @ u / length, (seg - le) @ n

    def at(x: float) -> tuple[float, float]:
        k = (s[:, 0] - x) * (s[:, 1] - x) <= 0
        ds = s[k, 1] - s[k, 0]
        t = np.where(ds != 0, (x - s[k, 0]) / np.where(ds != 0, ds, 1), 0.0)
        v = h[k, 0] + t * (h[k, 1] - h[k, 0])
        return float(v.max()), float(v.min())

    xs = np.linspace(0.02, 0.98, 97)
    up, lo = np.array([at(x) for x in xs]).T
    cos = math.cos(math.radians(cant))
    mean = (up + lo) / 2
    mid_band = (xs >= 0.15) & (xs <= 0.85)
    slope, off = np.polyfit(xs[mid_band] * length, mean[mid_band], 1)
    chord_angle = math.degrees(math.atan2(-d[1], d[0]))
    u99, l99 = at(0.99)
    return {
        "le": (float(le[0]), float(le[1])),
        "te": (float(te[0]), float(te[1])),
        "chord": length,
        "angle": (chord_angle - math.degrees(math.atan(slope))) / cos,
        "tc": float((up - lo).max()) / length * cos,
        "camber": float(np.abs(mean - (slope * xs * length + off))[mid_band].max()) / length * cos,
        "te99_mm": (u99 - l99) * cos * 1000,
        "n": int(len(p)),
    }


def brep_cut(solid: cq.Shape, y: float) -> np.ndarray:
    """Exact outline segments (n, 2, [x, z]) [m] of a STEP part (mm) in the plane y."""
    face = cq.Face.makePlane(10000, 10000, cq.Vector(0, y * 1000, 0), cq.Vector(0, 1, 0))
    out = []
    for e in solid.intersect(face).Edges():
        pts = np.array([e.positionAt(t).toTuple() for t in np.linspace(0, 1, 1500)]) / 1000
        out.append(np.stack([pts[:-1], pts[1:]], axis=1))
    return np.concatenate(out)[:, :, [0, 2]]


def vlm_at(wing: object, y: float, incidence_only: bool = False) -> dict:
    """The VLM wing's chord, leading edge and twist at lateral position y."""
    ys = np.array([x.xyz_le[1] for x in wing.xsecs], float)
    get = lambda f: float(np.interp(y, ys, [f(x) for x in wing.xsecs]))  # noqa: E731
    le = (get(lambda x: x.xyz_le[0]), get(lambda x: x.xyz_le[2]))
    c, tw = get(lambda x: x.chord), get(lambda x: x.twist)
    a = math.radians(tw)
    cant = 0.0
    for p, q in zip(wing.xsecs[:-1], wing.xsecs[1:], strict=True):
        if p.xyz_le[1] <= y <= q.xyz_le[1]:
            cant = math.degrees(math.atan2(q.xyz_le[2] - p.xyz_le[2], q.xyz_le[1] - p.xyz_le[1]))
    te = (le[0] + c * math.cos(a), le[1] - c * math.sin(a) * math.cos(math.radians(cant)))
    return {"le": le, "te": te, "chord": c, "angle": tw, "cant": cant}


def compare(ref: dict, got: dict, tol_chord: float, tol_pos_mm: float) -> dict:
    d = {
        "chord_pct": 100 * (got["chord"] - ref["chord"]) / ref["chord"],
        "le_dx_mm": 1000 * (got["le"][0] - ref["le"][0]),
        "le_dz_mm": 1000 * (got["le"][1] - ref["le"][1]),
        "te_dx_mm": 1000 * (got["te"][0] - ref["te"][0]),
        "te_dz_mm": 1000 * (got["te"][1] - ref["te"][1]),
        "angle_deg": got["angle"] - ref["angle"],
        "camber_pct": 100 * (got["camber"] - ref["camber"]),
        "tc_pct": 100 * (got["tc"] - ref["tc"]),
    }
    bad = []
    if abs(d["chord_pct"]) > 100 * tol_chord:
        bad.append("chord")
    if max(abs(d[k]) for k in ("le_dx_mm", "le_dz_mm", "te_dx_mm", "te_dz_mm")) > tol_pos_mm:
        bad.append("position")
    if abs(d["angle_deg"]) > 0.2:
        bad.append("angle")
    if abs(d["camber_pct"]) > 0.2:
        bad.append("camber")
    if abs(d["tc_pct"]) > 0.5:
        bad.append("thickness")
    d["mismatch"] = bad
    return d


def main(design_dir: str, tunnel: str, stl: str, skin: str) -> None:
    root = Path(design_dir)
    d = Design.model_validate(yaml.safe_load((root / "design.yaml").read_text()))
    req = Requirements.model_validate_json((root / "requirements.json").read_text())
    t = json.loads(Path(tunnel).read_text())
    flow = t["flow"]
    cad, cfd = trimesh.load(stl), read_vtp(skin)
    print("engine from", aeroforge.__file__)
    blended, treatments = blended_wings(d)
    ref = np.array(flow["moment_ref_m"])
    ap = airplane(d, req, ref, None, 0.0, vlm=True)
    plain = ap.wings
    half_w = d.bodies[0].half_width_m
    out: dict = {"half_body_width_m": half_w, "cad_bounds": cad.bounds.tolist(),
                 "cfd_bounds": cfd.bounds.tolist(), "stations": []}
    for idx, ys in ((0, WING_Y), (1, TAIL_Y)):
        s = d.surfaces[idx]
        part = cq.importers.importStep(str(root / "parts" / f"{s.name}_R.step")).val()
        for y in ys:
            v = vlm_at(plain[idx], y)
            vb = vlm_at(blended[idx], y)
            box = (v["le"][0] - 0.03, v["te"][0] + 0.03, v["le"][1] - 0.035, v["le"][1] + 0.035)
            if y <= half_w + 0.012:  # near the body: the cut would take the body with it
                box = (v["le"][0] - 0.004, v["te"][0] + 0.004, box[2], box[3])
            row: dict = {"surface": s.name, "y": y,
                         "vlm": {k: v[k] for k in ("le", "te", "chord", "angle", "cant")},
                         "vlm_blended_chord": vb["chord"]}
            e = section(brep_cut(part, y), *box, v["cant"])
            a = section(cut(cad, y), *box, v["cant"])
            b = section(cut(cfd, y), *box, v["cant"])
            row["cad"], row["stl"], row["cfd"] = e, a, b
            row["cad_vs_vlm"] = compare(v | {"camber": 0.0, "tc": s.tc}, e, 0.01, 1.5)
            row["stl_vs_cad"] = compare(e, a, 0.01, 1.5)
            row["cfd_vs_stl"] = compare(a, b, 0.02, 2.5)
            out["stations"].append(row)
    # references
    areas = {s.name: {"area": s.area_m2, "projected": s.projected_area_m2} for s in d.surfaces}
    out["reference"] = {
        "s_ref_tunnel": flow["s_ref_m2"], "s_ref_design": d.lifting_area_m2,
        "c_ref_tunnel": flow["c_ref_m"], "c_ref_wing_mac": mac_m(d.surfaces[0]),
        "moment_ref": flow["moment_ref_m"], "surfaces": areas,
        "vlm_wing_areas": {w.name: float(w.area()) for w in plain},
        "vlm_blended_areas": {w.name: float(w.area()) for w in blended},
        "bodies": [vars(x) for x in treatments],
        "tip_y": {s.name: abs(aero_sections(s)[-1].le_m[1]) for s in d.surfaces},
        "cad_max_y": float(cad.vertices[:, 1].max()), "cfd_max_y": float(cfd.vertices[:, 1].max()),
    }
    out["blended_xsecs"] = {
        w.name: [{"le": [round(float(c), 4) for c in x.xyz_le], "chord": round(float(x.chord), 4),
                  "twist": round(float(x.twist), 3)} for x in w.xsecs] for w in blended}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:5])
