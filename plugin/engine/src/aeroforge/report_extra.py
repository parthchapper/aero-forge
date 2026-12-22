"""report.md sections added in P7: Limits, Wind tunnel (the pick's tunnel file) and Timings."""

from pathlib import Path

from aeroforge.timings import read_timings, totals

TUNNEL_TAB = "viewer.html, Wind tunnel tab"
LIMITS = """## Limits: read before building

- **No aero-forge design has been flown.** Nothing here is flight-cleared.
- **The wind tunnel is a vortex-lattice (VLM) calculation**, not a tunnel and not CFD: no flow
  separation, no body thickness. The viewer's "Experimental flow" is qualitative only.
- **CFD is unvalidated.** An OpenFOAM trial read 37 % low in lift on a plain NACA 0012 wing. No
  check uses it.
- **The stability methods disagree**, by up to 41 % of the mean chord on the reference designs. See
  "Balance and stability" for this design.
- **Mass was within 15 % on 3 of 5 real aircraft** (the others: -42 % and -34 %), after the mass
  lines were calibrated on those same five. Weigh every part.
"""


def tunnel_section(res: dict | None, finalist: str) -> str:
    """Key numbers of the pick's tunnel file, flagged gaps and limitations; a note when the
    tunnel has not run on the pick."""
    lines = ["", "## Wind tunnel", ""]
    if res is None:
        lines.append(
            f"No tunnel file for {finalist}: run `tunnel D --finalist {finalist}` and "
            "`report` again to add this section and the viewer tab."
        )
        return "\n".join(lines) + "\n"
    d, p, f = res["derived"], res["design_point"], res["flow"]
    lines += [
        f"VLM sweep of {finalist} at {f['speed_ms']:.1f} m/s, own mass "
        f"(see `tunnel/{finalist}.md` and the {TUNNEL_TAB}).",
        "",
        "| quantity | value |",
        "|---|---|",
        f"| lift slope | {d['cl_alpha_per_rad']:.3f} per rad |",
        f"| static margin | {d['static_margin']:.3f} MAC |",
        f"| neutral point x | {d['neutral_point_x_m']:.3f} m |",
        f"| best L/D | {d['best_l_over_d']:.1f} at {d['best_l_over_d_alpha_deg']:.0f} deg |",
        f"| cruise CL / alpha | {p['cl_required']:.3f} / {p['alpha_deg']:.2f} deg |",
        f"| cruise CD (induced + parasite) | {p['cd']:.5f} "
        f"({p['cd_induced']:.5f} + {p['cd_parasite']:.5f}) |",
        f"| cruise L/D | {p['l_over_d']:.2f} |",
        "",
    ]
    flagged = [
        f"- {r['quantity']}, tier {t}: {r[f'gap_tier{t}_pct']:.0f} % ({r[f'reason_tier{t}']})"
        for r in res.get("comparison", [])
        for t in (1, 2)
        if r.get(f"flagged_tier{t}")
    ]
    lines += ["Gaps over the flag limit against the engine's tiers:", ""]
    lines += flagged or ["- none"]
    lines += ["", "Limitations:", ""] + [f"- {s}" for s in res.get("limitations", [])]
    return "\n".join(lines) + "\n"


def timings_section(folder: Path) -> str:
    """Wall time per stage of this run (D/timings.json), report itself excluded (it is still
    running); empty when nothing was recorded."""
    stages = totals(read_timings(folder))
    if not stages:
        return ""
    lines = ["", "## Timings", "", "| stage | wall time |", "|---|---|"]
    lines += [f"| {k} | {v / 60:.1f} min |" for k, v in stages.items()]
    lines += [f"| total (before report) | {sum(stages.values()) / 60:.1f} min |"]
    return "\n".join(lines) + "\n"
