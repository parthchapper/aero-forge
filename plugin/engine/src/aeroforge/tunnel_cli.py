"""`tunnel D [--finalist F]` (P4): the virtual wind tunnel of one finalist.

Reads the design dir like `check` does (the finalist asked for, else the adopted design, else the
verified pick; a refined finalist with its refined genome and requirements), judges it at its own
mass and writes `tunnel/<finalist>.json` (and `.md`, the same in words) in the design dir."""

import json
import logging
import time
from pathlib import Path

from aeroforge.brief import load_brief
from aeroforge.cg_rule import evaluate_placed
from aeroforge.mass import BASIS_OWN
from aeroforge.physics_cli import BRIEF_FILE, REQUIREMENTS_FILE, Summary, check_genome, requirements
from aeroforge.search_cli import write_json
from aeroforge.tunnel import analyse
from aeroforge.tunnel_model import TunnelResult
from aeroforge.tunnel_report import tunnel_md

log = logging.getLogger(__name__)
TUNNEL_DIR = "tunnel"


def tunnel_path(folder: Path, finalist: str) -> Path:
    """Where the tunnel file of a finalist lives."""
    return folder / TUNNEL_DIR / f"{finalist}.json"


def run_tunnel(folder: Path, finalist: str | None) -> tuple[TunnelResult, Path]:
    """Tunnel one finalist of a design dir; writes and returns its file."""
    b = load_brief(folder / BRIEF_FILE)
    base = requirements(folder / REQUIREMENTS_FILE)
    genome, fid, req = check_genome(folder, finalist, base, b)
    design, _ = evaluate_placed(genome, b, req, BASIS_OWN)  # the design verify delivers
    result = analyse(design, req, b.payload_mass_kg, folder.name, str(fid))
    out = tunnel_path(folder, str(fid))
    out.parent.mkdir(exist_ok=True)
    write_json(out, result.model_dump(mode="json"))
    out.with_suffix(".md").write_text(tunnel_md(result), encoding="utf-8", newline="\n")
    return result, out


def tunnel_or_none(folder: Path, finalist: str) -> dict | None:
    """The tunnel file of the pick for `report`, made first when there is none. None when the
    tunnel fails on the pick: that never stops a report."""
    path = tunnel_path(folder, finalist)
    try:
        if not path.is_file():
            run_tunnel(folder, finalist)
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # whatever the tunnel does, the report goes on without it
        log.warning("no tunnel file for %s: %s: %s", finalist, type(exc).__name__, exc)
        return None


def tunnel_cmd(folder: Path, finalist: str | None) -> tuple[Summary, int]:
    """`tunnel`: the summary names the file, the headline numbers and every flagged gap."""
    start = time.perf_counter()
    result, out = run_tunnel(folder, finalist)
    dv, dp = result.derived, result.design_point
    return {
        "cmd": "tunnel",
        "finalist": result.finalist,
        "tunnel_file": str(out),
        "cl_alpha_per_rad": round(dv.cl_alpha_per_rad, 3),
        "static_margin": round(dv.static_margin, 3),
        "cruise": {
            "alpha_deg": round(dp.alpha_deg, 2),
            "cd": round(dp.cd, 5),
            "l_over_d": round(dp.l_over_d, 2),
        },
        "bodies": {b.name: b.treatment for b in result.bodies},
        "flagged": [
            {"quantity": r.quantity, "tier": t, "gap_pct": round(g, 1), "reason": why}
            for r in result.comparison
            for t, g, why in (
                (1, r.gap_tier1_pct, r.reason_tier1),
                (2, r.gap_tier2_pct, r.reason_tier2),
            )
            if why is not None
        ],
        "wall_time_s": round(time.perf_counter() - start, 1),
    }, 0
