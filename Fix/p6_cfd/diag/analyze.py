"""Diagnosis steps 4 and 5: forces by part, separation and the neutral point of one CFD shape.

usage: python analyze.py <design dir> <tunnel/f00.json> <skin a5.vtp> <skin a2.vtp> <out prefix>
(PYTHONPATH: this repo's plugin/engine/src.) The skins are face-based exports (extract_skin.sh)
with p (kinematic) and, for viscous runs, wallShearStress.

Faces belong to the nearest part (surface samples of the STEP parts). Pressure force on the
airplane = rho p Sf (Sf points out of the fluid). The sign of the exported shear is fixed by
attached flow (pressure side of the wing, mid chord). See PROTOCOL.md step 4 for the definitions.
"""

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
import vtk
import yaml
from scipy.spatial import cKDTree
from vtk.util.numpy_support import vtk_to_numpy

from aeroforge.airplane import airplane
from aeroforge.models import Design, Requirements

ALPHAS = (5.099, 2.0)
PARTS = {"body0": "body", "surface0_R": "wing", "surface1_R": "tail", "surface2": "fin"}
CREASE_DEG, CREASE_BAND = 15.0, 0.005
SPLIT_X = 0.68  # m: between the front wing's body sheet (ends 0.63) and the rear one's (from 0.73)


def read_skin(path: str) -> dict:
    r = vtk.vtkXMLPolyDataReader()
    r.SetFileName(path)
    r.Update()
    p = r.GetOutput()
    pts = vtk_to_numpy(p.GetPoints().GetData()).astype(float)
    off = vtk_to_numpy(p.GetPolys().GetOffsetsArray())
    conn = vtk_to_numpy(p.GetPolys().GetConnectivityArray())
    n = len(off) - 1
    size = np.diff(off)
    face = np.repeat(np.arange(n), size)
    first = np.repeat(off[:-1], size)
    k = np.arange(len(conn)) - first
    nxt = conn[first + (k + 1) % size[face]]
    a, b = pts[conn], pts[nxt]
    centre = np.zeros((n, 3))
    np.add.at(centre, face, a)
    centre /= size[:, None]
    tri_n = 0.5 * np.cross(a - centre[face], b - centre[face])
    sf = np.zeros((n, 3))
    np.add.at(sf, face, tri_n)
    data = p.GetCellData()
    out = {"centre": centre, "sf": sf, "area": np.linalg.norm(sf, axis=1)}
    for i in range(data.GetNumberOfArrays()):
        out[data.GetArrayName(i)] = vtk_to_numpy(data.GetArray(i)).astype(float)
    return out


def part_trees(root: Path) -> dict:
    trees = {}
    for name in PARTS:
        shape = cq.importers.importStep(str(root / "parts" / f"{name}.step")).val()
        v, f = shape.tessellate(0.001, 0.05)
        m = trimesh.Trimesh(np.array([p.toTuple() for p in v]) / 1000, np.array(f))
        pts, _ = trimesh.sample.sample_surface(m, 400000, seed=1)
        trees[name] = cKDTree(np.vstack([pts, m.vertices]))
    return trees


def creases(d: Design) -> np.ndarray:
    """Points along the body's edges whose faces turn more than CREASE_DEG."""
    b = d.bodies[0]
    v = np.array(b.facets.vertices_m) + np.array(b.nose_m)
    tris = []
    for face in b.facets.faces:
        tris += [(face[0], face[i], face[i + 1]) for i in range(1, len(face) - 1)]
    m = trimesh.Trimesh(v, np.array(tris), process=False)
    m.merge_vertices()
    sharp = m.face_adjacency_angles > math.radians(CREASE_DEG)
    e = m.vertices[m.face_adjacency_edges[sharp]]
    t = np.linspace(0, 1, 400)[None, :, None]
    return (e[:, :1] * (1 - t) + e[:, 1:] * t).reshape(-1, 3)


