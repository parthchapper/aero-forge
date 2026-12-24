"""report.md sections added in P7: Limits, Wind tunnel (the pick's file), Cut-offs, Timings."""

import json
from pathlib import Path

from aeroforge.constants import number
from aeroforge.timings import read_timings, totals

TUNNEL_PAGE = "[wind_tunnel.html](wind_tunnel.html)"
LIMITS = """## Limits: read before building

- **No aero-forge design has been flown.** Nothing here is flight-cleared.
- **The wind tunnel is a vortex-lattice (VLM) calculation**, not a tunnel and not CFD: no flow
  separation, no body thickness. The air on wind_tunnel.html is for looking at.
- **CFD is unvalidated.** An OpenFOAM trial read 37 % low in lift on a plain NACA 0012 wing. No
  check uses it.
- **The stability methods disagree**, by up to 41 % of the mean chord on the reference designs. See
  "Balance and stability" for this design.
- **Mass was within 15 % on 3 of 5 real aircraft** (the others: -42 % and -34 %), after the mass
  lines were calibrated on those same five. Weigh every part.
"""


def tunnel_section(res: dict | None, finalist: str) -> str:
    """Key numbers of the pick's tunnel file, flagged gaps and limitations; a note when the
    tunnel failed on the pick."""
    lines = ["", "## Wind tunnel", ""]
    if res is None:
        lines.append(
            f"No tunnel file for {finalist} (the tunnel failed on it): {TUNNEL_PAGE} shows the "
            f"model only. Run `tunnel D --finalist {finalist}` to see why, then `report` again."
        )
        return "\n".join(lines) + "\n"
    d, p, f = res["derived"], res["design_point"], res["flow"]
    lines += [
        f"VLM sweep of {finalist} at {f['speed_ms']:.1f} m/s, own mass "
        f"(see `tunnel/{finalist}.md`). The aircraft in the air: {TUNNEL_PAGE}.",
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


CUTOFF_FILES = (
    ("search", "finalists.json"),
    ("refine", "refined.json"),
    ("verify", "verified.json"),
)


def _cutoffs_of(folder: Path, name: str) -> str | None:
    """The wall-clock cut-offs a stage's file records, as text (None: no file, or an older one)."""
    path = folder / name
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    count = payload.get(
        "wall_clock_cutoffs", (payload.get("funnel") or {}).get("wall_clock_cutoffs")
    )
    if isinstance(count, dict):
        return f"{count['candidates']} designs, {count['grid_samples']} grid samples"
    return None if count is None else str(count)


def with_pick_note(text: str, banner: str, folder: Path) -> str:
    """report.md with verify's note under the banner when no finalist passed (P7)."""
    path = folder / "verified.json"
    note = json.loads(path.read_text("utf-8")).get("pick_note") if path.is_file() else ""
    if not note:
        return text
    head = f"{banner}\n\n" if banner else ""
    return f"{head}{note}\n\n{text.removeprefix(head)}"


def cutoffs_section(folder: Path) -> str:
    """What the wall-clock safety limit dropped in each stage, and the CPU its workers got; empty
    for a run that recorded neither."""
    share = {r["stage"]: r["cpu_share"] for r in read_timings(folder) if "cpu_share" in r}
    rows = []
    for stage, name in CUTOFF_FILES:
        cut = _cutoffs_of(folder, name)
        if cut is None and stage not in share:
            continue
        cpu = f"{share[stage]:.0%}" if stage in share else "not recorded"
        rows.append(f"| {stage} | {cut or 'not recorded'} | {cpu} |")
    if not rows:
        return ""
    lines = [
        "",
        "## Cut-offs",
        "",
        "Work dropped by the wall-clock safety limit. It says the PC gave the engine too little"
        " processor time, not that a design was bad; with any cut-off the same seed can give other"
        " finalists.",
        "",
        "| stage | dropped by the wall clock | processor share of a busy worker |",
        "|---|---|---|",
        *rows,
    ]
    low = [s for s, v in share.items() if v < number("worker_cpu_share_min")]
    if low:
        lines += [
            "",
            f"**The workers got far less processor time than expected: {', '.join(low)}.**",
        ]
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
