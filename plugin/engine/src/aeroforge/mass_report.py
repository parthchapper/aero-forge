"""report.md mass section (plan2 P2): the sheet material and the mass breakdown by part."""

from aeroforge.constants import constant, number


def material_row() -> str:
    """The sheet material every skin is cut from and its areal density."""
    name = constant("constants", "sheet_material")
    density = number("sheet_areal_density_kg_m2")
    return (
        f"- skins, shells and panels: {name}, {density:g} kg/m2 (assumed until a sheet is weighed)"
    )
