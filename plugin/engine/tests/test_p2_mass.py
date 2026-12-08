"""P2: mass model consistency. One sheet material for skins, shells and the cut list; spars sized
to the trimmed P5/P6 load on finalists (verify, check), never in the search; a mass breakdown
by part in report.md. The box-body both-paths test is in test_faceted_u2_physics.py."""

import json
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

import aeroforge.mass_report as mr
import aeroforge.spar_sizing as sizing
from aeroforge.brief import load_brief
from aeroforge.checks import evaluate
from aeroforge.constants import constant, number
from aeroforge.genome import decode
from aeroforge.mass import MassItem, mass_items, spar_length_m, total_mass_kg
from aeroforge.mass_report import KINDS, mass_breakdown_rows, part_masses_kg
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.prepare import Prepared, prepare
from aeroforge.reference import reference_genome, reference_names
from aeroforge.report import assumed_constants
from aeroforge.resolve import bounds_of
from aeroforge.style import wing_surfaces

FIXTURES = Path(__file__).parent / "fixtures"
KEPT = "stock tube"  # every note of a surface that keeps decode's tube ends with this


def _ods(design: Design) -> dict[str, float]:
    return {s.name: s.spar.od_m for s in design.surfaces}


# --- the beam model and the catalogue -------------------------------------------------------


def test_the_catalogue_is_the_plan_list_with_stock_walls() -> None:
    tubes = sizing.catalogue_tubes()
    assert [od for od, _ in tubes] == [0.006, 0.008, 0.010, 0.012, 0.016]
    stock = {od: i_d for od, i_d in constant("constants", "spar_tubes_m")}  # type: ignore[union-attr]
    assert all(stock[od] == i_d and i_d < od for od, i_d in tubes)


def test_a_catalogue_od_that_is_not_a_stock_tube_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = sizing.constant
    monkeypatch.setattr(
        sizing,
        "constant",
        lambda t, k: [0.006, 0.007] if k == "spar_catalogue_od_m" else real(t, k),
    )
    with pytest.raises(ValueError, match=r"0\.007"):
        sizing.catalogue_tubes()


def test_spar_margins_by_hand() -> None:
    """16/14 mm tube, 1 m half-spar, 100 N: stress and deflection from the cantilever formulas."""
    od, i_d, span, side = 0.016, 0.014, 1.0, 100.0
    inertia = np.pi * (od**4 - i_d**4) / 64
    stress = side * 4 * span / (3 * np.pi) * (od / 2) / inertia
    tip = side * span**3 / (8 * number("spar_modulus_pa") * inertia)
    s, d = sizing.spar_margins(side, span, od, i_d)
    allow = number("spar_allowable_pa")
    assert s == pytest.approx((allow - 1.5 * stress) / allow)
    assert d == pytest.approx((0.1 * span - tip) / (0.1 * span))


def test_spar_margins_fall_as_the_load_rises_and_rise_with_the_tube() -> None:
    small = sizing.spar_margins(50.0, 0.8, 0.010, 0.008)
    assert all(
        a > b for a, b in zip(small, sizing.spar_margins(80.0, 0.8, 0.010, 0.008), strict=True)
    )
    assert all(
        a < b for a, b in zip(small, sizing.spar_margins(50.0, 0.8, 0.012, 0.010), strict=True)
    )


# --- choosing a tube -------------------------------------------------------------------------


LOADS = np.linspace(0.0, 400.0, 81)


@pytest.mark.parametrize("span", [0.3, 0.8, 1.2])
def test_spar_diameter_is_monotone_non_decreasing_with_load(span: float) -> None:
    """Ceiling wide open: OD never shrinks as the load grows; past the biggest tube, None."""
    ods = []
    for side in LOADS:
        tube = sizing.smallest_passing(float(side), span, 1.0)
        ods.append(np.inf if tube is None else tube[0])
    assert all(a <= b for a, b in pairwise(ods))
    assert ods[0] == 0.006  # no load: the smallest tube
    assert ods[-1] == np.inf or span < 0.5  # 400 N on a long spar outgrows the catalogue


@pytest.mark.parametrize("side", [10.0, 40.0, 90.0, 150.0])
def test_the_chosen_tube_is_the_smallest_that_passes(side: float) -> None:
    tubes = sizing.catalogue_tubes()
    tube = sizing.smallest_passing(side, 0.8, 1.0)
    assert tube is not None
    assert min(sizing.spar_margins(side, 0.8, *tube)) >= 0.0
    for smaller in (t for t in tubes if t[0] < tube[0]):
        assert min(sizing.spar_margins(side, 0.8, *smaller)) < 0.0


def test_the_ceiling_caps_the_tube_and_none_when_nothing_under_it_passes() -> None:
    assert sizing.smallest_passing(None, 0.5, 0.012) == (0.006, 0.004)  # a fin: smallest fitting
    assert sizing.smallest_passing(None, 0.5, 0.005) is None  # no catalogue tube fits
    heavy = 120.0
    free = sizing.smallest_passing(heavy, 0.8, 1.0)
    assert free is not None and free[0] > 0.008
    assert sizing.smallest_passing(heavy, 0.8, 0.008) is None


# --- sizing a design on its trimmed load ------------------------------------------------------


@pytest.fixture(scope="module")
def sample() -> tuple[Brief, Requirements]:
    b = load_brief(FIXTURES / "brief_sample.yaml")
    golden = (FIXTURES / "p1_ref" / "golden_main_baseline.json").read_text("utf-8")
    return b, Requirements.model_validate(json.loads(golden)["req"])


def _sized(
    name: str, sample: tuple[Brief, Requirements], tier: int = 1
) -> tuple[Prepared, Prepared]:
    b, req = sample
    p = prepare(reference_genome(name), req, b.payload_mass_kg, bounds_of(b))
    return p, sizing.sized_prepared(p, req, b.payload_mass_kg, tier)