def chord_at(wing: object, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ys = np.array([x.xyz_le[1] for x in wing.xsecs], float)
    le = np.interp(y, ys, [x.xyz_le[0] for x in wing.xsecs])
    return le, np.interp(y, ys, [x.chord for x in wing.xsecs])


def analyse(skin: dict, alpha: float, flow: dict, d: Design, wings: list, trees: dict) -> dict:
    rho, speed = flow["rho_kg_m3"], flow["speed_ms"]
    q = 0.5 * rho * speed**2
    s_half, c = flow["s_ref_m2"] / 2, flow["c_ref_m"]
    ref = np.array(flow["moment_ref_m"])
    ctr, sf, area = skin["centre"], skin["sf"], skin["area"]
    dist = np.stack([trees[n].query(ctr)[0] for n in PARTS])
    part = np.array(list(PARTS))[dist.argmin(axis=0)]
    fp = rho * skin["p"][:, None] * sf
    a = math.radians(alpha)
    lift, drag = np.array([-math.sin(a), 0, math.cos(a)]), np.array([math.cos(a), 0, math.sin(a)])
    # chord fraction and side of the wing and tail faces
    xc = np.full(len(ctr), np.nan)
    for name, w in (("surface0_R", wings[0]), ("surface1_R", wings[1])):
        k = part == name
        le, ch = chord_at(w, ctr[k, 1])
        xc[k] = (ctr[k, 0] - le) / ch
    outward = -sf / area[:, None]  # out of the airplane, into the fluid
    result: dict = {"alpha": alpha}
    fric = np.zeros_like(fp)
    if "wallShearStress" in skin:
        tau = skin["wallShearStress"]
        cal = (part == "surface0_R") & (outward[:, 2] < -0.8) & (xc > 0.35) & (xc < 0.65)
        sign = float(np.sign(np.median(tau[cal, 0])))
        fric = rho * sign * tau * area[:, None]
        result["shear_sign"] = sign
    total = fp + fric
    moment = np.cross(ctr - ref, total)[:, 1]
    result["CL"] = float(total.sum(axis=0) @ lift / (q * s_half))
    result["CD"] = float(total.sum(axis=0) @ drag / (q * s_half))
    result["Cm"] = float(moment.sum() / (q * s_half * c))
    result["CL_pressure"] = float(fp.sum(axis=0) @ lift / (q * s_half))
    result["parts"] = {}
    for name, label in PARTS.items():
        k = part == name
        result["parts"][label] = {
            "CL": float(total[k].sum(axis=0) @ lift / (q * s_half)),
            "CD": float(total[k].sum(axis=0) @ drag / (q * s_half)),
            "Cm": float(moment[k].sum() / (q * s_half * c)),
            "area_m2": float(area[k].sum()),
        }
    # front / rear groups for the comparison with the VLM, whose two surfaces carry the body sheet:
    # body faces ahead of SPLIT_X go with the wing, the rest with the tail
    front = (part == "surface0_R") | ((part == "body0") & (ctr[:, 0] < SPLIT_X))
    result["groups"] = {
        g: {"CL": float(total[k].sum(axis=0) @ lift / (q * s_half)),
            "Cm": float(moment[k].sum() / (q * s_half * c))}
        for g, k in (("front", front), ("rear", ~front))
    }
    if "wallShearStress" not in skin:
        return result
    sep = fric[:, 0] < 0
    result["separation"] = {}
    for name, label in (("surface0_R", "wing"), ("surface1_R", "tail")):
        half_w = d.bodies[0].half_width_m
        for side, mask in (("suction", outward[:, 2] > 0), ("pressure", outward[:, 2] < 0)):
            k = (part == name) & mask & (xc >= (0.0 if side == "suction" else 0.05)) & (xc < 0.98)
            k &= ctr[:, 1] > half_w + 0.01
            strips = []
            ys = np.arange(half_w + 0.01, ctr[k, 1].max(), 0.02)
            for y0 in ys:
                s = k & (ctr[:, 1] >= y0) & (ctr[:, 1] < y0 + 0.02)
                onset = None
                edges = np.linspace(0, 0.98, 50)
                for lo, hi in zip(edges[:-1], edges[1:], strict=True):
                    b = s & (xc >= lo) & (xc < hi)
                    if b.any() and area[b & sep].sum() > 0.5 * area[b].sum():
                        onset = float(lo)
                        break
                strips.append(onset)
            found = [o for o in strips if o is not None]
            result["separation"][f"{label} {side}"] = {
                "separated_area_frac": float(area[k & sep].sum() / area[k].sum()),
                "strips": len(strips), "strips_separated": len(found),
                "onset_median_xc": float(np.median(found)) if found else None,
                "onset_min_xc": min(found) if found else None,
                "strips_onset_at_LE": int(sum(o < 0.10 for o in found)),
            }
    k = part == "body0"
    near = cKDTree(creases(d)).query(ctr[k])[0] < CREASE_BAND
    ab, sb = area[k], sep[k]
    result["separation"]["body"] = {
        "separated_area_frac": float(ab[sb].sum() / ab.sum()),
        "area_share_near_crease": float(ab[near].sum() / ab.sum()),
        "separated_share_near_crease": float(ab[near & sb].sum() / max(ab[sb].sum(), 1e-12)),
    }
    result["_map"] = (ctr, outward, sep, part)
    return result


def main(design_dir: str, tunnel: str, skin5: str, skin2: str, prefix: str) -> None:
    root = Path(design_dir)
    d = Design.model_validate(yaml.safe_load((root / "design.yaml").read_text()))
    req = Requirements.model_validate_json((root / "requirements.json").read_text())
    flow = json.loads(Path(tunnel).read_text())["flow"]
    wings = airplane(d, req, np.array(flow["moment_ref_m"]), None, 0.0, vlm=True).wings
    trees = part_trees(root)
    runs = [analyse(read_skin(s), al, flow, d, wings, trees)
            for s, al in zip((skin5, skin2), ALPHAS, strict=True)]
    hi, lo = runs
    dcl, dcm = hi["CL"] - lo["CL"], hi["Cm"] - lo["Cm"]
    da = ALPHAS[0] - ALPHAS[1]
    out = {
        "slope_per_deg": dcl / da, "dCm_per_deg": dcm / da,
        "np_x_m": flow["moment_ref_m"][0] - dcm / dcl * flow["c_ref_m"],
        "parts_per_deg": {
            p: {"dCL": (hi["parts"][p]["CL"] - lo["parts"][p]["CL"]) / da,
                "dCm": (hi["parts"][p]["Cm"] - lo["parts"][p]["Cm"]) / da}
            for p in PARTS.values()
        },
    }
    out["groups_per_deg"] = {
        g: {k: (hi["groups"][g][k] - lo["groups"][g][k]) / da for k in ("CL", "Cm")}
        for g in ("front", "rear")
    }
    if "_map" in hi:
        fig, ax = plt.subplots(1, 2, figsize=(11, 6), sharey=True)
        for axis, r in zip(ax, (lo, hi), strict=True):
            ctr, outward, sep, _ = r.pop("_map")
            k = outward[:, 2] > 0.2
            axis.scatter(ctr[k & ~sep, 1], ctr[k & ~sep, 0], s=0.3, c="#b8c4d0")
            axis.scatter(ctr[k & sep, 1], ctr[k & sep, 0], s=0.3, c="#c0392b")
            axis.set_title(f"alpha {r['alpha']:.1f}: upper surfaces, red = reversed wall shear")
            axis.set_aspect("equal"), axis.set_xlabel("y [m]")
        ax[0].set_ylabel("x [m] (flow downwards)"), ax[0].invert_yaxis()
        fig.tight_layout(), fig.savefig(prefix + "_separation.png", dpi=130)
    out["runs"] = runs
    Path(prefix + ".json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:6])
