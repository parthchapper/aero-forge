"""Step 5: each part's share of the lift slope and where it acts, CFD against VLM, about the
tunnel's moment point. Reads analyze.py's JSON and vlm_sens.py's.

usage: python np_parts.py <results/diag dir> <tunnel/f00.json>
"""

import json
import sys
from pathlib import Path

DA = 5.099 - 2.0


def main(res: str, tunnel: str) -> None:
    fl = json.loads(Path(tunnel).read_text())["flow"]
    x, c = fl["moment_ref_m"][0], fl["c_ref_m"]
    at = lambda dcl, dcm: x - c * dcm / dcl  # noqa: E731
    sens = json.loads((Path(res) / "vlm_sens.json").read_text())
    for run in sens["runs"]:
        if "parts" not in run or run["aligned"]:
            continue
        print("VLM,", run["model"])
        tot = [0.0, 0.0]
        for name, p in run["parts"].items():
            dcl, dcm = (p["CL"][1] - p["CL"][0]) / DA, (p["Cm"][1] - p["Cm"][0]) / DA
            tot = [tot[0] + dcl, tot[1] + dcm]
            if dcl > 1e-6:
                print(f"   {name:9s} dCL/da {dcl:.4f}  acts at x {at(dcl, dcm):.3f}")
        print(f"   total     dCL/da {tot[0]:.4f}  NP {at(*tot):.4f}")
    for tag in ("A_trial", "C_fixed"):
        o = json.loads((Path(res) / f"{tag}.json").read_text())
        print("CFD,", tag, "(skin at one iteration)")
        parts = o["parts_per_deg"]
        for name, p in parts.items():
            if p["dCL"] > 1e-3:
                print(f"   {name:9s} dCL/da {p['dCL']:.4f}  acts at x {at(p['dCL'], p['dCm']):.3f}")
        no_body = [sum(parts[n][k] for n in ("wing", "tail", "fin")) for k in ("dCL", "dCm")]
        print(f"   total     dCL/da {o['slope_per_deg']:.4f}  NP {o['np_x_m']:.4f}"
              f"  (without the body's forces {at(*no_body):.4f})")


if __name__ == "__main__":
    main(*sys.argv[1:3])
