"""Accept or reject an STL against the exact CAD at the 12 stations of step 1 (PROTOCOL.md).

usage: python check_stl.py <design dir> <stl>     (PYTHONPATH: this repo's plugin/engine/src)
"""

import sys
from pathlib import Path

import cadquery as cq
import numpy as np
import trimesh
import yaml

from aeroforge.airplane import airplane
from aeroforge.models import Design, Requirements
from geometry import TAIL_Y, WING_Y, brep_cut, cut, section, vlm_at


def profile(seg: np.ndarray, box: tuple, xs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Thickness and mid-line z at chord fractions xs of the outline segments inside the box."""
    mid = seg.mean(axis=1)
    seg = seg[(mid[:, 0] > box[0]) & (mid[:, 0] < box[1]) & (mid[:, 1] > box[2]) & (mid[:, 1] < box[3])]
    p = seg.reshape(-1, 2)
    x0, c = p[:, 0].min(), np.ptp(p[:, 0])
    z0 = p[p[:, 0].argmin(), 1]
    t, m = [], []
    for f in xs:
        x = x0 + f * c
        k = (seg[:, 0, 0] - x) * (seg[:, 1, 0] - x) <= 0
        dx = seg[k, 1, 0] - seg[k, 0, 0]
        w = np.where(dx != 0, (x - seg[k, 0, 0]) / np.where(dx != 0, dx, 1), 0.0)
        z = seg[k, 0, 1] + w * (seg[k, 1, 1] - seg[k, 0, 1])
        t.append((z.max() - z.min()) / c)
        m.append(((z.max() + z.min()) / 2 - z0) / c)
    return np.array(t), np.array(m)


def main(design_dir: str, stl: str) -> None:
    root = Path(design_dir)
    d = Design.model_validate(yaml.safe_load((root / "design.yaml").read_text()))
    req = Requirements.model_validate_json((root / "requirements.json").read_text())
    wings = airplane(d, req, np.zeros(3), None, 0.0, vlm=True).wings
    mesh = trimesh.load(stl)
    xs = np.linspace(0.05, 0.95, 37)
    worst = {"tc_pct": 0.0, "mid_pct": 0.0, "angle_deg": 0.0}
    rows = []
    for idx, ys in ((0, WING_Y), (1, TAIL_Y)):
        s = d.surfaces[idx]
        part = cq.importers.importStep(str(root / "parts" / f"{s.name}_R.step")).val()
        for y in ys:
            v = vlm_at(wings[idx], y)
            box = (v["le"][0] - 0.03, v["te"][0] + 0.03, v["le"][1] - 0.035, v["le"][1] + 0.035)
            if y <= d.bodies[0].half_width_m + 0.012:
                box = (v["le"][0] - 0.004, v["te"][0] + 0.004, box[2], box[3])
            a, b = brep_cut(part, y), cut(mesh, y)
            (ta, ma), (tb, mb) = profile(a, box, xs), profile(b, box, xs)
            ang = section(b, *box, v["cant"])["angle"] - section(a, *box, v["cant"])["angle"]
            worst["tc_pct"] = max(worst["tc_pct"], 100 * float(np.abs(tb - ta).max()))
            worst["mid_pct"] = max(worst["mid_pct"], 100 * float(np.abs(mb - ma).max()))
            worst["angle_deg"] = max(worst["angle_deg"], abs(float(ang)))
            rows.append(f"{s.name} y={y} tc {100 * np.abs(tb - ta).max():.3f} at x/c {xs[np.abs(tb - ta).argmax()]:.3f}, mid {100 * np.abs(mb - ma).max():.3f} at {xs[np.abs(mb - ma).argmax()]:.3f}, angle {float(ang):.3f}")
    for row in rows:
        print("  ", row)
    ok = mesh.is_watertight and max(worst.values()) <= 0.2
    print(stl, "triangles", len(mesh.faces), "watertight", mesh.is_watertight,
          {k: round(v, 3) for k, v in worst.items()}, "ACCEPTED" if ok else "REJECTED")


if __name__ == "__main__":
    main(*sys.argv[1:3])
