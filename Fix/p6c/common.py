"""Shared loading and judging for the p6c stability study. Report only: the engine is not edited.

The proposed rule is prototyped by overriding `static_margin_target` while the tier-2 balance runs,
so the engine's own body shift and box slide decide which CG is reachable.
"""

import json
from pathlib import Path

import aeroforge
import aeroforge.balance as balance_module
import aeroforge.prepare as prepare_module
import numpy as np
from aeroforge.brief import load_brief
from aeroforge.checks import evaluate
from aeroforge.mass import BASIS_OWN, cg_range, own_weight_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Requirements
from aeroforge.tier2 import tier2
from aeroforge.trim import tier1

REPO = Path(aeroforge.__file__).parents[4]
FIXTURES = REPO / "plugin/engine/tests/fixtures"
P1 = FIXTURES / "p1_ref"
HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
TARGET0, FLOOR, TOL = 0.125, 0.05, 0.001  # balance target, proposed floor, floor tolerance
ROUNDS = 6

_override: list[float | None] = [None, None]  # [wanted target, active target]
_number = prepare_module.number
_tier2_memo = prepare_module._tier2_memo.__wrapped__


def _patched_number(key: str, *rest: object) -> float:
    if key == "static_margin_target" and _override[1] is not None:
        return _override[1]
    return _number(key, *rest)


def _patched_tier2(genome: bytes, req: str, payload: float, bounds: str, tubes: tuple):  # noqa: ANN202
    prepare_module._prepare_memo(genome, req, payload, bounds, tubes)  # tier 1 at the usual target
    _override[1] = _override[0]
    try:
        return _tier2_memo(genome, req, payload, bounds, tubes)
    finally:
        _override[1] = None


prepare_module.number = _patched_number
balance_module.number = _patched_number
prepare_module._tier2_memo = _patched_tier2


def p1_brief():  # noqa: ANN201
    return load_brief(FIXTURES / "missions/p1_coastline.yaml")


def refined_rows() -> dict[str, dict]:
    data = json.loads((HERE / "inputs/refined.json").read_text("utf-8"))
    return {r["id"]: r for r in data["finalists"]}


def refined_input(fid: str) -> tuple[np.ndarray, Requirements]:
    row = refined_rows()[fid]
    return np.array(row["genome"], float), Requirements.model_validate(row["requirements"])


def judge(genome, brief, req, basis=BASIS_OWN, target=None, size=True):  # noqa: ANN001, ANN201
    """What `verify` computes (tier 2, spars sized); target overrides the tier-2 balance."""
    _override[0] = target
    try:
        return evaluate(genome, brief, req, 2, basis, size_spars=size)
    finally:
        _override[0] = None


def flown(design, req, brief, basis: str = BASIS_OWN):  # noqa: ANN001, ANN201
    """(mass items, (forward, aft) CG, weight) the checks of this basis use."""
    items = flown_items(design, req, brief.payload_mass_kg, basis)
    return items, cg_range(items), own_weight_kg(items, basis)


def steady(req) -> set[str]:  # noqa: ANN001
    return {p.id for p in req.points if p.gust_ms == 0.0}


def aft_margins(aero, req) -> dict[str, float]:  # noqa: ANN001
    """Static margin at the aft CG per flown (non-gust) point."""
    ids = steady(req)
    return {t.point: t.static_margin for t in aero.trims if t.cg == "aft" and t.point in ids}


def both_tiers(design, req, brief, basis: str = BASIS_OWN) -> dict:  # noqa: ANN001
    """CG, reference chord and aft-CG margins of a frozen design at tier 1 and tier 2."""
    _, cgs, weight = flown(design, req, brief, basis)
    a1, a2 = tier1(design, req, cgs, weight), tier2(design, req, cgs, weight)
    return {
        "cg_fwd_x": float(cgs[0][0]),
        "cg_aft_x": float(cgs[1][0]),
        "c_ref": float(a2.flight.c_ref_m),
        "tier1": aft_margins(a1, req),
        "tier2": aft_margins(a2, req),
    }


def _low(m: dict) -> tuple[float, float]:
    """(tier 1, tier 2) static margin at the worst flown point, as `check_static` reads it."""
    return min(m["tier1"].values()), min(m["tier2"].values())


def _next_target(tried: list[tuple[float, float]]) -> float:
    """Secant step on (target, excess over FLOOR); never nearer the tail than TARGET0."""
    if len(tried) == 1:
        return tried[0][0] - tried[0][1]
    (t0, e0), (t1, e1) = sorted(tried, key=lambda p: abs(p[1]))[:2]
    return max(TARGET0, t0 - e0 * (t1 - t0) / (e1 - e0)) if abs(e1 - e0) > 1e-5 else t0 - e0


def apply_rule(genome, brief, req, basis=BASIS_OWN, size=True):  # noqa: ANN001, ANN201
    """The proposed verify/refine rule: move the CG forward only as far as needed for the lower of
    tier 1 and tier 2 to reach FLOOR at the aft CG. Returns (design, report, info)."""
    target, history, tried = TARGET0, [], []
    stop = "round limit"
    for _ in range(ROUNDS):
        design, report = judge(genome, brief, req, basis, target, size)
        m = both_tiers(design, req, brief, basis)
        low1, low2 = _low(m)
        excess = min(low1, low2) - FLOOR
        history.append({"target": target, "cg_aft_x": m["cg_aft_x"], "sm1": low1, "sm2": low2})
        if (target == TARGET0 and excess >= -TOL) or abs(excess) <= TOL:
            stop = "met"
            break
        if tried and abs(excess - tried[-1][1]) < 1e-3 and abs(target - tried[-1][0]) > 0.01:
            stop = "the balance cannot move the CG further"
            break
        tried.append((target, excess))
        target = _next_target(tried)
    return design, report, {"history": history, "stop": stop, "margins": m}


def nose_x(design) -> float:  # noqa: ANN001
    """x of the body's nose, else of the foremost section."""
    if design.bodies:
        return float(min(b.nose_m[0] for b in design.bodies))
    return float(min(s.le_m[0] for w in design.surfaces for s in w.sections))
