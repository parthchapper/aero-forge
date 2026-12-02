"""P2 (Fix/plan2.md): the report.md mass breakdown by part."""

from pathlib import Path

import pytest

from aeroforge.brief import load_brief
from aeroforge.derive import derive
from aeroforge.mass import mass_items, total_mass_kg
from aeroforge.mass_report import PARTS, _parts_kg, mass_rows
from aeroforge.prepare import prepare
from aeroforge.reference import reference_genome
from aeroforge.resolve import bounds_of

BRIEF = Path(__file__).parent / "fixtures" / "brief_sample.yaml"


@pytest.mark.parametrize("name", ["conventional", "twin_boom_twin_engine"])
def test_the_breakdown_parts_add_up_to_the_component_total(name: str) -> None:
    b = load_brief(BRIEF)
    req = derive(b)
    d = prepare(reference_genome(name), req, b.payload_mass_kg, bounds_of(b)).design
    items = mass_items(d, req, b.payload_mass_kg)
    parts = _parts_kg(d, items)
    assert list(parts) == list(PARTS)
    assert sum(parts.values()) == pytest.approx(total_mass_kg(items), rel=1e-12)


def test_the_mass_section_names_the_material_and_the_unmodelled_wiring() -> None:
    b = load_brief(BRIEF)
    req = derive(b)
    d = prepare(reference_genome("conventional"), req, b.payload_mass_kg, bounds_of(b)).design
    text = "\n".join(mass_rows(d, req, b.payload_mass_kg, "own"))
    assert "foam board" in text and "| wiring and connectors | not modelled |" in text
