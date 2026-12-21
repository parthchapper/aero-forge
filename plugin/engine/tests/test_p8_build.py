"""P8: build method, printers and materials, printed mass on the own basis."""

import json

import pytest

from aeroforge.constants import load_table, number
from aeroforge.derive import derive
from aeroforge.errors import InputError
from aeroforge.facet_query import surface_area_m2
from aeroforge.mass import BASIS_BASELINE, mass_items, total_mass_kg
from aeroforge.missing_mass import flown_items, missing_items
from aeroforge.models import Body, Brief, Build, Design, Polyhedron, Requirements
from aeroforge.print_build import PART_CLASSES, assignment, build_of, materials, printers
from aeroforge.print_mass import (
    body_volume_m3,
    polyhedron_volume_m3,
    printed_items,
    shell_kg,
)
from aeroforge.print_report import build_section, ignored_notes

PRINT = Build(method="print", printer="generic_256")


def _box_body() -> Body:
    """A 0.4 x 0.2 x 0.1 m closed box body (outward faces), as in test_faceted_u2_physics."""
    v = [(x, y, z) for x in (0.0, 0.4) for y in (-0.1, 0.1) for z in (-0.05, 0.05)]
    quads = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
    poly = Polyhedron(vertices_m=tuple(v), faces=tuple(f[::-1] for f in quads))
    return Body(
        name="box",
        mirrored=False,
        nose_m=(1.0, 0.0, 0.3),
        length_m=0.4,
        half_width_m=0.1,
        half_height_m=0.05,
        section_exp=2.0,
        nose_frac=0.5,
        tail_frac=0.5,
        tail_radius_frac=0.1,
        facets=poly,
    )


def _brief(b: Brief, **kw: object) -> Brief:
    return Brief.model_validate({**b.model_dump(exclude_unset=True), **kw})


def test_a_foam_brief_derives_requirements_without_a_build_key(sample_brief: Brief) -> None:
    req = derive(sample_brief)
    assert req.build is None and "build" not in json.loads(req.model_dump_json())
    explicit = derive(_brief(sample_brief, build_method="foam"))
    assert explicit.model_dump_json() == req.model_dump_json()


def test_foam_flown_items_are_the_1x_list_unchanged(
    sample_req: Requirements, sample_brief: Brief, conventional: Design
) -> None:
    items = mass_items(conventional, sample_req, sample_brief.payload_mass_kg)
    assert printed_items(conventional, items, sample_req) is items
    old = items + missing_items(conventional, items, sample_req.recovery)
    assert flown_items(conventional, sample_req, sample_brief.payload_mass_kg) == old


def test_a_print_brief_carries_its_build_into_the_requirements(sample_brief: Brief) -> None:
    req = derive(_brief(sample_brief, build_method="print"))
    assert req.build == Build(method="print", printer=number_printer())
    again = Requirements.model_validate_json(req.model_dump_json())
    assert again.build == req.build


def number_printer() -> str:
    return str(load_table("constants")["print_default_printer"]["value"])


def test_a_bad_printer_or_material_is_bad_input(sample_brief: Brief) -> None:
    with pytest.raises(InputError, match="printer"):
        build_of(_brief(sample_brief, build_method="print", printer="nope"))
    with pytest.raises(InputError, match="part class"):
        build_of(_brief(sample_brief, build_method="print", print_materials={"wing": "pla"}))
    with pytest.raises(InputError, match="material"):
        build_of(_brief(sample_brief, build_method="print", print_materials={"bumper": "gold"}))


@pytest.mark.parametrize("method", ["foam", "print", "hybrid"])
def test_every_part_class_gets_exactly_one_known_material(method: str) -> None:
    build = None if method == "foam" else Build(method=method, printer="generic_256")
    got = assignment(build)
    assert list(got) == list(PART_CLASSES)
    assert all(m in materials() for m in got.values())


def test_overrides_and_hybrid_wings_change_only_their_class() -> None:
    base = assignment(Build(method="hybrid", printer="generic_256"))
    printed = assignment(Build(method="hybrid", printer="generic_256", hybrid_wings="print"))
    assert base["skin_wing"] == "foam_board" and printed["skin_wing"] == "lw_pla"
    changed = assignment(PRINT.model_copy(update={"materials": {"bumper": "petg"}}))
    assert changed["bumper"] == "petg"
    assert {k: v for k, v in changed.items() if k != "bumper"} == {
        k: v for k, v in assignment(PRINT).items() if k != "bumper"
    }


def test_printed_mass_of_a_box_body_is_shell_volume_times_density() -> None:
    body = _box_body()
    assert polyhedron_volume_m3(body.facets) == pytest.approx(0.4 * 0.2 * 0.1)
    assert body_volume_m3(body) == pytest.approx(0.008)
    area, wall = 0.28, printers()["generic_256"]["wall_m"]
    rho = materials()["lw_pla"]["density_kg_m3"]
    shell = area * wall + 0.008 * number("print_infill_frac")
    assert surface_area_m2(body.facets) == pytest.approx(area)
    assert shell_kg(area, 0.008, "lw_pla", PRINT) == pytest.approx(rho * shell)


def test_a_printed_design_reweighs_skins_and_adds_its_printed_parts(
    sample_req: Requirements, sample_brief: Brief, conventional: Design
) -> None:
    printed = sample_req.model_copy(update={"build": PRINT})
    foam = flown_items(conventional, sample_req, sample_brief.payload_mass_kg)
    pr = flown_items(conventional, printed, sample_brief.payload_mass_kg)
    names = {i.name for i in pr} - {i.name for i in foam}
    assert any(n.endswith("_root") for n in names) and any(n.endswith("_mount") for n in names)
    skins = {s.name for s in conventional.surfaces} | {b.name for b in conventional.bodies}
    by_foam, by_print = {i.name: i for i in foam}, {i.name: i for i in pr}
    assert all(by_print[n].mass_kg != by_foam[n].mass_kg for n in skins)
    # the baseline (search) basis never sees the build
    base = flown_items(conventional, printed, sample_brief.payload_mass_kg, BASIS_BASELINE)
    assert base == mass_items(conventional, sample_req, sample_brief.payload_mass_kg)
    assert total_mass_kg(pr) > 0


def test_the_report_section_lists_materials_and_is_empty_for_plain_foam(
    sample_req: Requirements, sample_brief: Brief, conventional: Design
) -> None:
    assert build_section(sample_brief, sample_req, conventional) == ""
    b = _brief(sample_brief, build_method="print")
    text = build_section(b, sample_req.model_copy(update={"build": PRINT}), conventional)
    assert "## Build and materials" in text and "| skin_wing | LW-PLA (foamed) |" in text
    assert "| material | mass g |" in text


def test_print_fields_on_a_foam_brief_are_reported_as_ignored(sample_brief: Brief) -> None:
    b = _brief(sample_brief, printer="ender3", hybrid_wings="print")
    notes = ignored_notes(b)
    assert any("`printer`" in n for n in notes) and any("`hybrid_wings`" in n for n in notes)
