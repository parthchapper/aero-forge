"""What an own-mass check (P1) says about itself: the basis of each check and the report note."""

from aeroforge.corrections import cruise_power_factor, mass_factor, stall_speed_factor
from aeroforge.mass import BASIS_OWN, MassItem, installed_power_w, total_mass_kg
from aeroforge.models import Requirements

BASIS_OF = {  # which mass each check reads when a design is judged at its own mass
    "stall": BASIS_OWN,
    "trim": BASIS_OWN,
    "static": "n/a",
    "lateral": "n/a",
    "stall_order": BASIS_OWN,
    "mass": "both (component sum vs baseline MTOW)",
    "power": BASIS_OWN,
    "energy": BASIS_OWN,
    "structure": BASIS_OWN,
    "efficiency": BASIS_OWN,
    "fit": "n/a",
}


def tag_basis(results: list) -> list:
    """The check results with a `basis` entry in each detail (mission checks are "n/a")."""
    return [
        r.model_copy(update={"detail": {**r.detail, "basis": BASIS_OF.get(r.id, "n/a")}})
        for r in results
    ]


def basis_note(items: tuple[MassItem, ...], req: Requirements) -> str:
    """The report line that says what the own-mass basis was."""
    own = total_mass_kg(items) * mass_factor()
    return (
        f"mass basis: own. Flight weight {own:.3f} kg (component sum x {mass_factor():.2f})"
        f" instead of the baseline MTOW {req.mtow_kg:.3f} kg"
        f" ({100 * (own / req.mtow_kg - 1):+.1f} %); installed"
        f" power {installed_power_w(req):.0f} W as built (a motor scaled to own mass would be"
        f" {installed_power_w(req, own):.0f} W; constants.yaml own_installed_power); battery"
        f" {req.battery_wh:.1f} Wh in both; energy sized at cruise P3; mass compares the component"
        " sum with the baseline MTOW in both bases. Validation corrections (Fix/validation.md):"
        f" mass x {mass_factor():.2f}, stall speed x {stall_speed_factor():.2f}, cruise power x"
        f" {cruise_power_factor():.2f}"
    )
