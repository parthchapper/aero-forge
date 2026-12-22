"""Step 5: lift slope, dCm/dalpha and neutral point of a pair of runs from coefficient.dat, as
means over the last 300 iterations, with the spread the oscillation allows.

usage: python forces.py <coefficient.dat at 5.099> <coefficient.dat at 2.0> <tunnel/f00.json>
"""

import json
import sys
from pathlib import Path

import numpy as np

LAST, DA = 300, 5.099 - 2.0


def load(f: str) -> dict:
    head, rows = [], []
    for line in Path(f).read_text().splitlines():
        if line.startswith("# Time"):
            head = line.lstrip("# ").split()
        elif line and not line.startswith("#"):
            rows.append([float(x) for x in line.split()])
    a = np.array(rows)[-LAST:]
    return {n: a[:, head.index(n)] for n in ("Cl", "Cd", "CmPitch")}


def main(hi: str, lo: str, tunnel: str) -> None:
    fl = json.loads(Path(tunnel).read_text())["flow"]
    x, c = fl["moment_ref_m"][0], fl["c_ref_m"]
    h, lw = load(hi), load(lo)
    m = lambda d, k: float(d[k].mean())  # noqa: E731
    dcl, dcm = m(h, "Cl") - m(lw, "Cl"), m(h, "CmPitch") - m(lw, "CmPitch")
    spread = [
        float((hm - lm) / DA)
        for hm in (h["CmPitch"].min(), h["CmPitch"].max())
        for lm in (lw["CmPitch"].min(), lw["CmPitch"].max())
    ]
    print(json.dumps({
        "CL": [round(m(h, "Cl"), 4), round(m(lw, "Cl"), 4)],
        "CD": [round(m(h, "Cd"), 4), round(m(lw, "Cd"), 4)],
        "Cm": [round(m(h, "CmPitch"), 5), round(m(lw, "CmPitch"), 5)],
        "slope_per_deg": round(dcl / DA, 5),
        "dCm_per_deg": round(dcm / DA, 6),
        "dCm_per_deg_range": [round(min(spread), 6), round(max(spread), 6)],
        "static_margin": round(-dcm / dcl, 4),
        "np_x_m": round(x - dcm / dcl * c, 4),
    }))


if __name__ == "__main__":
    main(*sys.argv[1:4])
