"""The masses a built airframe carries that the SPEC component list leaves out (P5): glue and
reinforcement, wiring, control linkages and landing gear, as itemized lines on the own-mass basis.

The search, `derive` and the balance stay on the SPEC list (`mass.mass_items`), so the derived
MTOW and every decoded design are unchanged; a design judged at its own mass carries these too.
"""

from aeroforge.constants import number
from aeroforge.mass import (
    BASIS_OWN,
    BATTERY,
    PAYLOAD,
    MassItem,
    cg_range,
    mass_items,
    require_mass_basis,
    servo_mass_kg,
)
from aeroforge.models import Design, Requirements

GLUE, WIRING, LINKAGES, GEAR = "glue", "wiring", "linkages", "landing_gear"


def missing_items(
    d: Design, items: tuple[MassItem, ...], recovery: str, servo_kg: float | None = None
) -> tuple[MassItem, ...]:
    """The added lines for the SPEC items of d, all at the aft CG of those items (assumed): the
    aft CG, which the static check reads and the balance sets, stays where it was, and the CG range
    only narrows. Gear is carried only by a design that lands on wheels."""
    skins = {s.name for s in d.surfaces} | {b.name for b in d.bodies}
    structure = [i for i in items if i.name in skins or i.name.endswith("_spar")]
    servos = [i for i in items if i.name.endswith("_servo")]
    powered = (BATTERY, "avionics")
    electrical = servos + [i for i in items if i.name in powered or i.name.endswith("_drive")]
    carried = [i for i in items if i.name != PAYLOAD]
    count = round(sum(i.mass_kg for i in servos) / (servo_kg or number("servo_mass_kg")))
    lines = {
        GLUE: number("glue_reinforcement_frac") * sum(i.mass_kg for i in structure),
        WIRING: number("wiring_frac_of_electrical") * sum(i.mass_kg for i in electrical),
        LINKAGES: count * number("linkage_mass_per_servo_kg"),
        GEAR: number("landing_gear_frac") * sum(i.mass_kg for i in carried)
        if recovery == "wheels"
        else 0.0,
    }
    x, y, z = (float(v) for v in cg_range(items)[1])
    return tuple(
        MassItem(name=name, mass_kg=kg, xyz_m=(x, y, z)) for name, kg in lines.items() if kg > 0.0
    )


def flown_items(
    d: Design, req: Requirements, payload_mass_kg: float, mass_basis: str = BASIS_OWN
) -> tuple[MassItem, ...]:
    """The mass items of a mass basis: the SPEC list, plus the missing lines on the own basis."""
    items = mass_items(d, req, payload_mass_kg)
    if require_mass_basis(mass_basis) != BASIS_OWN:
        return items
    return items + missing_items(d, items, req.recovery, servo_mass_kg(req))
