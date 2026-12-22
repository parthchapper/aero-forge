"""Numbers and pictures of a finished case of the p6-cfd trial (copied back to Windows).

usage: python post.py <case dir> <alpha deg> [out prefix]

Prints a JSON summary: convergence (residual drops, force change over the last 300 iterations),
y+ (min / mean / max on the airplane patch), cell count, and the wake slice's vortex check.
Pictures: <prefix>_slice.png (streamwise vorticity omega.u c/U on the plane one chord behind the
wing tip, the half plane and its mirror image, with sign flipped) and <prefix>_cp.png (surface Cp).
"""

import json
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

CFG = {"speed": 14.4, "c_ref": 0.15498951969105998, "q": 127.0079124824433}
LAST = 300  # iterations over which the forces must be flat
DROP = 3.0  # orders of magnitude the residuals must fall
FLAT = 0.01  # relative change of CL and CD over the last LAST iterations
Y_MIN, V_MAX = 0.2, 0.3  # m: the plane outboard of the fuselage, within this height
CORE_RATIO = 3.0  # a core: peak |omega| at least this many times the 95th percentile elsewhere


def residuals(log: Path) -> dict:
    first: dict[str, float] = {}
    last: dict[str, float] = {}
    peak: dict[str, float] = {}
    for m in re.finditer(r"Solving for (\w+), Initial residual = ([\d.eE+-]+)", log.read_text()):
        name, val = m.group(1), float(m.group(2))
        first.setdefault(name, val)
        last[name] = val
        peak[name] = max(peak.get(name, 0.0), val)
    drops = {n: math.log10(peak[n] / last[n]) for n in last if last[n] > 0}
    return {"last": last, "peak": peak, "orders_dropped": drops}


def coefficients(case: Path) -> dict:
    files = sorted(case.glob("postProcessing/forceCoeffs1/*/*.dat"))
    rows, head = [], []
    for f in files:
        for line in f.read_text().splitlines():
            if line.startswith("# Time"):
                head = line.lstrip("# ").split()
            elif line and not line.startswith("#"):
                rows.append([float(x) for x in line.split()])
    a = np.array(rows)
    col = {n: i for i, n in enumerate(head)}
    cl, cd = a[:, col["Cl"]], a[:, col["Cd"]]
    n = min(LAST, len(cl) - 1)
    ch = lambda x: float(abs(x[-1] - x[-1 - n]) / max(abs(x[-1]), 1e-9))  # noqa: E731
    return {"iterations": int(a[-1, 0]), "CL": float(cl[-1]), "CD": float(cd[-1]),
            "CL_change_last": ch(cl), "CD_change_last": ch(cd), "columns": head}


def yplus(log: Path) -> dict:
    t = log.read_text()
    m = re.findall(r"patch (\S*airplane\S*) y\+ : min = ([\d.eE+-]+), max = ([\d.eE+-]+), "
                   r"average = ([\d.eE+-]+)", t)
    return {p: {"min": float(a), "max": float(b), "mean": float(c)} for p, a, b, c in m}


def load_raw(f: Path) -> np.ndarray:
    return np.loadtxt(f, comments="#")


def wake(case: Path, alpha: float, out: str) -> dict:
    n = np.array([math.cos(math.radians(alpha)), 0.0, math.sin(math.radians(alpha))])
    w = np.array([-n[2], 0.0, n[0]])
    f = next(case.glob("postProcessing/sampleSurfaces/*/vorticity_wake.raw"))
    d = load_raw(f)
    pts, om = d[:, :3], d[:, 3:6]
    y, v = pts[:, 1], pts @ w
    ox = om @ n * CFG["c_ref"] / CFG["speed"]  # omega . u c / U
    tip_y = json.loads((case / "wake_point.json").read_text())["tip_te"][1]
    out_board = (y > Y_MIN) & (np.abs(v) < V_MAX)  # leaves out the fuselage's boundary layer
    score = np.abs(ox) * out_board * (np.abs(y - tip_y) < 0.1)
    i = int(np.argmax(score))
    far = np.hypot(y - y[i], v - v[i]) > 0.08
    rest = np.abs(ox[out_board & far])
    ratio = float(abs(ox[i]) / np.percentile(rest, 95)) if rest.size else float("nan")
    near = np.hypot(y - y[i], v - v[i]) < 0.04
    fig, ax = plt.subplots(figsize=(9, 4.5))
    lim = float(np.percentile(np.abs(ox[out_board]), 99.5))
    for sgn, yy in ((1, y), (-1, -y)):
        t = ax.tricontourf(yy, v, sgn * ox, levels=np.linspace(-lim, lim, 41), cmap="RdBu_r",
                           extend="both")
    ax.plot([y[i]], [v[i]], "k+")
    ax.set_aspect("equal"); ax.set_xlim(-0.75, 0.75); ax.set_ylim(-V_MAX, V_MAX)
    ax.set_title(f"CFD streamwise vorticity omega.u c/U, 1 chord behind the tip (alpha {alpha:.1f})"
                 "\n(y<0 is the mirror image of the half model, sign flipped)", fontsize=9)
    fig.colorbar(t, ax=ax, label="omega_s c / U"); fig.savefig(out + "_slice.png", dpi=130)
    return {"peak": float(ox[i]), "peak_y": float(y[i]), "peak_v": float(v[i]), "tip_y": tip_y,
            "peak_to_p95_elsewhere": ratio, "core": bool(ratio >= CORE_RATIO and near.sum() > 3),
            "max_abs_outboard": float(np.abs(ox[out_board]).max()), "colour_limit": lim}


def cp_picture(case: Path, out: str) -> None:
    f = next(case.glob("postProcessing/sampleSurfaces/*/p_skin.raw"))
    d = load_raw(f)
    cp = d[:, 3] / CFG["q"] * 1.225 if d[:, 3].std() > 5 else d[:, 3]
    fig, ax = plt.subplots(figsize=(9, 5))
    s = ax.scatter(d[:, 0], d[:, 1], c=d[:, 3] / (0.5 * CFG["speed"] ** 2), s=1, cmap="RdBu_r",
                   vmin=-1.5, vmax=1.5)
    ax.set_aspect("equal"); fig.colorbar(s, label="Cp (p / (U^2/2), kinematic p)")
    fig.savefig(out + "_cp.png", dpi=130)


def main(case: str, alpha: float, out: str = "cfd") -> None:
    c = Path(case)
    summary = {"residuals": residuals(c / "log.simpleFoam"), "forces": coefficients(c),
               "yplus": yplus(c / "log.yPlus")}
    try:
        summary["wake"] = wake(c, alpha, out)
        cp_picture(c, out)
    except StopIteration:
        summary["wake"] = "no sampled surfaces found"
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), *sys.argv[3:])
