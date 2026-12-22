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
    vlm = next(r for r in sens["runs"] if "parts" in r and r["model"].startswith("tunnel"))
    ref = {}
    for g, name in (("front", "surface0"), ("rear", "surface1")):
        p = vlm["parts"][name]
        ref[g] = ((p["CL"][1] - p["CL"][0]) / DA, (p["Cm"][1] - p["Cm"][0]) / DA)
    print(f"like for like (POST HOC): front = wing + body ahead of the split, rear = the rest")
    print(f"   VLM      front {ref['front'][0]:.4f} at {at(*ref['front']):.3f}   rear "
          f"{ref['rear'][0]:.4f} at {at(*ref['rear']):.3f}   rear/front "
          f"{ref['rear'][0] / ref['front'][0]:.3f}")
    for tag in ("A_trial", "C_fixed"):
        o = json.loads((Path(res) / f"{tag}.json").read_text())
        g = o["groups_per_deg"]
        f, r = (g["front"]["CL"], g["front"]["Cm"]), (g["rear"]["CL"], g["rear"]["Cm"])
        print(f"   {tag:8s} front {f[0]:.4f} at {at(*f):.3f}   rear {r[0]:.4f} at {at(*r):.3f}"
              f"   rear/front {r[0] / f[0]:.3f}   CFD/VLM front {f[0] / ref['front'][0]:.2f}"
              f" rear {r[0] / ref['rear'][0]:.2f}   total NP {o['np_x_m']:.4f}")
    a_f, x_f = ref["front"][0], at(*ref["front"])
    x_r, x_cg = at(*ref["rear"]), x
    print(f"   neutral point at the CG needs rear/front = {(x_cg - x_f) / (x_r - x_cg):.3f}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
