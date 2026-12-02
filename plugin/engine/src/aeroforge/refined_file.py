"""refined.json (P3): read the refined finalists and check one at its own mass for verify."""

import json
from pathlib import Path

import numpy as np

from aeroforge.candidate import Candidate, decoded_desc
from aeroforge.mission_fit import fit_unit
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.refine_eval import own_result
from aeroforge.resolve import bounds_of
from aeroforge.style import features, packaged_model, score

REFINED_FILE = "refined.json"


def read_refined(folder: Path) -> list[dict] | None:
    """Refined finalists in refined.json's (repaired-first) order; None when refine has not run."""
    path = folder / REFINED_FILE
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))["finalists"]


def entry_req(req: Requirements, entry: dict) -> Requirements:
    """req with the battery Wh refine chose for this finalist (unchanged without one)."""
    wh = entry.get("battery_wh")
    return req if wh is None else req.model_copy(update={"battery_wh": float(wh)})


def verify_refined(entry: dict, brief: Brief, req: Requirements) -> tuple[Candidate, Design | None]:
    """Tier-2 candidate of a refined finalist at its own mass and battery (verify's row inputs)."""
    genome, r = np.array(entry["genome"], float), entry_req(req, entry)
    g = tuple(float(v) for v in genome)
    res = own_result(genome, brief, r)
    if res.report is None or res.design is None:
        return Candidate(g, None, 0.0, None, None, res.reason), None
    rep, bounds = res.report, bounds_of(brief)
    adjust = Adjust(
        body_shift_m=rep.body_shift_m,
        fin_scale=rep.fin_scale,
        add_fin=rep.added_fin,
        incidence_deg=rep.incidence_deg,
        bounds=bounds,
    )
    style = score(features(res.design), packaged_model())
    x = decoded_desc(genome, r, bounds)
    fit = fit_unit(brief, res.design)
    return Candidate(g, x, style, rep, adjust, None, fit=fit), res.design
