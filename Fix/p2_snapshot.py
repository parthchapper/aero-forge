"""P2 frozen-value snapshot: every mass-sensitive value of every committed reference design.

Run with the engine venv from plugin/engine:
    <venv python> ../../Fix/p2_snapshot.py ../../Fix/p2_frozen_before.json

Covers: the 44 reference genomes on the sample brief at tier 1 (golden P1 requirements), the
3 tier-2 references and the P1 finalists f00-f02 at tier 2 (as in golden_main_baseline.json),
all 10 P1 finalists at tier 1 on the P1 brief, and the 5 committed winners on their brief.
Per design: spar tube per surface, mass items, total mass, and every check margin in both mass
bases. `--diff OLD NEW OUT.md` writes the old/new/% table grouped by cause.
"""

import json
import sys
from pathlib import Path

import numpy as np

from aeroforge.brief import load_brief
from aeroforge.checks import evaluate
from aeroforge.mass import mass_items, total_mass_kg
from aeroforge.models import Requirements
from aeroforge.reference import reference_genome, reference_names

FIX = Path("tests/fixtures")


def _one(genome: np.ndarray, brief, req: Requirements, tier: int) -> dict:
    design, base = evaluate(genome, brief, req, tier, "baseline")
    _, own = evaluate(genome, brief, req, tier, "own")
    items = mass_items(design, req, brief.payload_mass_kg)
    return {
        "spar_od_mm": {s.name: round(s.spar.od_m * 1000, 3) for s in design.surfaces},
        "mass_kg": {it.name: it.mass_kg for it in items},
        "total_mass_kg": total_mass_kg(items),
        "baseline": {c.id: c.margin for c in base.checks},
        "own": {c.id: c.margin for c in own.checks},
        "passable_baseline": base.passable,
    }


def snapshot() -> dict:
    golden = json.loads((FIX / "p1_ref/golden_main_baseline.json").read_text("utf-8"))
    sample = load_brief(FIX / "brief_sample.yaml")
    greq = Requirements.model_validate(golden["req"])
    p1 = load_brief(FIX / "missions/p1_coastline.yaml")
    p1req = Requirements.model_validate_json((FIX / "p1_ref/requirements.json").read_text("utf-8"))
    fins = json.loads((FIX / "p1_ref/finalists.json").read_text("utf-8"))["finalists"]
    wbrief = load_brief(FIX / "winners/brief.yaml")
    wreq = Requirements.model_validate_json((FIX / "winners/requirements.json").read_text("utf-8"))
    out: dict = {"tier1_refs": {}, "tier2_refs": {}, "p1_tier1": {}, "p1_tier2": {}, "winners": {}}
    for name in reference_names():
        out["tier1_refs"][name] = _one(reference_genome(name), sample, greq, 1)
    for name in golden["tier2"]:
        out["tier2_refs"][name] = _one(reference_genome(name), sample, greq, 2)
    for f in fins:
        g = np.array(f["genome"])
        out["p1_tier1"][f["id"]] = _one(g, p1, p1req, 1)
        if f["id"] in golden["p1_tier2"]:
            out["p1_tier2"][f["id"]] = _one(g, p1, p1req, 2)
    for k in range(5):
        w = json.loads((FIX / f"winners/winner_{k}.json").read_text("utf-8"))
        out["winners"][f"winner_{k}"] = _one(np.array(w["genome"]), wbrief, wreq, 1)
    return out


def _pct(old: float, new: float) -> str:
    return "n/a" if old == 0 else f"{100 * (new - old) / abs(old):+.1f}%"


def diff(old: dict, new: dict) -> str:
    """Markdown tables: spar, total mass, then each check margin, per design (changed rows only)."""
    causes = {"spar_od_mm": "Spar size (catalogue sizing)", "total_mass_kg": "Total mass (skin + spar)"}
    lines = ["# P2 frozen-value diff", ""]
    for key, title in causes.items():
        lines += [f"## {title}", "", "| group | design | part | old | new | change |", "|---|---|---|---|---|---|"]
        for grp, designs in old.items():
            for name, o in designs.items():
                n = new[grp][name]
                vals = o[key] if isinstance(o[key], dict) else {"": o[key]}
                nvals = n[key] if isinstance(n[key], dict) else {"": n[key]}
                for part, ov in vals.items():
                    nv = nvals.get(part, float("nan"))
                    if abs(nv - ov) > 1e-9:
                        lines.append(f"| {grp} | {name} | {part} | {ov:.4g} | {nv:.4g} | {_pct(ov, nv)} |")
        lines.append("")
    lines += ["## Check margins (consequence of the mass change)", "",
              "| group | design | basis | check | old | new | pass flip |", "|---|---|---|---|---|---|---|"]
    for grp, designs in old.items():
        for name, o in designs.items():
            n = new[grp][name]
            for basis in ("baseline", "own"):
                for cid, ov in o[basis].items():
                    nv = n[basis].get(cid, float("nan"))
                    if abs(nv - ov) > 1e-9:
                        flip = "yes" if (ov >= 0) != (nv >= 0) else ""
                        lines.append(f"| {grp} | {name} | {basis} | {cid} | {ov:+.3f} | {nv:+.3f} | {flip} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if sys.argv[1] == "--diff":
        a, b = (json.loads(Path(p).read_text("utf-8")) for p in sys.argv[2:4])
        Path(sys.argv[4]).write_text(diff(a, b), "utf-8")
    else:
        Path(sys.argv[1]).write_text(json.dumps(snapshot(), indent=1, sort_keys=True), "utf-8")
