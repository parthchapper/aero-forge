"""report.md "Build and materials" section (P8): how the airframe is made, the material of
each part class, and the own mass by material. A plain foam brief writes nothing (the report
stays byte-identical to 1.x); a foam brief that sets a print-only field gets a note saying it was
ignored, so no control is silently dead."""

from aeroforge.mass import total_mass_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, Requirements
from aeroforge.print_build import FOAM, assignment, materials
from aeroforge.print_mass import material_of

PRINT_ONLY = ("printer", "print_materials")


def ignored_notes(b: Brief) -> list[str]:
    """Print fields the brief sets that its build method does not use."""
    out = []
    if b.build_method == FOAM:
        out += [
            f"- `{f}` is set but ignored: build_method is foam."
            for f in PRINT_ONLY
            if getattr(b, f) is not None
        ]
    if b.build_method != "hybrid" and "hybrid_wings" in b.model_fields_set:
        out.append(f"- `hybrid_wings` is set but ignored: build_method is {b.build_method}.")
    return out


def _by_material(d: Design, req: Requirements, payload_mass_kg: float) -> dict[str, float]:
    mats = assignment(req.build)
    out: dict[str, float] = {}
    for it in flown_items(d, req, payload_mass_kg):
        key = material_of(it.name, d, mats)
        if key != "-":
            out[key] = out.get(key, 0.0) + it.mass_kg
    return out


def build_section(b: Brief, req: Requirements, d: Design) -> str:
    """The section text ("" for a plain foam brief)."""
    notes = ignored_notes(b)
    if req.build is None:
        return "\n".join(["", "## Build and materials", "", *notes]) + "\n" if notes else ""
    mats = assignment(req.build)
    table = materials()
    lines = [
        "",
        "## Build and materials",
        "",
        f"Build method **{req.build.method}**, printer `{req.build.printer}`. Materials and "
        "printer values are assumed until you confirm them (`data/materials.yaml`, "
        "`data/printers.yaml`).",
        "",
        "| part class | material | density kg/m3 |",
        "|---|---|---|",
    ]
    for part, key in mats.items():
        m = table[key]
        rho = f"{m['density_kg_m3']:g}" if m["density_kg_m3"] else "sheet_areal_density_kg_m2"
        lines.append(f"| {part} | {m['name']} | {rho} |")
    by = _by_material(d, req, b.payload_mass_kg)
    own = total_mass_kg(flown_items(d, req, b.payload_mass_kg))
    lines += ["", "| material | mass g | share of own mass |", "|---|---|---|"]
    lines += [f"| {table[k]['name']} | {v * 1000:.0f} | {v / own:.1%} |" for k, v in by.items()]
    lines += ["", *notes] if notes else []
    return "\n".join(lines) + "\n"
