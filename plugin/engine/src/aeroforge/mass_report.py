"""report.md mass section (plan2 P2): the sheet material and the mass breakdown by part."""

from aeroforge.constants import constant, number
from aeroforge.mass import BATTERY, PAYLOAD, MassBasis, MassItem, mass_items, total_mass_kg
from aeroforge.models import Design, Requirements

PARTS = (
    "wing and tail skins",
    "body shells",
    "spars",
    "motors",
    "ESCs",
    "propellers",
    "battery",
    "servos",
    "payload",
    "avionics",
)
SUFFIX_PART = {
    "spar": "spars",
    "servo": "servos",
    "prop": "propellers",
    BATTERY: "battery",
    PAYLOAD: "payload",
    "avionics": "avionics",
}


def material_row() -> str:
    """The sheet material every skin is cut from and its areal density."""
    name = constant("constants", "sheet_material")
    density = number("sheet_areal_density_kg_m2")
    return (
        f"- skins, shells and panels: {name}, {density:g} kg/m2 (assumed until a sheet is weighed)"
    )


def _parts_kg(design: Design, items: tuple[MassItem, ...]) -> dict[str, float]:
    """Mass per part class [kg]; motor and ESC split the drive items by their specific powers."""
    skins = {s.name for s in design.surfaces}
    shells = {b.name for b in design.bodies}
    motor_w = 1 / number("motor_specific_power_w_per_kg")
    motor_share = motor_w / (motor_w + 1 / number("esc_specific_power_w_per_kg"))
    out = dict.fromkeys(PARTS, 0.0)
    for it in items:
        if it.name in skins:
            out["wing and tail skins"] += it.mass_kg
        elif it.name in shells:
            out["body shells"] += it.mass_kg
        elif it.name.endswith("_drive"):
            out["motors"] += it.mass_kg * motor_share
            out["ESCs"] += it.mass_kg * (1 - motor_share)
        else:
            out[SUFFIX_PART.get(it.name.rsplit("_", 1)[-1], it.name)] += it.mass_kg
    return out


def mass_rows(
    design: Design, req: Requirements, payload_mass_kg: float, basis: MassBasis
) -> list[str]:
    """report.md mass section: the sheet material and a breakdown table by part."""
    items = mass_items(design, req, payload_mass_kg, basis)
    total = total_mass_kg(items)
    rows = [
        material_row(),
        f"- breakdown at mass basis {basis!r} (motors and ESCs sized at that basis):",
        "",
        "| part | mass kg | share |",
        "|---|---|---|",
    ]
    for part, kg in _parts_kg(design, items).items():
        rows.append(f"| {part} | {kg:.3f} | {100 * kg / total:.1f} % |")
    rows += [
        "| wiring and connectors | not modelled | - |",
        f"| **total** | **{total:.3f}** | baseline MTOW {req.mtow_kg:.3f} kg |",
    ]
    return rows
