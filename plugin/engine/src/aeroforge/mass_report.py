"""report.md mass breakdown by part (P2): what each kind of part weighs, from the same mass items
the checks use, so the table always adds up to the design's own mass."""

from aeroforge.mass import (
    BATTERY,
    MODULES,
    PAYLOAD,
    drive_masses_kg,
    sheet_areal_density_kg_m2,
    sheet_material,
    total_mass_kg,
)
from aeroforge.missing_mass import GEAR, GLUE, LINKAGES, WIRING, flown_items
from aeroforge.models import Design, Requirements
from aeroforge.own_mass import mass_target_kg

KINDS = (
    "skins",
    "spars",
    "motors",
    "ESC",
    "propellers",
    "battery",
    "servos",
    "payload",
    "avionics",
    GLUE,
    WIRING,
    LINKAGES,
    GEAR,
)
JOINTS = "wingtip_joints"  # plan 4 T5: a row only for a drone that docks


def _instances(mirrored: bool) -> int:
    return 2 if mirrored else 1


def part_masses_kg(d: Design, req: Requirements, payload_mass_kg: float) -> dict[str, float]:
    """Mass [kg] by kind of part: skins (wing skins and body shells), spars, motors, ESC,
    propellers, battery, servos, payload, avionics and the P5 lines. Every mass item lands in
    exactly one kind;
    a mass item of an unknown kind raises, so no part is silently left out."""
    items = flown_items(d, req, payload_mass_kg)
    skins = {s.name for s in d.surfaces} | {b.name for b in d.bodies}
    motors = sum(_instances(p.mirrored) for p in d.propulsors)
    motor_kg, esc_kg = drive_masses_kg(d, req)
    out = dict.fromkeys(KINDS, 0.0)
    for it in items:
        if it.name in skins:
            kind = "skins"
        elif it.name.endswith("_spar"):
            kind = "spars"
        elif it.name.endswith("_servo"):
            kind = "servos"
        elif it.name.endswith("_prop"):
            kind = "propellers"
        elif it.name.endswith("_drive"):
            continue  # split into motors and ESC below, from the same sizing
        elif it.name in (JOINTS, MODULES):
            kind = it.name
            out[kind] = 0.0
        elif it.name in (BATTERY, PAYLOAD, "avionics", GLUE, WIRING, LINKAGES, GEAR):
            kind = it.name
        else:
            raise ValueError(f"mass item {it.name!r} has no part kind in the breakdown")
        out[kind] += it.mass_kg
    out["motors"], out["ESC"] = motors * motor_kg, motors * esc_kg
    return out


def mass_breakdown_rows(d: Design, req: Requirements, payload_mass_kg: float) -> list[str]:
    """Markdown table: part, mass [g], share of the own mass, and what it is made of; then the
    own mass against the baseline MTOW the search judged it at."""
    parts = part_masses_kg(d, req, payload_mass_kg)
    own = total_mass_kg(flown_items(d, req, payload_mass_kg))
    tubes = ", ".join(f"{s.name} {s.spar.od_m * 1000:.0f} mm" for s in d.surfaces)
    what = {
        "skins": f"{sheet_material()}, {sheet_areal_density_kg_m2():g} kg/m2 x wetted area",
        "spars": f"carbon tube: {tubes}",
        GLUE: "assumed share of skin and spar mass",
        WIRING: "assumed share of electrical mass",
        LINKAGES: "assumed per servo",
        GEAR: "assumed share; wheels only",
        JOINTS: "assumed: pin, funnel, latch, winch, line and fork on both tips",
        MODULES: "assumed: 25 g a joint, 10 g a module for its board and contacts",
    }
    rows = ["| part | mass g | share | basis |", "|---|---|---|---|"]
    for name, kg in parts.items():
        rows.append(f"| {name} | {kg * 1000:.0f} | {kg / own:.1%} | {what.get(name, '')} |")
    rows += [
        f"| **own mass** | **{own * 1000:.0f}** | 100% | sum of the rows above |",
        "",
        f"- Baseline MTOW (search): {req.mtow_kg * 1000:.0f} g; own mass is "
        f"{(own - req.mtow_kg) / req.mtow_kg:+.1%} of it.",
        f"- Mass target: {mass_target_kg(req, True) * 1000:.0f} g (the derived MTOW with the glue,"
        " wiring and linkage lines counted, as in the table)."
        if req.mass_target_kg and req.finished_kg is None
        else f"- Motor, propeller, wing and spars are sized for {req.finished_kg * 1000:.0f} g;"
        " weight alone fails nothing, only a mass limit the brief sets."
        if req.finished_kg
        else "- Mass target: the baseline MTOW (requirements.json has no own-mass target).",
    ]
    return rows
