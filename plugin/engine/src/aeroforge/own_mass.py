"""What an own-mass check (P1) says about itself: the basis of each check and the report note."""

from aeroforge.mass import BASIS_OWN, MassItem, installed_power_w, total_mass_kg
from aeroforge.models import Requirements

BASIS_OF = {  # which mass each check reads when a design is judged at its own mass
    "stall": BASIS_OWN,
    "trim": BASIS_OWN,
    "static": "n/a",
    "lateral": "n/a",
    "stall_order": BASIS_OWN,
    "mass": "own (component sum vs the mass target)",
    "power": BASIS_OWN,
    "energy": BASIS_OWN,
    "structure": BASIS_OWN,
    "efficiency": BASIS_OWN,
    "fit": "n/a",
}


def mass_target_kg(req: Requirements, own: bool) -> float:
    """What the mass check holds the component sum to [kg]: the derived MTOW, or on the own basis
    the target closed on the same itemized masses (P7; files without one: the derived MTOW)."""
    return req.mass_target_kg or req.mtow_kg if own else req.mtow_kg


def own_requirements(req: Requirements) -> Requirements:
    """req with the motor of the mass target (P7: refine and what follows it, never the search).
    The target's closure weighs a motor sized at the target, so the design flies that one: its
    mass is in the own mass and the power check keeps its limit. Unchanged without a target, and
    for a file with a finished weight (own_weight.py fits those)."""
    if req.finished_kg is not None:
        return req
    return req.model_copy(update={"motor_mtow_kg": req.mass_target_kg})


def mass_margins(
    total_kg: float, req: Requirements, mass_max_kg: float | None, own: bool
) -> tuple[dict[str, float], dict[str, float | str]]:
    """(margins, detail) of the mass check. A mass limit the user sets is hard: the derived MTOW
    must meet it, and on the own basis so must the design's own mass. With a finished weight the
    own basis judges only the user's limit: the closure margin is printed, never judged."""
    target = mass_target_kg(req, own)
    if own and req.finished_kg is not None:
        limit = {"no_limit": 1.0}
        if mass_max_kg is not None:
            limit = {"mass_max": (mass_max_kg - total_kg) / mass_max_kg}
        return limit, {
            "component_sum_kg": total_kg,
            "mtow_kg": req.mtow_kg,
            "closure": (target - total_kg) / target,
        }
    margins = {"closure": (target - total_kg) / target}
    detail: dict[str, float | str] = {"component_sum_kg": total_kg, "mtow_kg": req.mtow_kg}
    if mass_max_kg is not None:
        heaviest = max(req.mtow_kg, total_kg) if target != req.mtow_kg else req.mtow_kg
        margins["mass_max"] = (mass_max_kg - heaviest) / mass_max_kg
    if target != req.mtow_kg:
        detail["mass_target_kg"] = target
    return margins, detail


def tag_basis(results: list) -> list:
    """The check results with a `basis` entry in each detail (mission checks are "n/a")."""
    return [
        r.model_copy(update={"detail": {**r.detail, "basis": BASIS_OF.get(r.id, "n/a")}})
        for r in results
    ]


def basis_note(items: tuple[MassItem, ...], req: Requirements) -> str:
    """The report line that says what the own-mass basis was."""
    own = total_mass_kg(items)
    mass_rule = (
        f"mass compares the component sum with the {mass_target_kg(req, True):.3f} kg mass target"
        if req.finished_kg is None
        else "weight alone fails nothing, only a mass limit the brief sets"
    )
    return (
        f"mass basis: own. Flight weight {own:.3f} kg (sum of component masses) instead of the"
        f" baseline MTOW {req.mtow_kg:.3f} kg ({100 * (own / req.mtow_kg - 1):+.1f} %); installed"
        f" power {installed_power_w(req):.0f} W as built (a motor scaled to own mass would be"
        f" {installed_power_w(req, own):.0f} W; constants.yaml own_installed_power); battery"
        f" {req.battery_wh:.1f} Wh in both; energy sized at cruise P3; {mass_rule}"
    )
