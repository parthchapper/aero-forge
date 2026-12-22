"""Diagnosis step 1: how much f00's VLM lift slope and neutral point depend on its own settings.

usage: python vlm_sens.py <design dir> <tunnel/f00.json>     (PYTHONPATH: this repo's engine src)
Same airplane as the tunnel (blended body), alpha 2 and 5.099, moments about the tunnel's point.
"""

import json
import sys
from pathlib import Path

import aerosandbox as asb
import numpy as np
import yaml

import aeroforge
from aeroforge.airplane import airplane
from aeroforge.models import Design, Requirements
from aeroforge.tunnel_body import blended_wings, with_wings

ALPHA = (2.0, 5.099)


def run(ap: asb.Airplane, ref: np.ndarray, speed: float, span: int, chord: int,
        aligned: bool = False, parts: bool = False) -> dict:
    cl, cm, vlms = [], [], []
    for a in ALPHA:
        v = asb.VortexLatticeMethod(
            ap, asb.OperatingPoint(atmosphere=asb.Atmosphere(altitude=0), velocity=speed, alpha=a),
            xyz_ref=list(ref), spanwise_resolution=span, chordwise_resolution=chord,
            align_trailing_vortices_with_wind=aligned)
        o = v.run()
        cl.append(float(o["CL"])), cm.append(float(o["Cm"])), vlms.append(v)
    out = {"span": span, "chord": chord, "aligned": aligned, "CL": cl, "Cm": cm,
           "slope_per_deg": (cl[1] - cl[0]) / (ALPHA[1] - ALPHA[0]),
           "dCm_per_deg": (cm[1] - cm[0]) / (ALPHA[1] - ALPHA[0]),
           "np_x_m": float(ref[0] - (cm[1] - cm[0]) / (cl[1] - cl[0]) * ap.c_ref)}
    if parts:
        out["parts"] = by_part(ap, vlms, ref, span, chord)
    return out


def by_part(ap: asb.Airplane, vlms: list, ref: np.ndarray, span: int, chord: int) -> dict:
    """CL and Cm of each wing (same references) from the panel forces."""
    counts = [(len(w.xsecs) - 1) * span * chord * (2 if w.symmetric else 1) for w in ap.wings]
    bounds = np.cumsum([0, *counts])
    out: dict = {}
    for a, v in zip(ALPHA, vlms, strict=True):
        f = np.asarray(v.forces_geometry)
        m = np.cross(np.asarray(v.vortex_centers) - ref, f)
        q = v.op_point.dynamic_pressure()
        r = np.radians(a)
        lift = np.array([-np.sin(r), 0.0, np.cos(r)])
        for w, i, j in zip(ap.wings, bounds[:-1], bounds[1:], strict=True):
            row = out.setdefault(w.name, {"CL": [], "Cm": []})
            row["CL"].append(float(f[i:j].sum(axis=0) @ lift / (q * ap.s_ref)))
            row["Cm"].append(float(m[i:j].sum(axis=0)[1] / (q * ap.s_ref * ap.c_ref)))
    return out


def main(design_dir: str, tunnel: str) -> None:
    root = Path(design_dir)
    d = Design.model_validate(yaml.safe_load((root / "design.yaml").read_text()))
    req = Requirements.model_validate_json((root / "requirements.json").read_text())
    flow = json.loads(Path(tunnel).read_text())["flow"]
    ref, speed = np.array(flow["moment_ref_m"]), flow["speed_ms"]
    base = airplane(d, req, ref, None, 0.0, vlm=True)
    blended = with_wings(base, blended_wings(d)[0])
    res = airplane_span_chord()
    out = {"engine": aeroforge.__file__, "engine_resolution": res, "runs": []}
    for tag, ap in (("tunnel (body blended)", blended), ("wings only", base)):
        for span, chord, aligned in ((res[0], res[1], False), (2 * res[0], 2 * res[1], False),
                                     (4 * res[0], 3 * res[1], False), (res[0], res[1], True),
                                     (2 * res[0], 2 * res[1], True)):
            row = run(ap, ref, speed, span, chord, aligned, parts=(span == res[0]))
            out["runs"].append({"model": tag, **row})
    print(json.dumps(out, indent=1))


def airplane_span_chord() -> tuple[int, int]:
    from aeroforge.constants import number

    return int(number("vlm_spanwise_resolution")), int(number("vlm_chordwise_resolution"))


if __name__ == "__main__":
    main(*sys.argv[1:3])