def test_the_search_keeps_decodes_tube_and_only_sizing_changes_it(
    sample: tuple[Brief, Requirements],
) -> None:
    b, req = sample
    g = reference_genome("conventional")
    decoded = decode(g, req, Adjust(bounds=bounds_of(b)))
    unsized, _ = evaluate(g, b, req, 1)
    sized, _ = evaluate(g, b, req, 1, size_spars=True)
    assert _ods(unsized) == _ods(decoded)
    assert all(sized_od <= _ods(decoded)[n] for n, sized_od in _ods(sized).items())
    assert _ods(sized) != _ods(decoded)  # the 1.0 tubes were oversized on the conventional


def test_sizing_is_a_fixed_point_and_every_wing_tube_passes_its_trimmed_load(
    sample: tuple[Brief, Requirements],
) -> None:
    b, req = sample
    p0, p = _sized("conventional", sample)
    aero = sizing._sizing_aero(p, req, b.payload_mass_kg, 1)
    loads = sizing.side_loads_n(p.design, aero)
    again, _ = sizing.resized(p.design, loads, {s.name: s.spar for s in p0.design.surfaces})
    assert _ods(again) == _ods(p.design)
    for s in wing_surfaces(p.design):
        assert (
            min(sizing.spar_margins(loads[s.name], spar_length_m(s), s.spar.od_m, s.spar.id_m)) >= 0
        )
    fins = [s for s in p.design.surfaces if s not in wing_surfaces(p.design)]
    assert fins and all(s.spar.od_m == 0.006 for s in fins)  # a fin carries no checked load


def test_sizing_changes_nothing_but_spars(sample: tuple[Brief, Requirements]) -> None:
    p0, p = _sized("conventional", sample)
    strip = lambda d: d.model_copy(  # noqa: E731
        update={"surfaces": tuple(s.model_copy(update={"spar": None}) for s in d.surfaces)}
    )
    assert strip(p.design) == strip(p0.design)
    assert replace(p, design=p0.design) == p0


def test_a_design_that_never_settles_says_so(
    sample: tuple[Brief, Requirements], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = sizing.number
    monkeypatch.setattr(
        sizing, "number", lambda k, t="constants": 1.0 if k == "spar_sizing_passes" else real(k, t)
    )
    _, p = _sized("conventional", sample)
    assert any("did not settle in 1 passes" in n for n in p.design.notes)


def test_structure_on_all_references_passes_or_the_failure_is_a_kept_ceiling_tube(
    sample: tuple[Brief, Requirements],
) -> None:
    """P2 test: the structure check on all 44 references, sized. A failure is allowed only where
    no catalogue tube under decode's ceiling passes, and the design notes say so (listed in
    Fix/p2_frozen_diff.md for approval)."""
    b, req = sample
    failing = []
    for name in reference_names():
        for basis in ("baseline", "own"):
            d, report = evaluate(reference_genome(name), b, req, 1, basis, size_spars=True)
            structure = next(c for c in report.checks if c.id == "structure")
            if not structure.passed:
                kept = [n for n in d.notes if "spar:" in n and n.endswith(KEPT + " that fits")]
                assert kept, f"{name} ({basis}) fails structure with no kept-tube note"
                failing.append(name)
    assert len(set(failing)) <= 6, sorted(set(failing))


# --- mass breakdown ---------------------------------------------------------------------------


def test_the_breakdown_adds_up_to_the_own_mass(sample: tuple[Brief, Requirements]) -> None:
    b, req = sample
    for name in ("conventional", "flying_wing", "twin_boom_twin_engine"):
        d, _ = evaluate(reference_genome(name), b, req, 1, size_spars=True)
        parts = part_masses_kg(d, req, b.payload_mass_kg)
        assert tuple(parts) == KINDS
        own = total_mass_kg(mass_items(d, req, b.payload_mass_kg))
        assert sum(parts.values()) == pytest.approx(own, rel=1e-12)
        assert parts["payload"] == b.payload_mass_kg
        assert all(v >= 0 for v in parts.values()) and parts["skins"] > 0 and parts["spars"] > 0


def test_an_unknown_mass_item_is_refused_not_dropped(
    sample: tuple[Brief, Requirements], monkeypatch: pytest.MonkeyPatch
) -> None:
    b, req = sample
    d, _ = evaluate(reference_genome("conventional"), b, req, 1)
    real = mr.mass_items
    extra = MassItem(name="ballast", mass_kg=0.1, xyz_m=(0.0, 0.0, 0.0))
    monkeypatch.setattr(mr, "mass_items", lambda *a: (*real(*a), extra))
    with pytest.raises(ValueError, match="ballast"):
        part_masses_kg(d, req, b.payload_mass_kg)


def test_the_table_names_the_material_the_tubes_and_wiring(
    sample: tuple[Brief, Requirements],
) -> None:
    b, req = sample
    d, _ = evaluate(reference_genome("conventional"), b, req, 1, size_spars=True)
    text = "\n".join(mass_breakdown_rows(d, req, b.payload_mass_kg))
    assert "5 mm foam board, 0.18 kg/m2" in text
    assert all(f"{s.name} {s.spar.od_m * 1000:.0f} mm" in text for s in d.surfaces)
    assert "| wiring | - | - | not in the mass model" in text
    assert "Baseline MTOW (search)" in text


def test_the_sheet_material_and_catalogue_are_listed_as_assumed() -> None:
    rows = "\n".join(assumed_constants())
    for name in ("sheet_material", "sheet_areal_density_kg_m2", "spar_catalogue_od_m"):
        assert f"- {name} = " in rows
