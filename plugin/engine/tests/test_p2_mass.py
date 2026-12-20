"""P2: mass model consistency. One sheet material for skins, shells and the cut list; spars sized
to the trimmed P5/P6 load on finalists (verify, check), never in the search; a mass breakdown
by part in report.md. The box-body both-paths test is in test_faceted_u2_physics.py."""

import json
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

import aeroforge.mass_report as mr
import aeroforge.spar_sizing as sizing
from aeroforge.brief import load_brief
from aeroforge.candidate import verify_candidate
from aeroforge.checks import CheckReport, CheckResult, evaluate
from aeroforge.constants import constant, number
from aeroforge.genome import decode
from aeroforge.mass import MassItem, spar_length_m, total_mass_kg
from aeroforge.mass_report import KINDS, mass_breakdown_rows, part_masses_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Adjust, Brief, Design, Requirements, SparTube
from aeroforge.prepare import prepare
from aeroforge.reference import reference_genome, reference_names
from aeroforge.report import assumed_constants
from aeroforge.resolve import bounds_of
from aeroforge.spar_tubes import spar_tubes_of, with_spar_tubes
from aeroforge.style import wing_surfaces

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
KEPT = "stock tube"  # every note of a surface that keeps decode's tube ends with this
# The references whose structure fails (unsized in this mass model too: no catalogue tube under
# decode's ceiling passes). Approved in the P2 audit; a new name here is a regression.
APPROVED_STRUCTURE_FAILURES = frozenset(
    {"bwb", "delta", "flying_wing", "flying_wing_fin", "flying_wing_winglets", "sailplane"}
)
EXPECTED_STATIC_FAILURES = frozenset({"f06", "f09"})  # see the finalist test below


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


@pytest.fixture(scope="module")
def p1() -> tuple[Brief, Requirements, dict[str, np.ndarray]]:
    """The P1 brief, its committed requirements and the 10 reference finalists' genomes."""
    b = load_brief(FIXTURES / "missions" / "p1_coastline.yaml")
    req = Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))
    rows = json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    return b, req, {f["id"]: np.array(f["genome"]) for f in rows}


def _check(report: CheckReport, check_id: str) -> CheckResult:
    return next(c for c in report.checks if c.id == check_id)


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
    g, payload, bounds = reference_genome("conventional"), b.payload_mass_kg, bounds_of(b)
    tubes, _ = sizing.sized_spars(g, req, payload, bounds, 1)
    ceilings = {s.name: s.spar for s in prepare(g, req, payload, bounds).design.surfaces}
    p = prepare(g, req, payload, bounds, tubes)
    loads = sizing.side_loads_n(p.design, sizing._sizing_aero(p, req, payload, 1))
    again, _ = sizing.resized(p.design, loads, ceilings)
    assert spar_tubes_of(again) == tubes == spar_tubes_of(p.design)
    for s in wing_surfaces(p.design):
        assert (
            min(sizing.spar_margins(loads[s.name], spar_length_m(s), s.spar.od_m, s.spar.id_m)) >= 0
        )
    fins = [s for s in p.design.surfaces if s not in wing_surfaces(p.design)]
    assert fins and all(s.spar.od_m == 0.006 for s in fins)  # a fin carries no checked load


def test_a_fin_sized_without_a_load_model_says_so(sample: tuple[Brief, Requirements]) -> None:
    b, req = sample
    d, _ = evaluate(reference_genome("conventional"), b, req, 1, size_spars=True)
    fins = [s.name for s in d.surfaces if s not in wing_surfaces(d)]
    assert fins
    for name in fins:
        assert any(n.startswith(f"{name} spar: fin, no load model") for n in d.notes), name


