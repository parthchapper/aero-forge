"""Post-hoc (not pre-registered): the downwash the VLM puts on f00's rear wing, and how far the
tail's share of lift slope may fall before the neutral point reaches the CG. No CFD.

usage: python downwash_check.py <design dir> <tunnel/f00.json>   (PYTHONPATH: engine src)
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
import yaml

import vlm_sens as V
from aeroforge.airplane import airplane
from aeroforge.models import Design, Requirements


def main(design_dir: str, tunnel: str) -> None:
    root = Path(design_dir)
    d = Design.model_validate(yaml.safe_load((root / "design.yaml").read_text()))
    req = Requirements.model_validate_json((root / "requirements.json").read_text())
    flow = json.loads(Path(tunnel).read_text())["flow"]
    ref, speed, c = np.array(flow["moment_ref_m"]), flow["speed_ms"], flow["c_ref_m"]
    ap = airplane(d, req, ref, None, 0.0, vlm=True)
    wings = list(ap.wings)
    out: dict = {}
    for tag, keep in (("both", (0, 1, 2)), ("front only", (0,)), ("rear only", (1,))):
        ap.wings = [wings[i] for i in keep]
        r = V.run(ap, ref, speed, 8, 12, parts=True)
        out[tag] = {}
        for name, p in r["parts"].items():
            dcl = (p["CL"][1] - p["CL"][0]) / (V.ALPHA[1] - V.ALPHA[0])
            dcm = (p["Cm"][1] - p["Cm"][0]) / (V.ALPHA[1] - V.ALPHA[0])
            out[tag][name] = {"dCL_per_deg": dcl, "ac_x_m": float(ref[0] - dcm / dcl * c) if dcl else None}
    front, rear = out["both"]["surface0"], out["both"]["surface1"]
    alone = out["rear only"]["surface1"]["dCL_per_deg"]
    s1, b1 = d.surfaces[0].projected_area_m2, 2 * d.surfaces[0].sections[-1].le_m[1]
    ar1 = b1**2 / s1
    a1 = front["dCL_per_deg"] * math.degrees(1) * flow["s_ref_m2"] / s1  # per rad, own area
    ratio = rear["dCL_per_deg"] / front["dCL_per_deg"]
    need = (ref[0] - front["ac_x_m"]) / (rear["ac_x_m"] - ref[0])
    out["summary"] = {
        "vlm_downwash_gradient": 1 - rear["dCL_per_deg"] / alone,
        "far_wake_elliptic_downwash_gradient_2a_over_pi_AR": 2 * a1 / (math.pi * ar1),
        "rear_over_front_slope": ratio,
        "ratio_at_neutral_stability": need,
        "rear_loss_that_removes_the_margin": 1 - need / ratio,
    }
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