def test_a_design_that_never_settles_says_so(
    sample: tuple[Brief, Requirements], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = sizing.number
    monkeypatch.setattr(
        sizing, "number", lambda k, t="constants": 1.0 if k == "spar_sizing_passes" else real(k, t)
    )
    b, req = sample
    d, _ = evaluate(reference_genome("conventional"), b, req, 1, size_spars=True)
    assert any("did not settle in 1 passes" in n for n in d.notes)


def test_zero_sizing_passes_is_refused(
    sample: tuple[Brief, Requirements], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = sizing.number
    monkeypatch.setattr(
        sizing, "number", lambda k, t="constants": 0.0 if k == "spar_sizing_passes" else real(k, t)
    )
    b, req = sample
    with pytest.raises(ValueError, match="spar_sizing_passes"):
        evaluate(reference_genome("conventional"), b, req, 1, size_spars=True)


# --- sized spars are part of the design the balance sees (audit A1) --------------------------


def _decoded(sample: tuple[Brief, Requirements]) -> Design:
    b, req = sample
    return decode(reference_genome("conventional"), req, Adjust(bounds=bounds_of(b)))


def test_sized_tubes_replace_only_narrower_ones_on_named_surfaces(
    sample: tuple[Brief, Requirements],
) -> None:
    d = _decoded(sample)
    first, second = d.surfaces[0], d.surfaces[1]
    narrow = SparTube(surface=first.name, od_m=0.006, id_m=0.004)
    same = SparTube(surface=second.name, od_m=second.spar.od_m, id_m=second.spar.id_m)
    wide = SparTube(surface="surface1", od_m=0.025, id_m=0.022)
    ghost = SparTube(surface="no_such_surface", od_m=0.006, id_m=0.004)
    out = with_spar_tubes(d, (narrow, wide, ghost))
    assert (out.surfaces[0].spar.od_m, out.surfaces[0].spar.id_m) == (0.006, 0.004)
    assert out.surfaces[0].spar.chord_frac == first.spar.chord_frac
    assert out.surfaces[1:] == d.surfaces[1:]  # a wider tube and a ghost leave decode's alone
    assert with_spar_tubes(d, (same,)) == d == with_spar_tubes(d, ())


def test_decode_and_prepare_take_the_sized_tubes(sample: tuple[Brief, Requirements]) -> None:
    b, req = sample
    g, payload, bounds = reference_genome("conventional"), b.payload_mass_kg, bounds_of(b)
    tubes = (SparTube(surface="surface0", od_m=0.006, id_m=0.004),)
    assert decode(g, req, Adjust(bounds=bounds, spar_tubes=tubes)).surfaces[0].spar.od_m == 0.006
    plain, sized = prepare(g, req, payload, bounds), prepare(g, req, payload, bounds, tubes)
    assert sized.design.surfaces[0].spar.od_m == 0.006 != plain.design.surfaces[0].spar.od_m
    assert sized.adjust.spar_tubes == tubes and plain.adjust.spar_tubes == ()
    # a lighter spar moves the CG, and the balance answers by moving the body
    assert sized.adjust.body_shift_m != plain.adjust.body_shift_m


def test_sized_finalists_keep_static_except_the_two_that_cannot_be_balanced(
    p1: tuple[Brief, Requirements, dict[str, np.ndarray]],
) -> None:
    """The 10 P1 finalists at tier 1. f06 fails static unsized too; f09 loses 150 g of spar, its
    body shift is capped and it says so (shift_outcome capped, balance out_of_band)."""
    b, req, genomes = p1
    failing = {}
    for fid, g in genomes.items():
        _, report = evaluate(g, b, req, 1, size_spars=True)
        if not _check(report, "static").passed:
            failing[fid] = (report.shift_outcome, report.balance)
    assert set(failing) == EXPECTED_STATIC_FAILURES, failing
    assert failing["f09"] == ("capped", "out_of_band")


@pytest.mark.slow
def test_verify_sizes_and_rebalances_the_pick_at_tier_2(
    p1: tuple[Brief, Requirements, dict[str, np.ndarray]],
) -> None:
    """f00 through verify_candidate: spars narrower than decode's, balanced, still on the pass
    bar (it sat at 0.33 MAC against a 0.20 band edge before the fix)."""
    b, req, genomes = p1
    candidate, design = verify_candidate(genomes["f00"], b, req)
    assert design is not None and candidate.report is not None
    assert candidate.report.passable and _check(candidate.report, "static").passed
    decoded = decode(genomes["f00"], req, Adjust(bounds=bounds_of(b)))
    assert all(s.spar.od_m <= _ods(decoded)[s.name] for s in design.surfaces)
    assert _ods(design) != _ods(decoded)


def test_structure_and_static_on_all_references_when_sized(
    sample: tuple[Brief, Requirements],
) -> None:
    """P2 test: the structure check on all 44 references, sized, both mass bases. A failure is
    allowed only on the approved list (Fix/p2_audit.md A2), only where no catalogue tube under
    decode's ceiling passes, and the design notes say so. Also audit A1: sizing after the balance
    took 27 of 44 references out of the static band (and the pass bar with it); static passes
    unsized on all 44 and must pass sized on all 44."""
    b, req = sample
    failing, off_balance = set(), []
    for name in reference_names():
        for basis in ("baseline", "own"):
            d, report = evaluate(reference_genome(name), b, req, 1, basis, size_spars=True)
            if not _check(report, "static").passed:
                off_balance.append((name, basis))
            if not _check(report, "structure").passed:
                kept = [n for n in d.notes if "spar:" in n and n.endswith(KEPT + " that fits")]
                assert kept, f"{name} ({basis}) fails structure with no kept-tube note"
                failing.add(name)
    assert not off_balance, off_balance
    assert failing == APPROVED_STRUCTURE_FAILURES, sorted(failing)


# --- mass breakdown ---------------------------------------------------------------------------


def test_the_breakdown_adds_up_to_the_own_mass(sample: tuple[Brief, Requirements]) -> None:
    b, req = sample
    for name in ("conventional", "flying_wing", "twin_boom_twin_engine"):
        d, _ = evaluate(reference_genome(name), b, req, 1, size_spars=True)
        parts = part_masses_kg(d, req, b.payload_mass_kg)
        assert tuple(parts) == KINDS
        own = total_mass_kg(flown_items(d, req, b.payload_mass_kg))
        assert sum(parts.values()) == pytest.approx(own, rel=1e-12)
        assert parts["payload"] == b.payload_mass_kg
        assert all(v >= 0 for v in parts.values()) and parts["skins"] > 0 and parts["spars"] > 0


def test_an_unknown_mass_item_is_refused_not_dropped(
    sample: tuple[Brief, Requirements], monkeypatch: pytest.MonkeyPatch
) -> None:
    b, req = sample
    d, _ = evaluate(reference_genome("conventional"), b, req, 1)
    real = mr.flown_items
    extra = MassItem(name="ballast", mass_kg=0.1, xyz_m=(0.0, 0.0, 0.0))
    monkeypatch.setattr(mr, "flown_items", lambda *a: (*real(*a), extra))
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
    assert "assumed share of electrical mass" in text
    assert "Baseline MTOW (search)" in text


def test_the_sheet_material_and_catalogue_are_listed_as_assumed() -> None:
    rows = "\n".join(assumed_constants())
    for name in ("sheet_material", "sheet_areal_density_kg_m2", "spar_catalogue_od_m"):
        assert f"- {name} = " in rows
